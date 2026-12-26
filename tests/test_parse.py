import json
import random
import re
from pathlib import Path

import pytest

from src.parse import parse_markdown, parse_page
from src.schema import Page

ROOT = Path(__file__).resolve().parents[1]


def shape(markdown):
    """(type, lines) of every block."""
    return [(b.type, b.lines) for b in parse_markdown(markdown)[0]]


def warnings(markdown):
    return parse_markdown(markdown)[1]


# --- E0 regression ---

def test_e0_output_gives_the_same_four_blocks():
    raw = json.loads((ROOT / "e0_results.json").read_text(encoding="utf-8"))["output_raw"]
    page = parse_page(raw, "begone-dull-care", 1)
    assert [(b.id, b.order, b.type, b.level, b.parent, len(b.lines)) for b in page.blocks] == [
        ("b1", 1, "heading", 1, None, 1),
        ("b2", 2, "paragraph", None, "b1", 16),
        ("b3", 3, "paragraph", None, "b1", 8),
        ("b4", 4, "paragraph", None, "b1", 1),
    ]
    source = [s.removeprefix("# ") for s in raw.split("\n") if s and not s.startswith("```")]
    assert [s for b in page.blocks for s in b.lines] == source
    assert page.warnings == []


# --- Valid input ---

def test_every_block_type_in_order():
    markdown = """# Report
Intro line one
line two

- first
- second

| Year | Total |
|---|---:|
| 2024 | 10 |

> quoted

```python
x = 1

# not a heading
```
After"""
    blocks, warns = parse_markdown(markdown)
    assert [(b.type, b.lines) for b in blocks] == [
        ("heading", ["Report"]),
        ("paragraph", ["Intro line one", "line two"]),
        ("list", ["- first", "- second"]),
        ("table", ["| Year | Total |", "|---|---:|", "| 2024 | 10 |"]),
        ("blockquote", ["quoted"]),
        ("code", ["x = 1", "", "# not a heading"]),
        ("paragraph", ["After"]),
    ]
    assert [b.id for b in blocks] == [f"b{n}" for n in range(1, 8)]
    assert blocks[5].language == "python"
    assert warns == []


def test_heading_hierarchy_with_siblings_and_skipped_levels():
    blocks, _ = parse_markdown("before\n# A\n### B\ntext\n## C\ntext\n# D\ntext")
    assert [(b.parent, b.heading_path) for b in blocks] == [
        (None, []), (None, []), ("b2", ["A"]), ("b3", ["A", "B"]),
        ("b2", ["A"]), ("b5", ["A", "C"]), (None, []), ("b7", ["D"]),
    ]


def test_list_keeps_nesting_numbers_and_loose_items():
    markdown = "1. one\n   - nested\n\n2. two\n\n   more on two\n\nAfter"
    assert shape(markdown) == [
        ("list", ["1. one", "   - nested", "2. two", "   more on two"]), ("paragraph", ["After"])]


def test_list_can_follow_a_paragraph_but_a_wrapped_year_does_not_start_one():
    assert [t for t, _ in shape("Items:\n- a")] == ["paragraph", "list"]
    assert shape("Independence came in\n1947. It was August.") == [
        ("paragraph", ["Independence came in", "1947. It was August."])]


def test_table_without_outer_pipes_and_with_escaped_pipe():
    markdown = "a | b\n--- | ---\nx \\| y | z"
    assert shape(markdown) == [("table", markdown.split("\n"))]
    assert warnings(markdown) == []


def test_html_table_is_one_block():
    markdown = "Before\n<table>\n<tr><td>1</td></tr>\n\n<tr><td># 2</td></tr>\n</table>\nAfter"
    assert shape(markdown) == [
        ("paragraph", ["Before"]),
        ("table", ["<table>", "<tr><td>1</td></tr>", "<tr><td># 2</td></tr>", "</table>"]),
        ("paragraph", ["After"])]
    assert warnings(markdown) == []


def test_indian_language_text():
    assert shape("## स्वास्थ्य बजट\n- कुल व्यय") == [
        ("heading", ["स्वास्थ्य बजट"]), ("list", ["- कुल व्यय"])]


def test_horizontal_rule_separates_blocks_and_is_not_a_heading_underline():
    assert shape("one\n---\ntwo\n* * *") == [("paragraph", ["one"]), ("paragraph", ["two"])]


def test_crlf_and_bom():
    assert shape("\ufeff# T\r\n\r\ntext\r\n") == [("heading", ["T"]), ("paragraph", ["text"])]


def test_page_fence_around_inner_code_block():
    assert shape("```markdown\n# T\n```\ncode\n```\nend\n```") == [
        ("heading", ["T"]), ("code", ["code"]), ("paragraph", ["end"])]


def test_unwrapped_page_that_starts_and_ends_with_code():
    assert [t for t, _ in shape("```\na\n```\ntext\n```\nb\n```")] == ["code", "paragraph", "code"]


# --- Malformed input ---

@pytest.mark.parametrize("markdown, expected, warning", [
    ("", [], "empty"),
    (" \n\n", [], "empty"),
    ("```markdown\n# T\ntext", [("heading", ["T"]), ("paragraph", ["text"])], "page fence is not closed"),
    ("```markdown\ntext\n```\nextra", [("paragraph", ["text", "extra"])], "after the closing page fence"),
    ("```python\nx = 1", [("code", ["x = 1"])], "code block is not closed"),
    ("##Title", [("heading", ["Title"])], "no space"),
    ("#\ntext", [("paragraph", ["text"])], "empty heading"),
    ("```\n```\ntext", [("paragraph", ["text"])], "empty code block"),
    ("```python some text\nx\n```", [("code", ["python some text", "x"])], "on a code fence line"),
    (">\ntext", [("paragraph", ["text"])], "empty blockquote"),
    ("| a | b |\n| 1 | 2 |", [("table", ["| a | b |", "| 1 | 2 |"])], "no header separator"),
    ("| a | b |\n|---|---|\n| 1 |", [("table", ["| a | b |", "|---|---|", "| 1 |"])], "different numbers"),
    ("<table>\n<tr><td>1\n# Next", [("table", ["<table>", "<tr><td>1"]), ("heading", ["Next"])],
     "HTML table is not closed"),
])
def test_malformed_input_keeps_text_and_warns(markdown, expected, warning):
    assert shape(markdown) == expected
    assert any(warning in w for w in warnings(markdown)), warnings(markdown)


@pytest.mark.parametrize("line", ["#hashtag", "####### seven", "| one row |", "-5 degrees", "**bold", "a | b"])
def test_near_miss_markup_stays_a_paragraph(line):
    assert shape(line) == [("paragraph", [line])]


def test_non_string_input_is_rejected():
    with pytest.raises(TypeError):
        parse_markdown(None)


def test_random_markup_never_crashes_loses_or_reorders_text():
    prefixes = ["", "", "# ", "## ", "##", "- ", "  - ", "1. ", "7) ", "> ", ">> ", "| ", "    ", "<table>",
                "</table>", "<tr><td>", "```python ", "```markdown ", "~~~ x "]
    bare = ["", "", "```", "```markdown", "~~~", "---", "|---|---|", "#", ">", "<table>", "</table>", "|"]
    rng = random.Random(0)
    for _ in range(20000):
        words, lines = 0, []
        for _ in range(rng.randint(1, 12)):
            if rng.random() < 0.4:
                lines.append(rng.choice(bare))
            else:
                lines.append(f"{rng.choice(prefixes)}w{words}{rng.choice(['', ' |', ' | x', ' #'])}")
                words += 1
        markdown = "\n".join(lines)
        page = parse_page(markdown, "doc", 1)  # Page validates the schema
        kept = "\n".join(b.text for b in page.blocks)
        assert re.findall(r"w\d+", kept) == [f"w{n}" for n in range(words)], markdown
        assert Page.from_json(page.to_json()) == page


def test_parse_page_carries_metadata():
    page = parse_page("# T\ntext", "budget", 7, source={"file": "budget.pdf"})
    assert (page.document_id, page.page_number, page.reader, page.source) == (
        "budget", 7, "patram", {"file": "budget.pdf"})
    assert page.block_ref(page.blocks[1]) == "budget:p7:b2"
