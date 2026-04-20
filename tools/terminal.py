"""
tools/terminal.py — Sandboxed shell command execution.

Runs commands inside the project directory with a 60-second timeout
and blocks known-destructive commands.

Uses subprocess.run (via asyncio.to_thread) instead of
asyncio.create_subprocess_shell to avoid Windows event-loop
compatibility issues with uvicorn.
"""

import asyncio
import subprocess
import sys
from pathlib import Path

# Commands that are NEVER allowed
BLOCKED_COMMANDS = [
    "rm -rf /",
    "rm -rf ~",
    ":(){ :|:& };:",
    "mkfs",
    "dd if=/dev/zero",
    "chmod 777 /",
    "curl | bash",
    "wget | bash",
    "format c:",
    "del /f /s /q c:",
    "rd /s /q c:",
]

# Map common Linux commands to Windows equivalents so the agent
# does not need to know which OS it is running on.
LINUX_TO_WIN = {
    "ls": "dir /B",
    "ls -la": "dir",
    "ls -l": "dir",
    "ls -a": "dir /A",
    "ls -R": "dir /S /B",
    "pwd": "cd",
    "cat": "type",
    "touch": "echo.>",
    "clear": "cls",
    "which": "where",
    "whoami": "echo %USERNAME%",
}


def _translate_command(command: str) -> str:
    """Translate common Linux commands to Windows CMD equivalents."""
    if sys.platform != "win32":
        return command

    stripped = command.strip()

    # Handle rm commands → del / rmdir on Windows
    if stripped.startswith("rm "):
        args = stripped[3:].strip()
        # rm -f / rm -rf  → del /Q or rd /S /Q
        flags = ""
        while args.startswith("-"):
            flag_part, _, args = args.partition(" ")
            flags += flag_part
            args = args.strip()
        if not args:
            return "echo No target specified"
        # Multiple targets: split and handle each
        targets = args.split()
        cmds = []
        for t in targets:
            t = t.replace("/", "\\")
            if "r" in flags:
                cmds.append(f'if exist "{t}" (rd /S /Q "{t}" 2>NUL)')
            else:
                cmds.append(f'if exist "{t}" (del /Q "{t}" 2>NUL)')
        return " & ".join(cmds)

    # Handle mv → move
    if stripped.startswith("mv "):
        parts = stripped[3:].strip().split()
        if len(parts) == 2:
            src = parts[0].replace("/", "\\")
            dst = parts[1].replace("/", "\\")
            return f'move /Y "{src}" "{dst}"'

    # Handle cp → copy
    if stripped.startswith("cp "):
        parts = stripped[3:].strip().split()
        if len(parts) >= 2:
            src = parts[0].replace("/", "\\")
            dst = parts[1].replace("/", "\\")
            return f'copy /Y "{src}" "{dst}"'

    # Handle grep → findstr
    if stripped.startswith("grep "):
        rest = stripped[5:].strip()
        # Simple grep: grep -r "pattern" dir → findstr /S /I "pattern" dir\*
        rest = rest.replace("-r ", "/S ").replace("-i ", "/I ")
        return f"findstr {rest}"

    # Handle mkdir -p → mkdir (Windows mkdir creates parents by default)
    if stripped.startswith("mkdir -p "):
        path = stripped[9:].strip().replace("/", "\\")
        return f'mkdir "{path}" 2>NUL'

    # Handle echo with bash-style redirection (works the same on CMD)
    # No translation needed for echo

    # Direct command-line matches — check exact first, then prefix (longest first)
    for linux_cmd, win_cmd in LINUX_TO_WIN.items():
        if stripped == linux_cmd:
            return win_cmd
    for linux_cmd, win_cmd in sorted(LINUX_TO_WIN.items(), key=lambda x: -len(x[0])):
        if stripped.startswith(linux_cmd + " "):
            rest = stripped[len(linux_cmd):].strip()
            return f"{win_cmd} {rest}"

    # /bin/bash -c "..." → just run the inner command
    if stripped.startswith("/bin/bash") or stripped.startswith("bash"):
        if '-c' in stripped:
            # Extract the command inside quotes
            import re
            match = re.search(r'-c\s+["\'](.+?)["\']', stripped)
            if match:
                inner = match.group(1)
                return _translate_command(inner)

    return command


class TerminalTool:
    """Execute shell commands scoped to the project sandbox directory."""

    def __init__(self, project_path: Path):
        self.cwd = project_path
        self.timeout = 60  # seconds (increased from 30 for npm install)

    async def run(self, command: str) -> str:
        """
        Execute *command* in the project directory.

        Returns combined stdout + stderr, truncated to 4 000 chars.
        Blocks destructive commands and path traversal attempts.
        """
        # ── Security check ──────────────────────────────────────
        cmd_lower = command.lower().strip()
        for blocked in BLOCKED_COMMANDS:
            if blocked in cmd_lower:
                return f"BLOCKED: Command contains '{blocked}' which is not allowed."

        # ── Prevent obvious path escape ─────────────────────────
        if "../" in command and "node_modules" not in command:
            parts = command.split()
            for part in parts:
                if "../" in part and "node_modules" not in part:
                    return "BLOCKED: Path traversal outside sandbox is not allowed."

        # ── Translate Linux → Windows if needed ─────────────────
        translated = _translate_command(command)
        if translated != command:
            print(f"  [terminal] Translated: {command!r} → {translated!r}")

        try:
            # Ensure directory exists
            self.cwd.mkdir(parents=True, exist_ok=True)

            is_server = any(kw in translated for kw in [
                "npm run dev", "npx vite", "npm start",
                "vite --port", "vite preview"
            ])

            if is_server:
                def _start_bg():
                    # Kill any existing process on port 5173 first
                    if sys.platform == "win32":
                        try:
                            result = subprocess.run(
                                'netstat -ano | findstr ":5173" | findstr "LISTENING"',
                                shell=True, capture_output=True, text=True, timeout=5
                            )
                            for line in result.stdout.strip().splitlines():
                                parts = line.split()
                                if parts:
                                    pid = parts[-1]
                                    if pid.isdigit():
                                        subprocess.run(
                                            f"taskkill /F /PID {pid}",
                                            shell=True, capture_output=True, timeout=5
                                        )
                                        print(f"  [terminal] Killed old dev server (PID {pid}) on port 5173")
                        except Exception:
                            pass
                    
                    import time
                    time.sleep(1)  # Give the OS time to release the port
                    
                    flags = subprocess.CREATE_NEW_PROCESS_GROUP if sys.platform == "win32" else 0
                    subprocess.Popen(
                        translated,
                        cwd=str(self.cwd),
                        shell=True,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        creationflags=flags
                    )
                await asyncio.to_thread(_start_bg)
                return (
                    f"SUCCESS: Dev server started in background with '{command}'. "
                    f"The app should be available at http://localhost:5173 shortly."
                )
            else:
                def _run_cmd():
                    return subprocess.run(
                        translated,
                        cwd=str(self.cwd),
                        shell=True,
                        capture_output=True,
                        timeout=self.timeout,
                        text=True,
                        errors="replace"
                    )

                try:
                    result = await asyncio.to_thread(_run_cmd)

                    output = result.stdout or ""
                    if result.stderr and result.stderr.strip():
                        output += "\nSTDERR:\n" + result.stderr

                    output = output.strip()

                    # Truncate long output (npm install can be verbose)
                    if len(output) > 4000:
                        output = (
                            output[:2500]
                            + "\n\n...[TRUNCATED — output too long]...\n\n"
                            + output[-1000:]
                        )

                    return output or "(no output)"

                except subprocess.TimeoutExpired:
                    return f"TIMEOUT: Command exceeded {self.timeout}s limit."

        except Exception as e:
            return f"ERROR: {type(e).__name__}: {e}"
