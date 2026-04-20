"""
sandbox/manager.py — Sandbox directory management.

Creates and manages isolated project directories under the
configured sandbox root.  Sanitises project names to prevent
path traversal.
"""

from pathlib import Path
from config import settings


class SandboxManager:
    """Manage sandboxed project directories."""

    def __init__(self):
        self.root = Path(settings.sandbox_root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def get_project_path(self, project_name: str) -> Path:
        """
        Return the path for *project_name*, creating it if necessary.

        The name is sanitised: only alphanumerics, hyphens, and
        underscores are kept, everything else becomes a hyphen.
        """
        safe_name = "".join(
            c if c.isalnum() or c in "-_" else "-"
            for c in project_name.lower()
        ).strip("-")

        if not safe_name:
            safe_name = "unnamed-project"

        project_path = self.root / safe_name
        project_path.mkdir(parents=True, exist_ok=True)
        return project_path

    def list_projects(self) -> list[str]:
        """Return names of all existing sandbox projects."""
        if not self.root.exists():
            return []
        return [
            d.name for d in self.root.iterdir() 
            if d.is_dir() and d.name not in ("__pycache__", ".lovable") and not d.name.startswith(".")
        ]
