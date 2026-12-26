"""Tests for the diagnostic chunking variants.

These guard the two controls the diagnostic depends on: each variant must change exactly one
thing relative to condition C, and neither may alter condition C itself.
"""
import pytest

from src.chunk_variants import (BOUNDED_WORDS, split_html_table, split_pipe_table,
                               split_table_lines, structure_chunks_bounded,
                               structure_chunks_no_prefix)
from src.chunks import structure_chunks
from src.parse import parse_page

MARKDOWN = """# Chapter One

Opening paragraph.

## Table section

| Year | Value |
|---|---|
| 2024 | 10 |
| 2025 | 20 |

Text after the table.
"""


def page(markdown=MARKDOWN):
    return parse_page(markdown, "doc", 4)


def big_table(rows=200):
    body = "\n".join(f"| row{i} | {i} | {i * 2} |" for i in range(rows))
    return f"# Big\n\n## Numbers\n\n| Item | A | B |\n|---|---|---|\n{body}\n"


# --- splitting pipe tables ---

def test_a_short_table_is_not_split():
    lines = ["| A | B |", "|---|---|", "| 1 | 2 |"]
    assert split_pipe_table(lines, 120) == [lines]


def test_every_group_repeats_the_header_rows():
    lines = ["| Item | A |", "|---|---|"] + [f"| r{i} | {i} |" for i in range(60)]
    groups = split_pipe_table(lines, 20)
    assert len(groups) > 1
    for group in groups:
        assert group[0] == "| Item | A |"
        assert group[1] == "|---|---|"


def test_splitting_loses_no_body_rows_and_duplicates_none():
    body = [f"| r{i} | {i} |" for i in range(60)]
    groups = split_pipe_table(["| Item | A |", "|---|---|", *body], 20)
    recovered = [line for group in groups for line in group[2:]]
    assert recovered == body


def test_groups_respect_the_word_budget_where_rows_allow():
    lines = ["| Item | A |", "|---|---|"] + [f"| r{i} | {i} |" for i in range(60)]
    groups = split_pipe_table(lines, 40)
    assert all(len(" ".join(g).split()) <= 40 for g in groups)


def test_a_single_row_longer_than_the_budget_is_kept_whole():
    """A half row is worse than a long one."""
    long_row = "| " + " | ".join(f"cell{i}" for i in range(80)) + " |"
    groups = split_pipe_table(["| A |", "|---|", long_row], 10)
    assert any(long_row in g for g in groups)


def test_a_table_without_a_separator_is_returned_unchanged():
    lines = ["| A | B |", "| 1 | 2 |"]
    assert split_pipe_table(lines, 5) == [lines]


def test_a_header_only_table_is_returned_unchanged():
    lines = ["| A | B |", "|---|---|"]
    assert split_pipe_table(lines, 5) == [lines]


# --- splitting HTML tables ---

HTML = ["<table>", "<tr><td>Year</td><td>Value</td></tr>",
        *[f"<tr><td>20{i:02d}</td><td>{i}</td></tr>" for i in range(40)], "</table>"]


def test_html_groups_repeat_the_first_row_and_stay_wrapped():
    groups = split_html_table(HTML, 20)
    assert len(groups) > 1
    for group in groups:
        assert "<table>" in group[0].lower()
        assert "Year" in group[1]
        assert group[-1].lower().startswith("</table>")


def test_html_with_too_few_rows_is_returned_unchanged():
    lines = ["<table>", "<tr><td>only</td></tr>", "</table>"]
    assert split_html_table(lines, 5) == [lines]


def test_split_table_lines_picks_the_right_splitter():
    assert len(split_table_lines(HTML, 20)) > 1
    pipe = ["| A |", "|---|"] + [f"| r{i} |" for i in range(40)]
    assert len(split_table_lines(pipe, 10)) > 1
    assert split_table_lines(["just text"], 10) == [["just text"]]


# --- C-noprefix: changes the prefix, nothing else ---

def test_no_prefix_variant_omits_the_heading_from_searchable_text():
    chunk = next(c for c in structure_chunks_no_prefix(page()) if "table" in c.block_types)
    assert "Chapter One > Table section" not in chunk.text
    assert chunk.text.startswith("| Year | Value |")


def test_no_prefix_variant_still_carries_the_heading_path_as_metadata():
    chunk = next(c for c in structure_chunks_no_prefix(page()) if "table" in c.block_types)
    assert chunk.heading_path == ["Chapter One", "Table section"]


def test_no_prefix_variant_groups_blocks_exactly_as_condition_c_does():
    """The control: only the prefix differs."""
    c = structure_chunks(page())
    variant = structure_chunks_no_prefix(page())
    assert [x.block_ids for x in variant] == [x.block_ids for x in c]


def test_no_prefix_variant_keeps_tables_whole():
    tables = [c for c in structure_chunks_no_prefix(page(big_table())) if "table" in c.block_types]
    assert len(tables) == 1
    assert "row199" in tables[0].text


def test_a_heading_only_group_keeps_its_text_rather_than_vanishing():
    chunks = structure_chunks_no_prefix(parse_page("Body.\n\n# Dangling\n", "doc", 1))
    assert any("Dangling" in c.text for c in chunks)


def test_no_prefix_variant_is_labelled_as_a_diagnostic():
    for c in structure_chunks_no_prefix(page()):
        assert c.condition == "C-noprefix"
        assert c.strategy == "structure-noprefix"


# --- C-bounded: changes the length, nothing else ---

def test_bounded_variant_splits_a_long_table_into_several_chunks():
    tables = [c for c in structure_chunks_bounded(page(big_table())) if "table" in c.block_types]
    assert len(tables) > 1


def test_bounded_variant_repeats_the_table_header_in_every_row_group():
    for chunk in structure_chunks_bounded(page(big_table())):
        if "table" in chunk.block_types:
            assert "| Item | A | B |" in chunk.text


def test_bounded_variant_keeps_the_heading_prefix():
    chunk = next(c for c in structure_chunks_bounded(page()) if "table" in c.block_types)
    assert chunk.text.startswith("Chapter One > Table section\n")


def test_bounded_variant_loses_no_table_rows():
    text = " ".join(c.text for c in structure_chunks_bounded(page(big_table(rows=120))))
    assert all(f"row{i}" in text for i in range(120))


def test_bounded_variant_stays_within_budget_apart_from_unsplittable_rows():
    chunks = structure_chunks_bounded(page(big_table()))
    over = [c for c in chunks if c.word_count > BOUNDED_WORDS]
    assert not over, [c.word_count for c in over]


def test_bounded_variant_is_labelled_as_a_diagnostic():
    for c in structure_chunks_bounded(page()):
        assert c.condition == "C-bounded"
        assert c.strategy == "structure-bounded"


def test_bounded_chunk_ids_are_unique():
    ids = [c.chunk_id for c in structure_chunks_bounded(page(big_table()))]
    assert len(ids) == len(set(ids))


# --- the variants must not disturb condition C ---

def test_condition_c_is_unchanged_by_running_the_variants():
    before = [(c.chunk_id, c.text) for c in structure_chunks(page(big_table()))]
    structure_chunks_no_prefix(page(big_table()))
    structure_chunks_bounded(page(big_table()))
    after = [(c.chunk_id, c.text) for c in structure_chunks(page(big_table()))]
    assert before == after


def test_a_variant_label_can_never_be_mistaken_for_a_benchmark_condition():
    from src.chunks import CONDITIONS, DIAGNOSTIC_CONDITIONS
    assert set(CONDITIONS).isdisjoint(DIAGNOSTIC_CONDITIONS)
    assert CONDITIONS == ("A", "B", "C")


def test_an_unknown_condition_label_is_still_rejected():
    from src.chunks import Chunk, ChunkError
    with pytest.raises(ChunkError, match="condition must be one of"):
        Chunk(chunk_id="x", condition="D", strategy="flat", document_id="d", pdf_page=1,
              printed_page=None, reader="patram", text="t")
