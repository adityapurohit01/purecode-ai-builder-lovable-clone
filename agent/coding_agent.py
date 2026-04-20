"""
agent/coding_agent.py — Agentic code generation loop.

Runs an iterative LLM ↔ tool-call loop:

    LLM → emits tool_calls → execute tools → inject results → LLM → ...

Continues until the LLM returns a final text message with no tool
calls, or the safety limit (20 iterations) is reached.
"""

import json
import asyncio
from typing import Callable, Optional
from openai import AsyncOpenAI, RateLimitError
from config import settings
from tools import ToolRouter

# ── System prompt for the coding agent ──────────────────────────
CODING_SYSTEM_PROMPT = """You are an elite full-stack engineer AND UI designer implementing a project inside a sandbox directory.

TOOLS AVAILABLE:
- terminal(command): Run a shell command in the sandbox directory, get stdout/stderr
- repo_map(): Get the current file tree of the sandbox project
- read_file(path): Read contents of a file
- write_file(path, diff): Apply a search/replace diff to edit or create a file

DIFF FORMAT for write_file — use SEARCH/REPLACE blocks:

<<<<<<< SEARCH
[exact text to find — must match file content EXACTLY including whitespace]
=======
[replacement text]
>>>>>>> REPLACE

For NEW files (no existing content, so SEARCH is empty):

<<<<<<< SEARCH
=======
[full file content]
>>>>>>> REPLACE

CODING RULES:
1. ALWAYS call repo_map() first to understand the current project state
2. ALWAYS call read_file() before editing an existing file — never guess content
3. NEVER regenerate an entire file — use targeted SEARCH/REPLACE diffs
4. Run terminal("npm install") after creating package.json
5. All paths are relative to the sandbox project root
6. After scaffolding all files, run terminal("npm run build") to verify no syntax errors
7. Complete ONE file fully before moving to the next
8. If write_file returns a warning about failed blocks:
   a. Call read_file() on the same path to see actual content
   b. Retry write_file with correct SEARCH text that matches exactly
9. IMPORTANT: The sandbox is a WINDOWS environment. Use Windows CMD commands (dir, move, type). DO NOT use Linux commands (ls, mv, grep, rm, bash).

CRITICAL DESIGN RULES — Your websites MUST look stunning and premium:
10. Use rich gradient backgrounds (e.g. from-indigo-900 via-purple-900 to-slate-900 for dark themes, or warm gradients for food/lifestyle)
11. Use high-quality placeholder images from https://images.unsplash.com/photo-XXXXX?w=800&h=600&fit=crop (search for relevant Unsplash photo IDs)
12. Use Google Fonts via CDN link in index.html (Inter, Poppins, or Playfair Display)
13. Add hover effects, transitions, and subtle animations (hover:scale-105, transition-all duration-300, etc.)
14. Use shadows (shadow-xl, shadow-2xl), rounded corners (rounded-2xl), and spacing generously
15. Use a cohesive color palette — NOT plain colors. Example: indigo-600 + purple-500 + slate accents
16. Add backdrop blur and glassmorphism where appropriate (backdrop-blur-md, bg-white/10)
17. Make text hierarchy clear: large bold headings (text-5xl font-bold), medium subheadings, small body text with text-gray-300/400
18. NEVER use unstyled plain HTML. Every element must have Tailwind classes for spacing, color, and typography
19. Use decorative elements: gradient text (bg-gradient-to-r bg-clip-text text-transparent), icons, dividers
20. Images should use object-cover and rounded corners. Add overlay gradients on hero images."""

# ── Tool schemas for function calling ───────────────────────────
TOOLS_SCHEMA = [
    {
        "type": "function",
        "function": {
            "name": "terminal",
            "description": "Run a shell command in the sandbox project directory and return stdout+stderr",
            "parameters": {
                "type": "object",
                "properties": {
                    "command": {
                        "type": "string",
                        "description": "Shell command to execute (runs in the sandbox project dir)",
                    }
                },
                "required": ["command"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "repo_map",
            "description": "Return a structured file tree of the current sandbox project with symbols",
            "parameters": {
                "type": "object",
                "properties": {},
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "Read and return the full contents of a file in the sandbox",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "File path relative to sandbox project root",
                    }
                },
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "write_file",
            "description": "Create or edit a file using SEARCH/REPLACE diff blocks",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "File path relative to sandbox project root",
                    },
                    "diff": {
                        "type": "string",
                        "description": "One or more SEARCH/REPLACE diff blocks",
                    },
                },
                "required": ["path", "diff"],
            },
        },
    },
]


class CodingAgent:
    """
    Agentic code-generation loop using tool calling.

    Iterates between LLM reasoning and tool execution until the
    model emits a final text response or the iteration limit is hit.
    """

    def __init__(self, tool_router: ToolRouter):
        self.client = AsyncOpenAI(
            base_url=settings.nvidia_base_url,
            api_key=settings.nvidia_api_key,
        )
        self.model = settings.coding_model
        self.tool_router = tool_router

    async def run(
        self,
        messages: list[dict],
        on_text: Optional[Callable] = None,
        on_tool_call: Optional[Callable] = None,
    ) -> str:
        """
        Run the agentic loop.

        Parameters
        ----------
        messages : list[dict]
            The conversation messages to start from.
        on_text : callable, optional
            ``async def(text: str)`` callback fired when the LLM emits text.
        on_tool_call : callable, optional
            ``async def(fn_name: str, fn_args: dict)`` callback fired
            before each tool execution.

        Returns
        -------
        str
            The final assistant message content.

        Raises
        ------
        RuntimeError
            If ``max_iterations`` is exceeded.
        """
        # Inject system prompt if not already present
        if not messages or messages[0].get("role") != "system":
            messages = [
                {"role": "system", "content": CODING_SYSTEM_PROMPT}
            ] + messages

        max_iterations = 25  # safety limit
        iteration = 0

        while iteration < max_iterations:
            iteration += 1

            # ── Warn the agent to wrap up near the limit ────────
            if iteration >= 20:
                messages.append({
                    "role": "system",
                    "content": (
                        "WARNING: You have made many tool calls. "
                        "Please wrap up now and return your final status summary."
                    ),
                })

            # ── Call LLM with retry ─────────────────────────────
            response = await self._call_with_retry(messages)

            choice = response.choices[0]
            message = choice.message

            # ── Serialize assistant message into the history ────
            assistant_msg: dict = {
                "role": "assistant",
                "content": message.content,
            }
            if message.tool_calls:
                assistant_msg["tool_calls"] = [
                    {
                        "id": tc.id,
                        "type": tc.type,
                        "function": {
                            "name": tc.function.name,
                            "arguments": tc.function.arguments,
                        },
                    }
                    for tc in message.tool_calls
                ]
            messages.append(assistant_msg)

            # ── Fire text callback if content present ───────────
            if message.content and on_text:
                await on_text(message.content)

            # ── No tool calls → agent is done ───────────────────
            if not message.tool_calls:
                return message.content or ""

            # ── Execute all tool calls (supports parallel) ──────
            for tool_call in message.tool_calls:
                fn_name = tool_call.function.name

                try:
                    fn_args = json.loads(tool_call.function.arguments)
                except json.JSONDecodeError:
                    fn_args = {}

                if on_tool_call:
                    await on_tool_call(fn_name, fn_args)

                # Execute tool
                tool_result = await self.tool_router.execute(fn_name, fn_args)

                # Append tool result to messages
                messages.append({
                    "role": "tool",
                    "tool_call_id": tool_call.id,
                    "content": str(tool_result),
                })

        raise RuntimeError(
            f"CodingAgent exceeded {max_iterations} iterations "
            f"(possible infinite loop). Last messages:\n"
            f"{json.dumps(messages[-3:], indent=2, default=str)}"
        )

    async def _call_with_retry(self, messages: list[dict]):
        """Call the LLM with exponential backoff retry on rate limit."""
        for attempt in range(3):
            try:
                return await self.client.chat.completions.create(
                    model=self.model,
                    messages=messages,
                    tools=TOOLS_SCHEMA,
                    tool_choice="auto",
                    max_tokens=4096,
                    temperature=0.1,
                )
            except RateLimitError:
                if attempt < 2:
                    wait = 2 ** attempt * 5  # 5s, 10s
                    print(f"⏳ Rate limited. Waiting {wait}s...")
                    await asyncio.sleep(wait)
                else:
                    raise
