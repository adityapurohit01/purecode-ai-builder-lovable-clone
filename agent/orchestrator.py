"""
agent/orchestrator.py — State-machine orchestrator for the multi-agent system.

Routes user messages through the correct agent based on the current
phase: IDLE → PLANNING → APPROVAL → CODING → ITERATING.

This is pure Python control flow with no LLM calls — the Orchestrator
only delegates to the PlanningAgent and CodingAgent.
"""

import json
import os
import sys
from dataclasses import dataclass, field
from pathlib import Path
from enum import Enum
from typing import Optional, Callable, Awaitable

from rich.console import Console
from rich.panel import Panel

# ── Fix Windows console encoding for emoji/unicode ─────────────
if sys.platform == "win32":
    os.environ.setdefault("PYTHONIOENCODING", "utf-8")
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

console = Console(force_terminal=True)


# ── Phase enum ──────────────────────────────────────────────────
class Phase(str, Enum):
    IDLE = "idle"
    PLANNING = "planning"
    APPROVAL = "awaiting_approval"
    CODING = "coding"
    ITERATING = "iterating"


# ── Agent state ─────────────────────────────────────────────────
@dataclass
class AgentState:
    phase: Phase = Phase.IDLE
    project_name: str = ""
    sandbox_path: Optional[Path] = None
    plan: Optional[dict] = None
    messages: list = field(default_factory=list)
    total_tokens_used: int = 0


class Orchestrator:
    """
    Top-level orchestrator implementing a phase-based state machine.

    Phases
    ------
    IDLE → user sends a new project request → PLANNING
    PLANNING → plan generated → APPROVAL
    APPROVAL → user approves → CODING
    APPROVAL → user requests changes → back to PLANNING/APPROVAL
    CODING → initial scaffolding done → ITERATING
    ITERATING → follow-up messages for refinement → stays ITERATING
    """

    def __init__(self, event_callback: Optional[Callable[[str, dict], Awaitable[None]]] = None):
        # Lazy imports to avoid circular dependencies
        from agent.planning_agent import PlanningAgent
        from agent.coding_agent import CodingAgent
        from tools import ToolRouter
        from context.summarizer import ContextSummarizer
        from sandbox.manager import SandboxManager

        self.sandbox_mgr = SandboxManager()
        self.tool_router = ToolRouter(self.sandbox_mgr)
        self.planner = PlanningAgent()
        self.coder = CodingAgent(self.tool_router)
        self.summarizer = ContextSummarizer()
        self.state = AgentState()
        self.event_callback = event_callback

    def init_from_project(self, project_name: str):
        """Resume an existing project."""
        self.state.project_name = project_name
        self.state.sandbox_path = self.sandbox_mgr.get_project_path(project_name)
        self.tool_router.set_project_path(self.state.sandbox_path)
        
        # Load state from chat.json if it exists
        chat_file = self.state.sandbox_path / ".lovable" / "chat.json"
        if chat_file.exists():
            import json
            try:
                data = json.loads(chat_file.read_text(encoding="utf-8"))
                self.state.phase = Phase(data.get("phase", "idle"))
                self.state.plan = data.get("plan")
                # We don't restore state.messages here because the frontend
                # owns the UI chat history and syncs it. We only need the LLM messages
                # if we were doing server-side LLM context preservation, but currently
                # the summarizer or UI sends the context.
                
                # If we're in a coding or iterating phase, start the dev server
                # in the background just in case it's not running
                if self.state.phase in (Phase.CODING, Phase.ITERATING):
                    # Guarantee backward compatibility with proxy: overwrite vite.config.js
                    vite_path = self.state.sandbox_path / "vite.config.js"
                    if vite_path.exists():
                        vite_path.write_text("""import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  base: '/preview/',
  server: {
    host: '127.0.0.1',
    port: 5173,
    strictPort: true,
    hmr: false
  }
})""")
                    import asyncio
                    from tools.terminal import TerminalTool
                    term = TerminalTool(self.state.sandbox_path)
                    # Fire and forget the dev server start
                    asyncio.create_task(term.run("npm install && npm run dev"))
            except Exception as e:
                print(f"Failed to load project state: {e}")

    async def _emit(self, event_type: str, data: dict = None):
        """Emit an event to the registered callback, if any."""
        if self.event_callback:
            if data is None:
                data = {}
            await self.event_callback(event_type, data)

    async def handle_message(self, user_input: str) -> str:
        """
        Main entry point. Routes *user_input* to the correct handler
        based on the current phase.
        """
        if self.state.phase == Phase.IDLE:
            return await self._handle_new_request(user_input)

        elif self.state.phase == Phase.APPROVAL:
            return await self._handle_approval(user_input)

        elif self.state.phase in (Phase.CODING, Phase.ITERATING):
            return await self._handle_iteration(user_input)

        else:
            return f"Unknown phase: {self.state.phase}"

    # ── Phase handlers ──────────────────────────────────────────

    async def _handle_new_request(self, user_input: str) -> str:
        """Handle a brand-new project request: generate a plan."""
        console.print(Panel("🧠 Planning phase started...", style="blue"))
        self.state.phase = Phase.PLANNING
        await self._emit("phase_change", {"phase": self.state.phase.value})
        await self._emit("agent_activity", {"message": "🧠 Planning Agent is analyzing your request and generating a project architecture..."})

        try:
            plan = await self.planner.create_plan(user_input)
        except ValueError as e:
            self.state.phase = Phase.IDLE
            await self._emit("phase_change", {"phase": self.state.phase.value})
            return f"❌ Planning failed: {e}"
        except Exception as e:
            self.state.phase = Phase.IDLE
            await self._emit("phase_change", {"phase": self.state.phase.value})
            return f"❌ Planning error: {type(e).__name__}: {e}"

        self.state.plan = plan
        self.state.project_name = plan.get("project_name", "unnamed")
        self.state.sandbox_path = self.sandbox_mgr.get_project_path(
            self.state.project_name
        )

        # Configure tools for this project
        self.tool_router.set_project_path(self.state.sandbox_path)

        # Display plan
        plan_display = self._format_plan(plan)
        console.print(plan_display)

        self.state.phase = Phase.APPROVAL
        await self._emit("phase_change", {"phase": self.state.phase.value})
        await self._emit("plan_generated", {"plan": plan})
        return f"{plan_display}\n\n**Approve this plan? (yes / no / <describe changes>)**"

    async def _handle_approval(self, user_input: str) -> str:
        """Handle plan approval or refinement requests."""
        inp = user_input.strip().lower()

        if inp in ("yes", "y", "approve", "ok", "looks good", "lgtm"):
            self.state.phase = Phase.CODING
            await self._emit("phase_change", {"phase": self.state.phase.value})
            return await self._start_coding()

        elif inp in ("no", "n", "reject"):
            self.state.phase = Phase.IDLE
            self.state.plan = None
            await self._emit("phase_change", {"phase": self.state.phase.value})
            return "Plan rejected. Describe a new project to start over."

        else:
            # User wants modifications
            console.print("[yellow]Refining plan based on your feedback...[/yellow]")
            await self._emit("agent_activity", {"message": "🧠 Planning Agent is refining the plan based on your feedback..."})
            try:
                refined = await self.planner.refine_plan(
                    self.state.plan, user_input
                )
                self.state.plan = refined
                plan_display = self._format_plan(refined)
                console.print(plan_display)
                await self._emit("plan_generated", {"plan": refined})
                return (
                    f"{plan_display}\n\n"
                    f"**Updated plan. Approve? (yes / no / <describe more changes>)**"
                )
            except ValueError as e:
                return f"❌ Plan refinement failed: {e}"
            except Exception as e:
                return f"❌ Refinement error: {type(e).__name__}: {e}"

    async def _start_coding(self) -> str:
        """Begin code generation based on the approved plan."""
        console.print(Panel("⚡ Coding phase started...", style="green"))
        await self._emit("agent_activity", {"message": "⚡ Coding Agent is starting to implement the project..."})

        # ── Clean the sandbox directory for a fresh start ───────
        import shutil
        if self.state.sandbox_path and self.state.sandbox_path.exists():
            for item in self.state.sandbox_path.iterdir():
                try:
                    if item.is_dir():
                        shutil.rmtree(item)
                    else:
                        item.unlink()
                except Exception:
                    pass  # best-effort cleanup
        
        # ── Pre-generate Design Boilerplate ─────────────────────
        if self.state.sandbox_path:
            import os
            # index.html
            index_path = self.state.sandbox_path / "index.html"
            index_path.write_text(f"""<!DOCTYPE html>
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <title>{self.state.project_name}</title>
    <link rel="preconnect" href="https://fonts.googleapis.com" />
    <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
    <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800;900&display=swap" rel="stylesheet" />
  </head>
  <body>
    <div id="root"></div>
    <script type="module" src="/src/main.jsx"></script>
  </body>
</html>""")
            
            # styles
            styles_dir = self.state.sandbox_path / "src" / "styles"
            styles_dir.mkdir(parents=True, exist_ok=True)
            globals_css = styles_dir / "globals.css"
            globals_css.write_text("""@tailwind base;
@tailwind components;
@tailwind utilities;

html {
  scroll-behavior: smooth;
}

body {
  font-family: 'Inter', sans-serif;
  background: linear-gradient(135deg, #0f172a 0%, #1e1b4b 50%, #0f172a 100%);
  min-height: 100vh;
  color: #f1f5f9;
}""")

            # tailwind.config.js
            tw_path = self.state.sandbox_path / "tailwind.config.js"
            tw_path.write_text("""/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      fontFamily: {
        sans: ['Inter', 'sans-serif'],
      },
    },
  },
  plugins: [],
}""")

            # postcss.config.js
            postcss_path = self.state.sandbox_path / "postcss.config.js"
            postcss_path.write_text("""export default {
  plugins: {
    tailwindcss: {},
    autoprefixer: {},
  },
}""")

            # vite.config.js
            vite_path = self.state.sandbox_path / "vite.config.js"
            vite_path.write_text("""import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  base: '/preview/',
  server: {
    host: '127.0.0.1',
    port: 5173,
    strictPort: true,
    hmr: false
  }
})""")

        plan_json = json.dumps(self.state.plan, indent=2)
        design_notes = self.state.plan.get("design_notes", "Modern dark theme with gradients and glassmorphism")
        coding_prompt = f"""Implement this project plan completely. The website MUST look STUNNING and premium.

PROJECT PLAN:
{plan_json}

DESIGN DIRECTION: {design_notes}

CRITICAL INSTRUCTIONS — follow this exact order:
1. Call repo_map() to confirm the sandbox has index.html, globals.css, tailwind.config.js, and vite.config.js (already created for you!)
2. Create package.json with write_file FIRST
3. Create src/main.jsx
4. Create all component files. EVERY component must use these design patterns:

   HERO SECTIONS — use background images with gradient overlay:
   <section className="relative min-h-screen flex items-center justify-center overflow-hidden">
     <div className="absolute inset-0">
       <img src="https://images.unsplash.com/photo-RELEVANT_ID?w=1920&h=1080&fit=crop" className="w-full h-full object-cover" />
       <div className="absolute inset-0 bg-gradient-to-b from-black/70 via-black/50 to-slate-900"></div>
     </div>
     <div className="relative z-10 text-center px-4">
       <h1 className="text-5xl md:text-7xl font-bold mb-6">
         <span className="bg-gradient-to-r from-amber-400 to-orange-500 bg-clip-text text-transparent">Title</span>
       </h1>
       <p className="text-xl text-gray-300 mb-8 max-w-2xl mx-auto">Subtitle</p>
       <a href="#section" className="px-8 py-4 bg-gradient-to-r from-amber-500 to-orange-600 rounded-full text-white font-semibold hover:scale-105 transition-all duration-300 shadow-xl">CTA</a>
     </div>
   </section>

   CARDS — use glassmorphism:
   <div className="bg-white/10 backdrop-blur-md border border-white/20 rounded-2xl p-6 hover:bg-white/20 transition-all duration-300 hover:scale-105 shadow-xl">

   IMAGES — use Unsplash with object-cover:
   <img src="https://images.unsplash.com/photo-ID?w=600&h=400&fit=crop" className="w-full h-48 object-cover rounded-xl" />

   SECTION HEADINGS:
   <h2 className="text-4xl md:text-5xl font-bold text-center mb-4">
     <span className="bg-gradient-to-r from-purple-400 to-pink-400 bg-clip-text text-transparent">Section Title</span>
   </h2>
   <p className="text-gray-400 text-center mb-12 max-w-2xl mx-auto">Description</p>

9. Run terminal("npm install")
10. Run terminal("npm run build") to verify
11. Run terminal("npm run dev") to start dev server

USE REAL UNSPLASH PHOTO IDs — here are some you can use:
- Pizza/Food: photo-1513104890138-7c749659a591, photo-1565299624946-b28f40a0ae38, photo-1574071318508-1cdbab80d002
- Restaurant: photo-1517248135467-4c7edcad34c4, photo-1414235077428-338989a2e8c0
- Cars: photo-1492144534655-ae79c964c9d7, photo-1503376780353-7e6692767b70
- Tech: photo-1518770660439-4636190af475, photo-1526374965328-7f61d4dc18c5
- Nature: photo-1470071459604-3b5ec3a7fe05, photo-1441974231531-c6227db76b6e
- Business: photo-1497366216548-37526070297c, photo-1497215842964-222b430dc094

IMPORTANT RULES:
- For NEW files, use an empty SEARCH block in the diff
- Do NOT try to read files that don't exist yet — just create them
- Do NOT use Linux commands like rm, ls, mv — this is Windows
- Do NOT use via.placeholder.com — use Unsplash URLs above
- The index.html MUST be in the project root, NOT in public/
- Be thorough. Every file must be complete, fully styled, and functional."""

        self.state.messages = [{"role": "user", "content": coding_prompt}]

        try:
            result = await self.coder.run(
                messages=self.state.messages,
                on_text=self._log_text,
                on_tool_call=self._log_tool_call,
            )
        except RuntimeError as e:
            self.state.phase = Phase.ITERATING
            await self._emit("phase_change", {"phase": self.state.phase.value})
            return f"⚠️ Coding loop ended: {e}"
        except Exception as e:
            self.state.phase = Phase.ITERATING
            await self._emit("phase_change", {"phase": self.state.phase.value})
            return f"❌ Coding error: {type(e).__name__}: {e}"

        self.state.phase = Phase.ITERATING
        await self._emit("phase_change", {"phase": self.state.phase.value})
        await self._emit("coding_finished", {"message": "Initial coding complete! Starting dev server..."})
        
        # Guarantee dev server runs even if AI forgot to run it
        import asyncio
        from tools.terminal import TerminalTool
        term = TerminalTool(self.state.sandbox_path)
        asyncio.create_task(term.run("npm install && npm run dev"))
        return (
            result
            or "✅ Project scaffolded successfully! "
            "Send follow-up instructions to iterate."
        )

    async def _handle_iteration(self, user_input: str) -> str:
        """Handle follow-up refinement requests on the existing project."""
        console.print(
            Panel(f"🔄 Iterating: {user_input[:80]}...", style="yellow")
        )
        await self._emit("agent_activity", {"message": f"⚡ Coding Agent is applying updates: {user_input[:40]}..."})

        # ── Check if context needs summarization ────────────────
        msg_count = len(self.state.messages)
        if msg_count > 20:
            console.print("[dim]📦 Summarizing conversation context...[/dim]")
            try:
                self.state.messages = await self.summarizer.summarize(
                    self.state.messages
                )
            except Exception as e:
                console.print(f"[dim]⚠️ Summarization failed: {e}[/dim]")

        # ── Get fresh repo state ────────────────────────────────
        repo_state = await self.tool_router.execute("repo_map", {})

        iteration_prompt = f"""Follow-up instruction from user:

"{user_input}"

Current project state:
{repo_state}

Instructions:
1. Call repo_map() to confirm current files
2. Use read_file() to read any file you need to modify — do NOT guess content
3. Apply targeted diffs using write_file() — DO NOT regenerate whole files
4. Only modify files that are directly relevant to the request
5. Verify changes compile/run if possible with terminal("npm run build")"""

        self.state.messages.append({
            "role": "user",
            "content": iteration_prompt,
        })

        try:
            result = await self.coder.run(
                messages=self.state.messages.copy(),
                on_text=self._log_text,
                on_tool_call=self._log_tool_call,
            )
        except RuntimeError as e:
            await self._emit("coding_finished", {"message": "Iteration loop ended."})
            return f"⚠️ Iteration loop ended: {e}"
        except Exception as e:
            await self._emit("coding_finished", {"message": "Iteration error."})
            return f"❌ Iteration error: {type(e).__name__}: {e}"

        self.state.messages.append({"role": "assistant", "content": result})
        await self._emit("coding_finished", {"message": "Iteration complete!"})
        return result or "✅ Changes applied."

    # ── Display helpers ─────────────────────────────────────────

    def _format_plan(self, plan: dict) -> str:
        """Format a plan dict into a human-readable string with tree display."""
        lines = [
            f"\n📋 **Project Plan: {plan.get('project_name', 'N/A')}**",
            f"📝 {plan.get('description', '')}",
            f"\n🛠  Tech Stack: {', '.join(plan.get('tech_stack', []))}",
            "\n📁 Directory Structure:",
        ]

        def _tree(d, indent: int = 0) -> list[str]:
            result = []
            if isinstance(d, dict):
                for k, v in d.items():
                    prefix = "  " * indent
                    if isinstance(v, dict):
                        result.append(f"{prefix}📂 {k}")
                        result.extend(_tree(v, indent + 1))
                    elif isinstance(v, list):
                        result.append(f"{prefix}📂 {k}")
                        for item in v:
                            result.append(f"{'  ' * (indent + 1)}📄 {item}")
                    else:
                        result.append(f"{prefix}📄 {k}")
            return result

        lines.extend(_tree(plan.get("directory_structure", {})))

        impl_order = plan.get("implementation_order", [])
        lines.append(f"\n📦 {len(impl_order)} files to create")

        modules = plan.get("modules", [])
        if modules:
            lines.append("\n🧩 Modules:")
            for mod in modules:
                lines.append(
                    f"  • {mod.get('name', '?')}: {mod.get('description', '')}"
                )

        open_q = plan.get("open_questions", [])
        if open_q:
            lines.append("\n❓ Open Questions:")
            for q in open_q:
                lines.append(f"  • {q}")

        return "\n".join(lines)

    async def _log_tool_call(self, fn_name: str, fn_args: dict) -> None:
        """Pretty-print a tool call to the console."""
        if fn_name == "terminal":
            console.print(f"  [cyan]$ {fn_args.get('command', '')}[/cyan]")
        elif fn_name == "write_file":
            console.print(
                f"  [yellow]✏  write_file → {fn_args.get('path', '')}[/yellow]"
            )
        elif fn_name == "read_file":
            console.print(
                f"  [blue]📖 read_file → {fn_args.get('path', '')}[/blue]"
            )
        elif fn_name == "repo_map":
            console.print("  [magenta]🗺  repo_map[/magenta]")
        else:
            console.print(f"  [dim]🔧 {fn_name}({fn_args})[/dim]")
            
        await self._emit("tool_call", {"tool": fn_name, "args": fn_args})

    async def _log_text(self, text: str) -> None:
        """Print LLM text output to the console."""
        # Only print substantial text (not just whitespace)
        if text and text.strip():
            # Truncate very long text for console display
            display = text if len(text) < 500 else text[:500] + "..."
            console.print(f"  [green]{display}[/green]")
            await self._emit("agent_message", {"text": text})
