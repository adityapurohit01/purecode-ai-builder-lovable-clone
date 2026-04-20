"""
tools/read_file.py — Safe file reading scoped to the sandbox.

Reads file content with path validation, UTF-8 decoding,
and a hard truncation limit to avoid token explosion.
"""

from pathlib import Path

MAX_READ_CHARS = 20_000  # ~5k tokens — enough for any component


class ReadFileTool:
    """Read file contents with sandbox path validation."""

    def __init__(self, project_path: Path):
        self.root = project_path

    async def run(self, path: str) -> str:
        """
        Read file at *path* (relative to sandbox project root).

        Returns formatted content or an error string.
        """
        target = self._resolve(path)
        if target is None:
            return f"ERROR: Path '{path}' is outside sandbox boundary."

        if not target.exists():
            return f"ERROR: File not found: {path}"

        if not target.is_file():
            return f"ERROR: '{path}' is a directory, not a file."

        try:
            content = target.read_text(encoding="utf-8", errors="replace")
        except Exception as e:
            return f"ERROR reading file: {e}"

        if len(content) > MAX_READ_CHARS:
            content = (
                content[:MAX_READ_CHARS]
                + f"\n... [TRUNCATED — {len(content)} chars total]"
            )

        return f"--- {path} ---\n{content}"

    def _resolve(self, path: str) -> Path | None:
        """Resolve *path* and ensure it stays within the sandbox root."""
        try:
            target = (self.root / path).resolve()
            # Will raise ValueError if target is not under root
            target.relative_to(self.root.resolve())
            return target
        except ValueError:
            return None
