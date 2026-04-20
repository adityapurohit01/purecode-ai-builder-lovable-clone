# ============================================================
#  Lovable Clone — Automated Setup Script (Windows PowerShell)
#  Run this once to set up the entire project from scratch.
#  Usage: Right-click → "Run with PowerShell"
#         OR in terminal: powershell -ExecutionPolicy Bypass -File setup.ps1
# ============================================================

$ErrorActionPreference = "Stop"

function Write-Step($msg) {
    Write-Host "`n>>> $msg" -ForegroundColor Cyan
}

function Write-Success($msg) {
    Write-Host "    [OK] $msg" -ForegroundColor Green
}

function Write-Fail($msg) {
    Write-Host "    [FAIL] $msg" -ForegroundColor Red
    exit 1
}

Write-Host ""
Write-Host "============================================" -ForegroundColor Magenta
Write-Host "   LOVABLE CLONE - Automated Setup Script  " -ForegroundColor Magenta
Write-Host "============================================" -ForegroundColor Magenta
Write-Host ""

# ── Step 1: Check Python ─────────────────────────────────────
Write-Step "Checking Python installation..."
try {
    $pyVersion = python --version 2>&1
    Write-Success "Found: $pyVersion"
} catch {
    Write-Fail "Python not found. Install Python 3.11+ from https://www.python.org/downloads/"
}

# ── Step 2: Check Node.js ────────────────────────────────────
Write-Step "Checking Node.js installation..."
try {
    $nodeVersion = node --version 2>&1
    Write-Success "Found Node.js: $nodeVersion"
} catch {
    Write-Fail "Node.js not found. Install Node.js 18+ from https://nodejs.org/"
}

# ── Step 3: Check npm ────────────────────────────────────────
Write-Step "Checking npm installation..."
try {
    $npmVersion = npm --version 2>&1
    Write-Success "Found npm: $npmVersion"
} catch {
    Write-Fail "npm not found. It should come with Node.js. Reinstall Node.js."
}

# ── Step 4: Create virtual environment ──────────────────────
Write-Step "Creating Python virtual environment (venv)..."
if (Test-Path "venv") {
    Write-Success "Virtual environment already exists, skipping."
} else {
    python -m venv venv
    Write-Success "Virtual environment created at ./venv"
}

# ── Step 5: Activate venv and install dependencies ──────────
Write-Step "Installing Python dependencies from requirements.txt..."
& ".\venv\Scripts\python.exe" -m pip install --upgrade pip --quiet
& ".\venv\Scripts\pip.exe" install -r requirements.txt --quiet
Write-Success "All Python packages installed successfully."

# ── Step 6: Create .env file ─────────────────────────────────
Write-Step "Setting up environment file (.env)..."
if (Test-Path ".env") {
    Write-Success ".env already exists, skipping."
} else {
    Copy-Item ".env.example" ".env"
    Write-Host ""
    Write-Host "    [ACTION REQUIRED] Open the .env file and paste your API key:" -ForegroundColor Yellow
    Write-Host "    File location: $(Resolve-Path .env)" -ForegroundColor Yellow
    Write-Host "    Get a free key at: https://build.nvidia.com" -ForegroundColor Yellow
    Write-Host ""
}

# ── Step 7: Run tests to verify everything works ─────────────
Write-Step "Running unit tests to verify installation..."
$testResult = & ".\venv\Scripts\python.exe" -m pytest tests/ -v --tb=short 2>&1
$testLines = $testResult | Select-String "passed|failed|error"
Write-Host "    $testLines" -ForegroundColor White

if ($testResult -match "failed" -or $testResult -match "error") {
    Write-Host "    [WARNING] Some tests failed. Check output above." -ForegroundColor Yellow
} else {
    Write-Success "All tests passed."
}

# ── Done ─────────────────────────────────────────────────────
Write-Host ""
Write-Host "============================================" -ForegroundColor Magenta
Write-Host "   SETUP COMPLETE!                         " -ForegroundColor Green
Write-Host "============================================" -ForegroundColor Magenta
Write-Host ""
Write-Host " Next steps:" -ForegroundColor White
Write-Host "  1. Edit .env and add your NVIDIA_API_KEY" -ForegroundColor Yellow
Write-Host "  2. Run the server with:" -ForegroundColor White
Write-Host "       .\venv\Scripts\python.exe server.py" -ForegroundColor Cyan
Write-Host "  3. Open your browser at: http://localhost:8000" -ForegroundColor Cyan
Write-Host ""
