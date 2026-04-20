"""
tools/repo_map.py — Project file-tree and symbol extraction.

Walks the sandbox project directory, produces a formatted tree,
and extracts exported function/class names from JS/TS/Python source files.
"""

import ast
import re
from pathlib import Path

IGNORE_DIRS = {
    "node_modules", ".git", "__pycache__", ".venv",
    "dist", "build", ".next", ".nuxt", "coverage",
    ".turbo", ".cache",
}

IGNORE_FILES = {".DS_Store", "Thumbs.db"}

MAX_FILE_SIZE_FOR_SUMMARY = 50_000  # 50 KB

# Regex for JS/TS exported symbols
JS_EXPORT_RE = re.compile(
    r"export\s+(?:default\s+)?(?:function|const|class)\s+(\w+)"
)


class RepoMapTool:
    """Return a structured file tree + extracted symbols for the sandbox project."""

    def __init__(self, project_path: Path):
        self.root = project_path

    async def run(self) -> str:
        """Walk directory tree and return formatted map with symbols."""
        if not self.root.exists():
            return f"Project directory does not exist: {self.root}"

        lines = [f"📁 {self.root.name}/"]
        self._walk(self.root, lines, indent=1)

        # Add symbol summary for key source files
        symbols = self._extract_symbols()
        if symbols:
            lines.append("\n--- SYMBOLS ---")
            lines.extend(symbols)

        return "\n".join(lines)

    # ── Private helpers ─────────────────────────────────────────

    def _walk(self, path: Path, lines: list[str], indent: int) -> None:
        """Recursively walk *path* appending formatted lines."""
        try:
            entries = sorted(
                path.iterdir(), key=lambda p: (p.is_file(), p.name)
            )
        except PermissionError:
            return

        for entry in entries:
            if entry.name in IGNORE_DIRS:
                continue
            if entry.name in IGNORE_FILES:
                continue
            if entry.name.startswith(".") and entry.name not in (".env.example",):
                continue
            # Skip lock files
            if entry.name.endswith(".lock"):
                continue

            prefix = "  " * indent

            if entry.is_dir():
                lines.append(f"{prefix}📂 {entry.name}/")
                self._walk(entry, lines, indent + 1)
            elif entry.is_file():
                size = entry.stat().st_size
                size_str = f" ({size // 1024}KB)" if size > 1024 else ""
                lines.append(f"{prefix}📄 {entry.name}{size_str}")

    def _extract_symbols(self) -> list[str]:
        """Extract exported functions/components from JS/TS/Python files."""
        symbols: list[str] = []

        # JS / JSX / TS / TSX
        for pattern in ("*.jsx", "*.js", "*.ts", "*.tsx"):
            for f in self.root.rglob(pattern):
                if "node_modules" in str(f):
                    continue
                s = self._get_js_symbols(f)
                if s:
                    rel = f.relative_to(self.root)
                    symbols.append(f"{rel}: {', '.join(s)}")

        # Python
        for f in self.root.rglob("*.py"):
            if "node_modules" in str(f) or "__pycache__" in str(f):
                continue
            s = self._get_py_symbols(f)
            if s:
                rel = f.relative_to(self.root)
                symbols.append(f"{rel}: {', '.join(s)}")

        return symbols

    def _get_js_symbols(self, path: Path) -> list[str]:
        """Extract export function/const/class names from JS/TS files."""
        try:
            content = path.read_text(errors="ignore")
            if len(content) > MAX_FILE_SIZE_FOR_SUMMARY:
                return []
            exports = JS_EXPORT_RE.findall(content)
            return exports[:10]  # limit per file
        except Exception:
            return []

    def _get_py_symbols(self, path: Path) -> list[str]:
        """Extract class and top-level function names from Python files."""
        try:
            source = path.read_text(errors="ignore")
            if len(source) > MAX_FILE_SIZE_FOR_SUMMARY:
                return []
            tree = ast.parse(source)
            return [
                node.name
                for node in ast.walk(tree)
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
            ][:10]
        except Exception:
            return []
