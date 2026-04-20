# 🤖 Lovable Clone: End-to-End Architecture & Developer Guide

This document provides a highly detailed, step-by-step breakdown of the Lovable Clone software. It is designed to be accessible to **non-technical readers** (using simple analogies) while providing **technical developers** with the exact low-level details, code structures, and security mechanisms used in the system.

---

## 🗺️ Visual Architecture Map

Here is how all the pieces of the software fit together. Follow the arrows to see how information flows from the user's browser down to the actual files on the computer.

```mermaid
graph TD
    %% User and UI Layer
    User(("🧑 User"))
    UI["🖥️ React Frontend\napp.jsx"]

    %% Backend Server Layer
    subgraph "FastAPI Backend"
        Server["🌐 server.py\nFastAPI Web Server"]
        Orch["🧠 orchestrator.py\nThe Manager"]
    end

    %% AI Agents Layer
    subgraph "AI Intelligence"
        PlanAgent["📐 Planning Agent\nThe Architect"]
        CodeAgent["💻 Coding Agent\nThe Builder"]
    end

    %% Tools Layer
    subgraph "Python Tools"
        Router["🔀 Tool Router"]
        T_Term["⌨️ Terminal Tool\nRun commands"]
        T_Write["✏️ Write File Tool\nEdit code"]
        T_Read["📖 Read File Tool\nRead code"]
        T_Repo["🗺️ Repo Map Tool\nView folders"]
    end

    %% File System Layer
    subgraph "Isolated Sandbox"
        Folder["📁 Project Folder\n./sandbox/pizza-app/"]
        NodeDev["⚡ Vite Dev Server\nport 5173"]
    end

    %% Connections
    User -- "Types prompt or clicks refresh" --> UI
    UI -- "WebSocket JSON stream" --> Server
    UI -- "Iframe /preview/ proxy" --> Server
    
    Server -- "Passes messages" --> Orch
    Server -- "Reverse Proxy" --> NodeDev
    
    Orch -- "Requests Blueprint" --> PlanAgent
    Orch -- "Starts Coding Loop" --> CodeAgent
    
    PlanAgent -- "Calls NVIDIA LLM" --> LLM(("🤖 NVIDIA NIM\nLLM Cloud API"))
    CodeAgent -- "Calls NVIDIA LLM" --> LLM
    
    CodeAgent -- "Requests Tool Execution" --> Router
    Router --> T_Term & T_Write & T_Read & T_Repo
    
    T_Term -- "Runs npm commands" --> Folder
    T_Write -- "Saves React/CSS files" --> Folder
    T_Read -- "Reads file content" --> Folder
    T_Repo -- "Reads directory structure" --> Folder
    
    Folder -. "Hosts the website" .-> NodeDev
```

---

## 1. System Overview

### 🌍 High-Level (Layman)
Think of the **Lovable Clone** as a highly automated software development agency packed into a single program. 
When you type a request like *"Build me a to-do list app"*, the software doesn't just guess what code you want. It acts like a real company:
1. You talk to the **Manager** (The Server).
2. The Manager talks to the **Architect** (The Planning AI) to draw up a blueprint.
3. Once you approve the blueprint, the Manager hands it to the **Builder** (The Coding AI).
4. The Builder uses tools (a keyboard, a terminal) to write the code into a safe **Playpen** (The Sandbox).
5. The Manager turns on the app so you can see it live on your screen.

### ⚙️ Low-Level (Technical)
The system is built on a **FastAPI** asynchronous web server communicating with a **React** single-page application (SPA). 
Instead of relying on heavy orchestration frameworks like LangChain, it uses a lightweight, custom Python state machine (`Orchestrator`). The "brains" are powered by the **NVIDIA NIM API** (`nemotron-3-super-120b-a12b`) using the standard OpenAI Python SDK. 

The application utilizes an HTTPX-based reverse proxy to seamlessly route traffic from the React frontend to dynamically spawned Vite development servers (Node.js) running inside isolated directories. The AI modifies code using a surgical 3-strategy `SEARCH/REPLACE` diff engine, drastically reducing LLM token usage and latency compared to full-file regeneration.

---

## 2. Agent Architecture

### 🌍 High-Level (Layman)
At any given time, there are **two distinct AI workers**, but they never talk over each other:
1. **The Planner (Architect):** This AI is smart but doesn't write code. It looks at your idea and makes a list: *"We need a main page, a button component, and we will use React and Tailwind CSS."* 
2. **The Coder (Builder):** This AI actually writes the code. It works in a loop: it thinks about what to write, uses a "Tool" to save the file, checks if it worked, and then moves to the next file until it's completely done.

### ⚙️ Low-Level (Technical)
The agent architecture is strictly sequential, managed by the `Orchestrator`'s `Phase` enum (`IDLE`, `PLANNING`, `APPROVAL`, `CODING`, `ITERATING`).
* **`PlanningAgent`:** A single-shot LLM caller. It is prompted to return strict JSON matching a predefined schema (project name, tech stack, directory structure). It has *no access* to tools.
* **`CodingAgent`:** A loop-based agent utilizing OpenAI-compatible function calling. It is provided a `TOOLS_SCHEMA` describing four Python tools. The loop executes as follows:
  1. The LLM is invoked.
  2. If the LLM returns `tool_calls` (e.g., "call `write_file`"), the Python backend executes the corresponding function.
  3. The result of the Python function (e.g., "✅ File saved") is injected back into the LLM conversation history as `role: "tool"`.
  4. The LLM is invoked again. The loop continues until the LLM returns standard text without tool calls (capped at a 25-iteration safety limit).
* **Context Management:** Token limits are managed by `ContextSummarizer`. When conversation history exceeds ~80k tokens, the summarizer compresses older messages into a dense summary, preserving only the `N` most recent messages verbatim to prevent API crash loops.

---

## 3. The Sandbox

### 🌍 High-Level (Layman)
The **Sandbox** is a strictly guarded folder on your computer. 
Because the AI is typing actual commands and deleting/creating files, we don't want it accidentally deleting your personal photos or system files. The sandbox is like a quarantine zone. The AI's tools are hard-coded so that they absolutely cannot look at or touch anything outside of the `lovable-clone/sandbox/` folder.

### ⚙️ Low-Level (Technical)
The sandbox enforces security at the Python filesystem level:
* **Path Isolation:** Every file operation takes a relative path from the LLM (e.g., `src/App.jsx`). The Python tools use `Path.resolve()` to compute the absolute path and then use `Path.relative_to(sandbox_root)`. If the AI hallucinates directory traversal (e.g., `../../../Windows/System32`), `relative_to()` raises a `ValueError`, and the tool safely catches it and returns an error string to the LLM.
* **Subprocess Security:** The `TerminalTool` uses `asyncio.create_subprocess_shell`. Before execution, it checks the command string against a blacklist of destructive commands (`rm -rf /`, `mkfs`, etc.). Commands are executed with a strict 60-second timeout.
* **Proxy Routing:** When a project is active, its Vite dev server runs on port `5173`. The FastAPI `server.py` intercepts UI requests to `/preview/*` and proxies them to `127.0.0.1:5173`. The proxy explicitly strips and rewrites the `Host` header to prevent infinite redirect loops caused by Vite's internal networking.

---

## 4. File-by-File Breakdown

### 📍 `server.py`
* **Layman Explanation:** The front desk of the hotel. It welcomes your browser, hands your chat messages to the Manager (`orchestrator`), and hooks up the "Live Preview" TV screen so you can see the website.
* **Technical Deep Dive:** A FastAPI application utilizing `uvicorn`. It serves the static frontend, handles WebSocket connections (`/ws`) for bidirectional communication, and implements the asynchronous HTTPX reverse proxy. 
  ```python
  # The critical proxy logic that stops Vite redirect loops
  @app.api_route("/preview/{path:path}")
  async def proxy_preview(request: Request, path: str):
      target_url = f"http://127.0.0.1:5173/preview/{path}"
      # We must NOT send the original 'Host: localhost:8000' header
      headers = {k: v for k, v in request.headers.items() if k.lower() != "host"}
      # ... httpx request execution ...
  ```

### 📍 `agent/orchestrator.py`
* **Layman Explanation:** The Manager. It keeps track of what stage we are in (Planning? Coding?) and passes the microphone between you, the Architect, and the Builder.
* **Technical Deep Dive:** A state machine class tracking `Phase`. It initializes the `ToolRouter`, routes messages to the `PlanningAgent` or `CodingAgent`, and `yields` JSON events back to the WebSocket. It also handles the automated background spawning (`asyncio.create_task()`) of the Node.js dev server once coding finishes.

### 📍 `tools/write_file.py`
* **Layman Explanation:** The AI's smart keyboard. Instead of rewriting a whole 500-page book just to fix one typo, this tool lets the AI say: *"Find the paragraph that starts with 'Hello', and replace it with 'Goodbye'."*
* **Technical Deep Dive:** The core string manipulation engine. It parses `<<<<<<< SEARCH` and `>>>>>>> REPLACE` diff blocks. To handle LLM formatting hallucinations, it attempts 3 progressive application strategies in `apply_diff_block()`:
  1. **Exact match:** Does `block.search` exist exactly in the file?
  2. **Whitespace-normalized:** Strip trailing spaces and CRLF differences from both strings, then compare.
  3. **Fuzzy boundary match:** Look only at the first and last lines of the search block to locate the insertion point array index.

### 📍 `tools/terminal.py`
* **Layman Explanation:** The AI's command prompt. It lets the AI run setup commands like "install react" or "start server."
* **Technical Deep Dive:** Executes shell commands asynchronously. It includes a translation dictionary (`_translate_command()`) to map Linux commands (often hallucinated by the LLM) to Windows equivalents (e.g., `ls` → `dir`, `rm -rf` → `rmdir /s /q`). Output is hard-truncated at 4KB to protect the LLM context window from blowing up if a command outputs too much text.

### 📍 `frontend/app.jsx`
* **Layman Explanation:** The user interface you see in your browser. It draws the purple sidebar, the chat window in the middle, and the live preview screen on the right.
* **Technical Deep Dive:** A React application utilizing Tailwind CSS. It manages local state (`messages`, `phase`), connects to the FastAPI WebSocket to receive streaming AI responses, and renders an `<iframe src="/preview/">`. It includes `useEffect` guards to prevent race conditions during project switching.

---

## 5. End-to-End Execution Flow

Here is exactly what happens when a user types: *"Build a counter app"*

```mermaid
sequenceDiagram
    participant User
    participant UI as "React UI"
    participant FastAPI as "FastAPI Server"
    participant Orch as "Orchestrator"
    participant Plan as "Planning Agent"
    participant Code as "Coding Agent"
    participant Tools as "Python Tools"
    participant Node as "Sandbox (Node.js)"

    User->>UI: Types "Build a counter app"
    UI->>FastAPI: WebSocket message
    FastAPI->>Orch: handle_message()
    
    Note over Orch,Plan: Phase 1: Planning
    Orch->>Plan: create_plan()
    Plan-->>Orch: JSON Blueprint
    Orch-->>UI: Displays Blueprint for approval
    
    User->>UI: Clicks "Approve"
    UI->>FastAPI: WebSocket "approve"
    
    Note over Orch,Tools: Phase 2: Coding Loop
    Orch->>Code: run()
    loop Until finished
        Code->>Code: Call LLM
        Code->>Tools: write_file("package.json")
        Tools-->>Code: "✅ File saved"
        Code->>Code: Call LLM
        Code->>Tools: terminal("npm install")
        Tools->>Node: Runs npm install
        Node-->>Tools: Console output
        Tools-->>Code: "added packages"
    end
    Code-->>Orch: "✅ All files created!"
    
    Note over Orch,Node: Phase 3: Live Preview
    Orch->>Node: Start background task: "npm run dev"
    Orch-->>UI: WebSocket status "ITERATING"
    UI->>FastAPI: Iframe requests /preview/
    FastAPI->>Node: Reverse Proxy to port 5173
    Node-->>FastAPI: Returns HTML/CSS
    FastAPI-->>UI: Pipes HTML into Iframe
    UI-->>User: Displays working Counter App
```
