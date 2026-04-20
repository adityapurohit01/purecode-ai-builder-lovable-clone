# 🛠️ Lovable Clone — Complete Setup Guide

This guide will get the project running on your machine from scratch, step by step.
It covers **prerequisites**, **installation**, **configuration**, **running**, and **testing**.

---

## ✅ Prerequisites (Install These First)

Before you do anything, make sure these three tools are installed on your machine.

### 1. Python 3.11 or higher
- **Download:** https://www.python.org/downloads/
- During installation, **tick the box** that says `Add Python to PATH`
- **Verify it works** by opening a terminal and running:
  ```bash
  python --version
  # Should print: Python 3.11.x or higher
  ```

### 2. Node.js 18 or higher
- **Download:** https://nodejs.org/ (click the "LTS" version)
- **Verify it works:**
  ```bash
  node --version
  # Should print: v18.x.x or higher

  npm --version
  # Should print: 9.x.x or higher
  ```

### 3. NVIDIA NIM API Key (Free)
- Go to: https://build.nvidia.com
- Create a free account
- Click on any model → click **"Get API Key"**
- Copy the key (it starts with `nvapi-...`)
- You will paste this into the `.env` file in Step 3 below

---

## 🚀 Quick Setup (Automated — Recommended)

If you are on **Windows**, just run the automated script:

```powershell
# Open PowerShell in the project folder, then run:
powershell -ExecutionPolicy Bypass -File setup.ps1
```

The script will automatically:
1. Check Python and Node.js are installed
2. Create a Python virtual environment
3. Install all dependencies
4. Create your `.env` file
5. Run all unit tests to verify everything works

Then **skip to Step 3** below to add your API key.

---

## 📋 Manual Setup (Step by Step)

Follow these steps if you prefer to do it manually or if the script fails.

### Step 1 — Clone or download the project
```bash
# If using git:
git clone <repo-url>
cd lovable-clone

# Or just download the ZIP and extract it, then open a terminal inside the folder
```

### Step 2 — Create a Python virtual environment
A virtual environment keeps this project's packages separate from your system Python.

```bash
# Create the virtual environment
python -m venv venv

# Activate it (Windows PowerShell)
.\venv\Scripts\Activate.ps1

# Activate it (Windows CMD)
venv\Scripts\activate.bat

# Activate it (macOS / Linux)
source venv/bin/activate

# You should now see (venv) at the start of your terminal prompt
```

### Step 3 — Install Python dependencies
```bash
# Make sure your venv is activated first (see Step 2)
pip install -r requirements.txt

# This installs: fastapi, uvicorn, httpx, openai, pydantic-settings, rich, etc.
# It may take 1-2 minutes
```

### Step 4 — Configure your API key
```bash
# Copy the example environment file
copy .env.example .env        # Windows
cp .env.example .env          # macOS / Linux
```

Now open the `.env` file in any text editor (Notepad, VS Code, etc.) and fill in your details:

```env
# .env file — fill these in:

NVIDIA_API_KEY=nvapi-xxxxxxxxxxxxxxxxxxxxxxxx   ← Paste your key here
PLANNING_MODEL=nvidia/nemotron-3-super-120b-a12b
CODING_MODEL=nvidia/nemotron-3-super-120b-a12b
SANDBOX_ROOT=./sandbox
MAX_TOKENS_BEFORE_SUMMARY=80000
```

> ⚠️ **Important:** Never share your `.env` file or commit it to git.
> The `.gitignore` file already prevents this.

### Step 5 — Run the unit tests (verify everything is working)
```bash
python -m pytest tests/ -v
```

You should see output like this:
```
tests/test_diff_engine.py::TestParseDiffBlocks::test_single_block PASSED
tests/test_diff_engine.py::TestParseDiffBlocks::test_new_file_block PASSED
...
34 passed in 0.49s
```

If all 34 tests pass, the installation is successful.

### Step 6 — Start the server
```bash
python server.py
```

You should see:
```
INFO:     Uvicorn running on http://0.0.0.0:8000 (Press CTRL+C to quit)
INFO:     Application startup complete.
```

### Step 7 — Open the app
Open your browser and go to:
```
http://localhost:8000
```

You should see the Lovable Clone UI with a sidebar, chat panel, and preview area.

---

## 🖥️ How to Use the App

1. **Create a new project:** Click `+ New Project` and type a description
   - Example: *"Build a landing page for a coffee shop"*
2. **Approve the plan:** The AI will show you a plan. Click **Approve** to start coding.
3. **Watch it build:** The AI will write files in real-time. You can see progress in the chat.
4. **View the preview:** Once done, the website loads in the preview panel on the right.
5. **Iterate:** Type follow-up messages like *"Add a dark mode toggle"* or *"Make the hero bigger"*

---

## 📁 Project Folder Structure Reference

```
lovable-clone/
├── server.py            ← START HERE — runs the web server on port 8000
├── config.py            ← reads settings from .env
├── requirements.txt     ← all Python packages needed
├── .env                 ← YOUR API KEY (do not share)
├── .env.example         ← template for .env
├── setup.ps1            ← automated setup script (Windows)
├── SETUP.md             ← this file
│
├── agent/               ← AI brain (planning + coding agents)
├── tools/               ← tools the AI uses (terminal, file read/write)
├── context/             ← conversation memory management
├── frontend/            ← the React web UI
├── sandbox/             ← where generated projects are saved
└── tests/               ← unit tests
```

---

## 🔁 Daily Workflow (After First Setup)

Every time you want to use the app after the first setup:

```bash
# Step 1: Activate virtual environment
.\venv\Scripts\Activate.ps1      # Windows PowerShell
source venv/bin/activate          # macOS / Linux

# Step 2: Start the server
python server.py

# Step 3: Open browser
# Go to: http://localhost:8000

# Step 4: When done, stop the server
# Press Ctrl+C in the terminal
```

---

## ❌ Common Errors & Fixes

| Error | Cause | Fix |
|-------|-------|-----|
| `python not found` | Python not installed or not in PATH | Reinstall Python, tick "Add to PATH" |
| `node not found` | Node.js not installed | Download from nodejs.org |
| `ModuleNotFoundError` | venv not activated or pip install skipped | Run `pip install -r requirements.txt` |
| `NVIDIA_API_KEY missing` | `.env` not configured | Open `.env` and paste your key |
| `Port 8000 already in use` | Another app is using port 8000 | Kill it: `netstat -ano | findstr 8000` then `taskkill /PID <id> /F` |
| `Preview shows 503 error` | Dev server still starting | Wait 5 seconds and click the refresh button |
| `34 failed` in pytest | Dependencies broken | Delete `venv/`, redo Step 2 and 3 |

---

## 🧪 Running Tests

```bash
# Run all tests
python -m pytest tests/ -v

# Run only the diff engine tests
python -m pytest tests/test_diff_engine.py -v

# Run only the tool tests
python -m pytest tests/test_tools.py -v
```

---

## 📜 License
MIT — free to use, modify, and distribute.
