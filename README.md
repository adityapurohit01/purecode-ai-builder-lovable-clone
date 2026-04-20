# 🤖 PureCode AI Builder — Lovable Clone

![Python](https://img.shields.io/badge/Python-3.11+-blue?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.100+-green?logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-18-61DAFB?logo=react&logoColor=black)
![NVIDIA NIM](https://img.shields.io/badge/NVIDIA%20NIM-nemotron--3--super-76B900?logo=nvidia&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-yellow)
![Tests](https://img.shields.io/badge/Tests-34%20passing-brightgreen)

> An AI-powered website builder for PureCode — type a description, get a complete working React app with live preview. Built like [Lovable.dev](https://lovable.dev), engineered from scratch in pure Python.


---

## 📁 Project Structure (What Each File Does)

```
lovable-clone/
│
├── server.py                 ← 🚀 MAIN ENTRY POINT — starts the web server
├── config.py                 ← ⚙️ Settings (API keys, model names)
├── requirements.txt          ← 📦 Python dependencies
├── .env                      ← 🔑 Your API key goes here (see .env.example)
├── .env.example              ← 📋 Template for .env
├── .gitignore                ← 🙈 Files to exclude from git
├── pytest.ini                ← 🧪 Test configuration
│
├── agent/                    ← 🧠 THE AI BRAIN
│   ├── __init__.py
│   ├── orchestrator.py       ← 🎯 State machine: IDLE → PLAN → APPROVE → CODE → ITERATE
│   ├── planning_agent.py     ← 📋 Generates JSON project plans from user descriptions
│   └── coding_agent.py       ← 💻 Tool-calling loop: LLM → tool → result → LLM → ...
│
├── tools/                    ← 🔧 TOOLS THE AI CAN USE
│   ├── __init__.py           ← Router: dispatches tool calls to the right handler
│   ├── terminal.py           ← 💻 Run shell commands (npm install, npm run build, etc.)
│   ├── write_file.py         ← ✏️ Create/edit files using SEARCH/REPLACE diffs
│   ├── read_file.py          ← 📖 Read file contents safely
│   └── repo_map.py           ← 🗺️ Show project file tree + extract function names
│
├── context/                  ← 📚 CONVERSATION MEMORY
│   ├── __init__.py
│   ├── history.py            ← 📜 Tracks messages and token count
│   └── summarizer.py         ← 📝 Compresses old messages when context gets too long
│
├── sandbox/                  ← 📂 WHERE GENERATED PROJECTS LIVE
│   └── manager.py            ← 📁 Creates/lists project directories
│
├── frontend/                 ← 🎨 THE WEB UI
│   ├── index.html            ← 📄 Main HTML page (loads React from CDN)
│   └── app.jsx               ← ⚛️ React app: sidebar, chat, live preview
│
├── tests/                    ← 🧪 UNIT TESTS (run with: python -m pytest tests/ -v)
│   ├── __init__.py
│   ├── test_diff_engine.py   ← Tests for the SEARCH/REPLACE diff engine
│   └── test_tools.py         ← Tests for file tools and terminal
│
└── README.md                 ← 📖 You are here!
```

---

## 🏗 How It Works (Architecture)

```
 USER types: "Build a pizza landing page"
      │
      ▼
 ┌─────────────────────────────────────────┐
 │          ORCHESTRATOR (server.py)        │
 │   Manages the state machine:            │
 │   IDLE → PLANNING → APPROVAL → CODING  │
 └────────┬──────────────────┬─────────────┘
          │                  │
   ┌──────▼──────┐    ┌─────▼──────┐
   │  PLANNING   │    │   CODING   │
   │   AGENT     │    │   AGENT    │
   │             │    │            │
   │ "Architect" │    │ "Engineer" │
   │  Generates  │    │ Uses tools │
   │  JSON plan  │    │ to write   │
   │             │    │ actual code│
   └─────────────┘    └─────┬──────┘
                            │
                     ┌──────▼──────┐
                     │    TOOLS    │
                     │ • terminal  │  ← runs npm install, etc.
                     │ • write_file│  ← creates React components
                     │ • read_file │  ← reads existing files
                     │ • repo_map  │  ← shows project structure
                     └──────┬──────┘
                            │
                     ┌──────▼──────┐
                     │   SANDBOX   │
                     │ ./sandbox/  │  ← generated projects live here
                     └─────────────┘
```

### The 5 Phases:

| Phase | What Happens |
|-------|-------------|
| **IDLE** | Waiting for user input |
| **PLANNING** | AI creates a JSON plan (project name, file list, tech stack) |
| **APPROVAL** | User sees the plan and clicks "Approve" or "Reject" |
| **CODING** | AI writes all files using tool calls, runs `npm install` and `npm run build` |
| **ITERATING** | Project is built! User can ask for changes ("add dark mode") |

---

## 🚀 Quick Start

### 1. Prerequisites
- **Python 3.11+** → [python.org](https://www.python.org/downloads/)
- **Node.js 18+** → [nodejs.org](https://nodejs.org/)
- **NVIDIA NIM API Key** (free) → [build.nvidia.com](https://build.nvidia.com)

### 2. Setup

```bash
# Install Python dependencies
pip install -r requirements.txt

# Create your .env file
cp .env.example .env
# Edit .env and paste your NVIDIA_API_KEY
```

### 3. Run

```bash
python server.py
```

Open **http://localhost:8000** in your browser. That's it! 🎉

---

## 🔧 Configuration (.env file)

```env
NVIDIA_API_KEY=nvapi-your-key-here          # Required — get free at build.nvidia.com
PLANNING_MODEL=nvidia/nemotron-3-super-120b-a12b  # Model for planning
CODING_MODEL=nvidia/nemotron-3-super-120b-a12b    # Model for coding
SANDBOX_ROOT=./sandbox                       # Where projects are saved
```

---

## 🧪 Running Tests

```bash
# Run all 34 tests
python -m pytest tests/ -v
```

---

## 💡 Key Design Decisions (For Understanding)

| Decision | Why? |
|----------|------|
| **No LangChain** | Every line of code is readable — no hidden abstractions |
| **SEARCH/REPLACE diffs** | The AI edits files surgically instead of regenerating them |
| **3-strategy diff engine** | Handles LLM mistakes: tries exact → whitespace-normalized → fuzzy match |
| **Reverse proxy** | Preview runs on same port as UI (no cross-origin issues) |
| **State machine** | Simple `if/elif` routing instead of complex frameworks |
| **NVIDIA NIM** | Free API, OpenAI-compatible, large context window |

---

## 🔒 Security Features

- ✅ **Sandbox isolation** — All file ops validated to stay inside project directory
- ✅ **Command blocking** — Dangerous commands like `rm -rf /` are rejected
- ✅ **Path traversal prevention** — `../../` escape attempts are blocked
- ✅ **Timeout protection** — Shell commands timeout after 60 seconds
- ✅ **Output truncation** — Terminal output capped at 4KB, file reads at 20KB

---

## 📊 How to Modify / Extend

### Want to change the AI model?
→ Edit `config.py` or `.env` — change `PLANNING_MODEL` and `CODING_MODEL`

### Want to add a new tool for the AI?
→ Create a new file in `tools/` (copy `read_file.py` as a template), then register it in `tools/__init__.py`

### Want to change how the UI looks?
→ Edit `frontend/app.jsx` (React) and `frontend/index.html` (CSS/HTML)

### Want to change the AI's behavior?
→ Edit the system prompts at the top of `agent/planning_agent.py` and `agent/coding_agent.py`

### Want to change what scaffolding files are pre-created?
→ Edit `agent/orchestrator.py` → look for the `_start_coding()` method

---

## 📜 License

MIT
