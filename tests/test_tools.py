"""
tests/test_tools.py — Unit tests for ReadFileTool, RepoMapTool, WriteFileTool, and TerminalTool.
"""

import pytest
import asyncio
from pathlib import Path
from tools.write_file import WriteFileTool
from tools.read_file import ReadFileTool
from tools.repo_map import RepoMapTool
from tools.terminal import TerminalTool


@pytest.fixture
def tmp_project(tmp_path: Path) -> Path:
    """Create a temporary project directory."""
    project = tmp_path / "test-project"
    project.mkdir()
    return project


# ════════════════════════════════════════════════════════════════
# WriteFileTool
# ════════════════════════════════════════════════════════════════


class TestWriteFileTool:
    @pytest.mark.asyncio
    async def test_create_new_file(self, tmp_project: Path):
        tool = WriteFileTool(tmp_project)
        diff = """<<<<<<< SEARCH
=======
export const App = () => <div>Hello</div>;
>>>>>>> REPLACE"""
        result = await tool.run("App.jsx", diff)
        assert "✅" in result
        assert (tmp_project / "App.jsx").exists()
        content = (tmp_project / "App.jsx").read_text()
        assert "Hello" in content

    @pytest.mark.asyncio
    async def test_edit_existing_file(self, tmp_project: Path):
        # Create initial file
        (tmp_project / "App.jsx").write_text(
            "export const App = () => <div>v1</div>;"
        )
        tool = WriteFileTool(tmp_project)
        diff = """<<<<<<< SEARCH
v1
=======
v2
>>>>>>> REPLACE"""
        result = await tool.run("App.jsx", diff)
        assert "✅" in result
        content = (tmp_project / "App.jsx").read_text()
        assert "v2" in content
        assert "export const App" in content  # structure preserved

    @pytest.mark.asyncio
    async def test_create_nested_directories(self, tmp_project: Path):
        tool = WriteFileTool(tmp_project)
        diff = """<<<<<<< SEARCH
=======
export function Sidebar() { return <div>Sidebar</div>; }
>>>>>>> REPLACE"""
        result = await tool.run("src/components/Sidebar.jsx", diff)
        assert "✅" in result
        assert (tmp_project / "src" / "components" / "Sidebar.jsx").exists()

    @pytest.mark.asyncio
    async def test_reject_path_outside_sandbox(self, tmp_project: Path):
        tool = WriteFileTool(tmp_project)
        diff = """<<<<<<< SEARCH
=======
malicious content
>>>>>>> REPLACE"""
        result = await tool.run("../../etc/passwd", diff)
        assert "ERROR" in result

    @pytest.mark.asyncio
    async def test_invalid_diff_format(self, tmp_project: Path):
        tool = WriteFileTool(tmp_project)
        result = await tool.run("file.txt", "not a valid diff")
        assert "ERROR" in result


# ════════════════════════════════════════════════════════════════
# ReadFileTool
# ════════════════════════════════════════════════════════════════


class TestReadFileTool:
    @pytest.mark.asyncio
    async def test_read_existing_file(self, tmp_project: Path):
        (tmp_project / "hello.txt").write_text("Hello, World!")
        tool = ReadFileTool(tmp_project)
        result = await tool.run("hello.txt")
        assert "Hello, World!" in result

    @pytest.mark.asyncio
    async def test_file_not_found(self, tmp_project: Path):
        tool = ReadFileTool(tmp_project)
        result = await tool.run("nonexistent.txt")
        assert "ERROR" in result

    @pytest.mark.asyncio
    async def test_reject_path_outside_sandbox(self, tmp_project: Path):
        tool = ReadFileTool(tmp_project)
        result = await tool.run("../../etc/passwd")
        assert "ERROR" in result

    @pytest.mark.asyncio
    async def test_truncates_large_files(self, tmp_project: Path):
        (tmp_project / "big.txt").write_text("x" * 30_000)
        tool = ReadFileTool(tmp_project)
        result = await tool.run("big.txt")
        assert "TRUNCATED" in result


# ════════════════════════════════════════════════════════════════
# RepoMapTool
# ════════════════════════════════════════════════════════════════


class TestRepoMapTool:
    @pytest.mark.asyncio
    async def test_empty_directory(self, tmp_project: Path):
        tool = RepoMapTool(tmp_project)
        result = await tool.run()
        assert tmp_project.name in result

    @pytest.mark.asyncio
    async def test_shows_files(self, tmp_project: Path):
        (tmp_project / "index.js").write_text("console.log('hello');")
        (tmp_project / "src").mkdir()
        (tmp_project / "src" / "App.jsx").write_text(
            "export default function App() {}"
        )
        tool = RepoMapTool(tmp_project)
        result = await tool.run()
        assert "index.js" in result
        assert "App.jsx" in result

    @pytest.mark.asyncio
    async def test_ignores_node_modules(self, tmp_project: Path):
        nm = tmp_project / "node_modules" / "pkg"
        nm.mkdir(parents=True)
        (nm / "index.js").write_text("module.exports = {};")
        tool = RepoMapTool(tmp_project)
        result = await tool.run()
        assert "node_modules" not in result

    @pytest.mark.asyncio
    async def test_extracts_js_symbols(self, tmp_project: Path):
        (tmp_project / "comp.jsx").write_text(
            "export function MyComponent() { return null; }"
        )
        tool = RepoMapTool(tmp_project)
        result = await tool.run()
        assert "MyComponent" in result

    @pytest.mark.asyncio
    async def test_extracts_py_symbols(self, tmp_project: Path):
        (tmp_project / "module.py").write_text(
            "class MyClass:\n    pass\n\ndef my_func():\n    pass\n"
        )
        tool = RepoMapTool(tmp_project)
        result = await tool.run()
        assert "MyClass" in result
        assert "my_func" in result


# ════════════════════════════════════════════════════════════════
# TerminalTool
# ════════════════════════════════════════════════════════════════


class TestTerminalTool:
    @pytest.mark.asyncio
    async def test_echo_command(self, tmp_project: Path):
        tool = TerminalTool(tmp_project)
        result = await tool.run("echo hello")
        assert "hello" in result

    @pytest.mark.asyncio
    async def test_blocks_destructive_commands(self, tmp_project: Path):
        tool = TerminalTool(tmp_project)
        result = await tool.run("rm -rf /")
        assert "BLOCKED" in result

    @pytest.mark.asyncio
    async def test_blocks_mkfs(self, tmp_project: Path):
        tool = TerminalTool(tmp_project)
        result = await tool.run("mkfs.ext4 /dev/sda")
        assert "BLOCKED" in result
