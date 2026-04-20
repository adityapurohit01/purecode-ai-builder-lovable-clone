"""
tests/test_diff_engine.py — Unit tests for the SEARCH/REPLACE diff engine.

Tests all three matching strategies (exact, whitespace-normalized, fuzzy)
plus new file creation and multi-block diffs.
"""

import pytest
from tools.write_file import parse_diff_blocks, apply_diff_block, DiffBlock


# ════════════════════════════════════════════════════════════════
# parse_diff_blocks tests
# ════════════════════════════════════════════════════════════════


class TestParseDiffBlocks:
    def test_single_block(self):
        diff = """<<<<<<< SEARCH
function hello() {
  return 'world';
}
=======
function hello() {
  return 'universe';
}
>>>>>>> REPLACE"""
        blocks = parse_diff_blocks(diff)
        assert len(blocks) == 1
        assert "hello" in blocks[0].search
        assert "universe" in blocks[0].replace

    def test_new_file_block(self):
        """Empty SEARCH section means new file."""
        diff = """<<<<<<< SEARCH
=======
export const App = () => <div>Hello</div>;
>>>>>>> REPLACE"""
        blocks = parse_diff_blocks(diff)
        assert len(blocks) == 1
        assert blocks[0].search == ""
        assert "Hello" in blocks[0].replace

    def test_multiple_blocks(self):
        diff = """<<<<<<< SEARCH
const x = 1;
=======
const x = 42;
>>>>>>> REPLACE

<<<<<<< SEARCH
const y = 2;
=======
const y = 99;
>>>>>>> REPLACE"""
        blocks = parse_diff_blocks(diff)
        assert len(blocks) == 2
        assert "42" in blocks[0].replace
        assert "99" in blocks[1].replace

    def test_no_valid_blocks(self):
        blocks = parse_diff_blocks("just some random text")
        assert len(blocks) == 0

    def test_missing_replace_marker(self):
        diff = """<<<<<<< SEARCH
hello
=======
world"""
        # Missing >>>>>>> REPLACE — should produce no blocks
        blocks = parse_diff_blocks(diff)
        assert len(blocks) == 0

    def test_preserves_indentation(self):
        diff = """<<<<<<< SEARCH
    function indented() {
        return true;
    }
=======
    function indented() {
        return false;
    }
>>>>>>> REPLACE"""
        blocks = parse_diff_blocks(diff)
        assert len(blocks) == 1
        assert "    function" in blocks[0].search
        assert "    function" in blocks[0].replace


# ════════════════════════════════════════════════════════════════
# apply_diff_block tests — Strategy 1: Exact match
# ════════════════════════════════════════════════════════════════


class TestExactMatch:
    def test_simple_replacement(self):
        content = "function hello() {\n  return 'world';\n}"
        block = DiffBlock(
            search="function hello() {\n  return 'world';\n}",
            replace="function hello() {\n  return 'universe';\n}",
        )
        result, success = apply_diff_block(content, block)
        assert success
        assert "universe" in result
        assert "world" not in result

    def test_partial_replacement(self):
        content = "const x = 1;\nconst y = 2;\nconst z = 3;"
        block = DiffBlock(search="const y = 2;", replace="const y = 99;")
        result, success = apply_diff_block(content, block)
        assert success
        assert "const x = 1;" in result
        assert "const y = 99;" in result
        assert "const z = 3;" in result

    def test_only_replaces_first_occurrence(self):
        content = "aaa\nbbb\naaa"
        block = DiffBlock(search="aaa", replace="ccc")
        result, success = apply_diff_block(content, block)
        assert success
        assert result == "ccc\nbbb\naaa"


# ════════════════════════════════════════════════════════════════
# apply_diff_block tests — Strategy 2: Whitespace-normalized
# ════════════════════════════════════════════════════════════════


class TestWhitespaceNormalized:
    def test_trailing_whitespace(self):
        content = "function foo() {   \n  return 1;  \n}"
        block = DiffBlock(
            search="function foo() {\n  return 1;\n}",
            replace="function foo() {\n  return 2;\n}",
        )
        result, success = apply_diff_block(content, block)
        assert success
        assert "return 2" in result

    def test_crlf_vs_lf(self):
        content = "line1\r\n  line2\r\n"
        block = DiffBlock(
            search="line1\n  line2",
            replace="changed1\n  changed2",
        )
        # Whitespace normalization strips \r via rstrip
        result, success = apply_diff_block(content, block)
        assert success
        assert "changed1" in result


# ════════════════════════════════════════════════════════════════
# apply_diff_block tests — Strategy 3: Fuzzy line match
# ════════════════════════════════════════════════════════════════


class TestFuzzyMatch:
    def test_fuzzy_by_boundary_lines(self):
        content = "  function foo() {\n    return 1;\n    // extra comment\n  }"
        block = DiffBlock(
            search="function foo() {\n    return 1;\n    // extra comment\n}",
            replace="function foo() {\n    return 2;\n}",
        )
        result, success = apply_diff_block(content, block)
        assert success
        assert "return 2" in result

    def test_single_line_fuzzy(self):
        content = "  const x = 1;  \nconst y = 2;"
        block = DiffBlock(
            search="const x = 1;",
            replace="const x = 42;",
        )
        result, success = apply_diff_block(content, block)
        assert success
        assert "42" in result


# ════════════════════════════════════════════════════════════════
# apply_diff_block tests — New file creation
# ════════════════════════════════════════════════════════════════


class TestNewFile:
    def test_empty_search_creates_content(self):
        block = DiffBlock(
            search="",
            replace="export const App = () => <div>Hello</div>;",
        )
        result, success = apply_diff_block("", block)
        assert success
        assert "Hello" in result

    def test_empty_search_appends_to_existing(self):
        block = DiffBlock(search="", replace="// new content")
        result, success = apply_diff_block("// existing", block)
        assert success
        assert "existing" in result
        assert "new content" in result


# ════════════════════════════════════════════════════════════════
# apply_diff_block tests — Failure cases
# ════════════════════════════════════════════════════════════════


class TestFailureCases:
    def test_no_match_returns_false(self):
        content = "function foo() { return 1; }"
        block = DiffBlock(
            search="function bar() { return 2; }",
            replace="function bar() { return 3; }",
        )
        result, success = apply_diff_block(content, block)
        assert not success
        assert result == content  # unchanged


# ════════════════════════════════════════════════════════════════
# Multi-block application
# ════════════════════════════════════════════════════════════════


class TestMultiBlock:
    def test_sequential_application(self):
        content = "const x = 1;\nconst y = 2;"
        blocks = [
            DiffBlock(search="const x = 1;", replace="const x = 10;"),
            DiffBlock(search="const y = 2;", replace="const y = 20;"),
        ]
        for block in blocks:
            content, success = apply_diff_block(content, block)
            assert success
        assert "const x = 10;" in content
        assert "const y = 20;" in content
