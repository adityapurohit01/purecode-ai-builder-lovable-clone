"""
tools/write_file.py — SEARCH/REPLACE diff engine for file creation and editing.

This is the core diff engine that allows the coding agent to make surgical
edits to files without regenerating entire contents. Uses three matching
strategies: exact, whitespace-normalized, and fuzzy line matching.
"""

import re
from pathlib import Path
from dataclasses import dataclass

# ── Markers used in the diff format ─────────────────────────────
SEARCH_MARKER = "<<<<<<< SEARCH"
SEP_MARKER = "======="
REPLACE_MARKER = ">>>>>>> REPLACE"


@dataclass
class DiffBlock:
    """Represents a single SEARCH/REPLACE diff block."""
    search: str
    replace: str


def parse_diff_blocks(diff_text: str) -> list[DiffBlock]:
    """
    Parse one or more SEARCH/REPLACE blocks from diff text.

    Format::

        <<<<<<< SEARCH
        [exact text to find]
        =======
        [replacement text]
        >>>>>>> REPLACE

    For new files, the SEARCH section is empty (content between
    ``<<<<<<< SEARCH`` and ``=======`` is blank).

    Returns a list of ``DiffBlock`` instances with search and replace strings.
    """
    blocks: list[DiffBlock] = []

    # Split on SEARCH marker — first element is content before any marker
    parts = diff_text.split(SEARCH_MARKER)

    for part in parts[1:]:  # skip content before first SEARCH
        if SEP_MARKER not in part or REPLACE_MARKER not in part:
            continue

        sep_idx = part.index(SEP_MARKER)
        replace_idx = part.index(REPLACE_MARKER)

        search_text = part[:sep_idx].strip("\n")
        replace_text = part[sep_idx + len(SEP_MARKER):replace_idx].strip("\n")

        blocks.append(DiffBlock(search=search_text, replace=replace_text))

    return blocks


def apply_diff_block(content: str, block: DiffBlock) -> tuple[str, bool]:
    """
    Apply a single diff block to *content*.

    Three matching strategies (tried in order):

    1. **Exact match** — ``block.search`` found verbatim in *content*.
    2. **Whitespace-normalized** — trailing whitespace stripped on every
       line of both *content* and *search*, then matched.
    3. **Fuzzy line match** — first and last lines of *search* are
       compared (stripped) against *content* lines to locate a candidate
       region of the same length.

    Returns ``(new_content, success)``.
    """
    # ── Empty SEARCH = new file or append ───────────────────────
    if not block.search:
        if content.strip():
            # File already has content — append
            return content + "\n" + block.replace, True
        return block.replace, True

    # ── Strategy 1: Exact match ─────────────────────────────────
    if block.search in content:
        new_content = content.replace(block.search, block.replace, 1)
        return new_content, True

    # ── Strategy 2: Normalize whitespace and retry ──────────────
    normalized_content = "\n".join(
        line.rstrip() for line in content.splitlines()
    )
    normalized_search = "\n".join(
        line.rstrip() for line in block.search.splitlines()
    )

    if normalized_search in normalized_content:
        new_normalized = normalized_content.replace(
            normalized_search, block.replace, 1
        )
        return new_normalized, True

    # ── Strategy 3: Fuzzy line match ────────────────────────────
    search_lines = block.search.splitlines()
    content_lines = content.splitlines()

    if len(search_lines) >= 2:
        first_line = search_lines[0].strip()
        last_line = search_lines[-1].strip()

        for i, line in enumerate(content_lines):
            if line.strip() == first_line:
                end_i = i + len(search_lines)
                if end_i <= len(content_lines):
                    candidate_last = content_lines[end_i - 1].strip()
                    if candidate_last == last_line:
                        # Found an approximate match by boundary lines
                        new_lines = (
                            content_lines[:i]
                            + block.replace.splitlines()
                            + content_lines[end_i:]
                        )
                        return "\n".join(new_lines), True

    # ── Strategy 3b: single-line fuzzy ──────────────────────────
    if len(search_lines) == 1:
        stripped_search = search_lines[0].strip()
        if stripped_search:
            for i, line in enumerate(content_lines):
                if line.strip() == stripped_search:
                    new_lines = (
                        content_lines[:i]
                        + block.replace.splitlines()
                        + content_lines[i + 1:]
                    )
                    return "\n".join(new_lines), True

    return content, False  # All strategies failed


class WriteFileTool:
    """Create or edit a file using SEARCH/REPLACE diff blocks."""

    def __init__(self, project_path: Path):
        self.root = project_path

    async def run(self, path: str, diff: str) -> str:
        """
        Apply SEARCH/REPLACE diff to a file.

        * Creates the file (and parent directories) if it doesn't exist.
        * Returns a status string indicating success or partial failure.
        """
        target = self._resolve(path)
        if target is None:
            return f"ERROR: Path '{path}' is outside sandbox boundary."

        # ── Parse diff blocks ───────────────────────────────────
        blocks = parse_diff_blocks(diff)
        if not blocks:
            return (
                f"ERROR: No valid SEARCH/REPLACE blocks found in diff.\n"
                f"Diff was:\n{diff[:500]}"
            )

        # ── Read existing content (or empty for new file) ───────
        if target.exists():
            try:
                content = target.read_text(encoding="utf-8")
            except Exception as e:
                return f"ERROR reading existing file: {e}"
        else:
            content = ""
            target.parent.mkdir(parents=True, exist_ok=True)

        # ── Apply each block sequentially ───────────────────────
        applied = 0
        failed_blocks: list[int] = []

        for i, block in enumerate(blocks):
            new_content, success = apply_diff_block(content, block)
            if success:
                content = new_content
                applied += 1
            else:
                failed_blocks.append(i + 1)

        # ── Write result to disk ────────────────────────────────
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
        except Exception as e:
            return f"ERROR writing file: {e}"

        if failed_blocks:
            return (
                f"WARNING: Applied {applied}/{len(blocks)} blocks to {path}. "
                f"Blocks {failed_blocks} failed (search text not found). "
                f"Use read_file('{path}') to check current content and retry."
            )

        line_count = len(content.splitlines())
        return (
            f"✅ {path}: applied {applied}/{len(blocks)} diff block(s). "
            f"File is {line_count} lines."
        )

    def _resolve(self, path: str) -> Path | None:
        """Resolve *path* relative to sandbox root. Return None if outside."""
        try:
            target = (self.root / path).resolve()
            target.relative_to(self.root.resolve())
            return target
        except ValueError:
            return None
