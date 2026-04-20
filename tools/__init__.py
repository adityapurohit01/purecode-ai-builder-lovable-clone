"""
tools/__init__.py — ToolRouter that dispatches agent tool calls to implementations.

The ToolRouter is the single entry point used by the CodingAgent to
execute tool calls.  It lazily creates tool instances once a project
path is set, and wraps every execution in a try/except so the agent
always receives a string result (never an uncaught exception).
"""

from pathlib import Path
from tools.terminal import TerminalTool
from tools.repo_map import RepoMapTool
from tools.read_file import ReadFileTool
from tools.write_file import WriteFileTool


class ToolRouter:
    """Dispatch agent tool calls to the correct tool implementation."""

    def __init__(self, sandbox_manager):
        self.sandbox = sandbox_manager
        self.project_path: Path | None = None
        self._tools: dict = {}

    def set_project_path(self, path: Path) -> None:
        """Create tool instances scoped to *path*."""
        self.project_path = path
        self._tools = {
            "terminal": TerminalTool(path),
            "repo_map": RepoMapTool(path),
            "read_file": ReadFileTool(path),
            "write_file": WriteFileTool(path),
        }

    async def execute(self, tool_name: str, args: dict) -> str:
        """
        Execute a tool by name with the provided arguments.

        Always returns a string — errors are formatted as
        ``"ERROR: ..."`` rather than raised.
        """
        if not self._tools:
            return "ERROR: No project path set. Create a plan first."

        if tool_name not in self._tools:
            return f"ERROR: Unknown tool '{tool_name}'. Available: {list(self._tools.keys())}"

        try:
            result = await self._tools[tool_name].run(**args)
            return result
        except TypeError as e:
            return f"ERROR in {tool_name}: Invalid arguments — {e}"
        except Exception as e:
            return f"ERROR in {tool_name}: {type(e).__name__}: {e}"
