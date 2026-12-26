import json
from pathlib import Path

import pytest

from src.chunks import (Chunk, ChunkError, flat_chunks, flat_windows, read_chunks,
                        structure_chunks, write_chunks)
from src.parse import parse_page

ROOT = Path(__file__).resolve().parents[1]


def chunk(**overrides):
    base = dict(chunk_id="A:doc:p1:c1", condition="A", strategy="flat", document_id="doc",
                pdf_page=1, printed_page="2", reader="pymupdf", text="hello")
    return Chunk(**{**base, **overrides})


# --- schema ---

def test_valid_chunk_round_trips_through_a_dict():
    original = chunk(block_ids=["b1"], block_types=["table"], heading_path=["Top"])
    restored = Chunk.from_dict(original.to_dict())
    assert restored == original


def test_to_dict_adds_derived_fields_and_from_dict_ignores_them():
    data = chunk(text="one two three").to_dict()
    assert data["page_ref"] == "doc:p1"
    assert data["word_count"] == 3
    assert data["char_count"] == len("one two three")
    assert Chunk.from_dict(data).text == "one two three"


@pytest.mark.parametrize("bad, message", [
    ({"condition": "D"}, "condition must be one of"),
    ({"strategy": "chunky"}, "strategy must be one of"),
    ({"pdf_page": 0}, "pdf_page must be an integer >= 1"),
    ({"pdf_page": True}, "pdf_page must be an integer >= 1"),
    ({"text": "   "}, "text must be a non-empty string"),
    ({"document_id": ""}, "document_id must be a non-empty string"),
    ({"printed_page": 2}, "printed_page must be a string or None"),
    ({"heading_path": [1]}, "heading_path must be a list of strings"),
    ({"oversize": "yes"}, "oversize must be a bool"),
    ({"source": []}, "source must be a dict"),
])
def test_invalid_chunks_are_rejected(bad, message):
    with pytest.raises(ChunkError, match=message):
        chunk(**bad)


def test_block_ids_and_types_must_be_parallel():
    with pytest.raises(ChunkError, match="same length"):
        chunk(block_ids=["b1", "b2"], block_types=["table"])


def test_printed_page_may_be_none_for_front_matter():
    assert chunk(printed_page=None).printed_page is None


# --- flat windows ---

def test_windows_overlap_by_the_requested_number_of_words():
    words = [str(i) for i in range(10)]
    windows = flat_windows(" ".join(words), size=4, overlap=2)
    assert [w.split() for w in windows] == [
        ["0", "1", "2", "3"], ["2", "3", "4", "5"], ["4", "5", "6", "7"],
        ["6", "7", "8", "9"],
    ]


def test_short_text_becomes_one_window_and_empty_text_none():
    assert flat_windows("just a few words", size=120) == ["just a few words"]
    assert flat_windows("   \n  ") == []


def test_windows_cover_every_word():
    text = " ".join(str(i) for i in range(257))
    seen = {w for window in flat_windows(text, size=50, overlap=10) for w in window.split()}
    assert seen == {str(i) for i in range(257)}


def test_no_window_exceeds_the_requested_size():
    text = " ".join(str(i) for i in range(500))
    assert all(len(w.split()) <= 60 for w in flat_windows(text, size=60, overlap=15))


@pytest.mark.parametrize("size, overlap", [(0, 0), (5, 5), (5, 6), (5, -1)])
def test_bad_window_settings_are_rejected(size, overlap):
    with pytest.raises(ValueError):
        flat_windows("a b c", size=size, overlap=overlap)


def test_flat_chunks_number_themselves_and_carry_page_identity():
    chunks = flat_chunks(" ".join(["w"] * 200), condition="B", document_id="doc", pdf_page=7,
                         printed_page="3", reader="patram", size=120, overlap=30)
    assert [c.chunk_id for c in chunks] == ["B:doc:p7:c1", "B:doc:p7:c2"]
    assert all(c.page_ref == "doc:p7" and c.printed_page == "3" for c in chunks)
    assert all(c.strategy == "flat" and c.reader == "patram" for c in chunks)


def test_a_and_b_use_the_identical_window_split():
    """The fairness guarantee of the A/B comparison: one chunker, two readers."""
    text = " ".join(str(i) for i in range(400))
    a = flat_chunks(text, condition="A", document_id="d", pdf_page=1, printed_page=None,
                    reader="pymupdf")
    b = flat_chunks(text, condition="B", document_id="d", pdf_page=1, printed_page=None,
                    reader="patram")
    assert [c.text for c in a] == [c.text for c in b]


# --- structure-aware chunking ---

MARKDOWN = """# Chapter One

Opening paragraph of the chapter.

## Table section

| Year | Value |
|---|---|
| 2024 | 10 |
| 2025 | 20 |

Text after the table.
"""


def structured(markdown=MARKDOWN, **kwargs):
    page = parse_page(markdown, "doc", 4)
    return structure_chunks(page, printed_page="3", **kwargs)


def test_a_table_is_its_own_chunk_and_is_not_split():
    chunks = structured()
    tables = [c for c in chunks if "table" in c.block_types]
    assert len(tables) == 1
    # The governing heading rides along for provenance, but no other body block does.
    assert [t for t in tables[0].block_types if t != "heading"] == ["table"]
    assert "| 2024 | 10 |" in tables[0].text and "| 2025 | 20 |" in tables[0].text
    assert "Text after the table." not in tables[0].text


def test_a_long_table_stays_whole_and_is_flagged_oversize():
    rows = "\n".join(f"| row{i} | {i} |" for i in range(300))
    markdown = f"# Big\n\n| A | B |\n|---|---|\n{rows}\n"
    tables = [c for c in structured(markdown) if "table" in c.block_types]
    assert len(tables) == 1
    assert tables[0].word_count > 180
    assert tables[0].oversize is True
    assert "row299" in tables[0].text


def test_each_chunk_is_prefixed_with_its_heading_path():
    table = next(c for c in structured() if "table" in c.block_types)
    assert table.heading_path == ["Chapter One", "Table section"]
    assert table.text.startswith("Chapter One > Table section\n")


def test_heading_text_is_not_duplicated_into_the_body():
    """The prefix already carries the heading; repeating it would double its term frequency."""
    table = next(c for c in structured() if "table" in c.block_types)
    assert table.text.count("Table section") == 1
    assert table.text.count("Chapter One") == 1


def test_a_heading_is_never_indexed_on_its_own():
    for c in structured():
        assert set(c.block_types) != {"heading"}


def test_every_block_of_the_page_reaches_exactly_one_chunk():
    page = parse_page(MARKDOWN, "doc", 4)
    body = [b.id for b in page.blocks if b.type != "heading"]
    placed = [bid for c in structure_chunks(page)
              for bid, btype in zip(c.block_ids, c.block_types) if btype != "heading"]
    assert sorted(placed) == sorted(body)
    assert len(placed) == len(set(placed))


def test_a_group_never_spans_two_heading_paths():
    markdown = "# A\n\nunder a\n\n# B\n\nunder b\n"
    for c in structure_chunks(parse_page(markdown, "doc", 1)):
        assert len(set(tuple(c.heading_path) for _ in [0])) == 1
    texts = {c.heading_path[0]: c.text for c in structure_chunks(parse_page(markdown, "doc", 1))}
    assert "under b" not in texts["A"] and "under a" not in texts["B"]


def test_a_trailing_heading_with_no_body_is_still_kept():
    chunks = structure_chunks(parse_page("Body text.\n\n# Dangling\n", "doc", 1))
    assert any("Dangling" in c.text for c in chunks)


def test_an_empty_page_yields_no_chunks():
    assert structure_chunks(parse_page("", "doc", 1)) == []


def test_structure_chunks_carry_page_identity_and_block_provenance():
    for c in structured():
        assert c.condition == "C" and c.strategy == "structure"
        assert c.page_ref == "doc:p4" and c.printed_page == "3"
        assert c.block_ids and len(c.block_ids) == len(c.block_types)


# --- persistence ---

def test_chunks_round_trip_through_jsonl(tmp_path):
    chunks = structured()
    path = tmp_path / "chunks.jsonl"
    write_chunks(chunks, path)
    assert len(path.read_text(encoding="utf-8").strip().splitlines()) == len(chunks)
    assert read_chunks(path) == chunks


def test_jsonl_is_one_object_per_line(tmp_path):
    path = tmp_path / "c.jsonl"
    write_chunks(structured(), path)
    for line in path.read_text(encoding="utf-8").splitlines():
        assert json.loads(line)["condition"] == "C"


# --- regression against the real E0 output ---

def test_e0_output_chunks_without_loss():
    raw = json.loads((ROOT / "e0_results.json").read_text(encoding="utf-8"))["output_raw"]
    page = parse_page(raw, "begone-dull-care", 1)
    flat = flat_chunks(raw, condition="B", document_id="begone-dull-care", pdf_page=1,
                       printed_page=None, reader="patram")
    structure = structure_chunks(page)
    assert flat and structure
    assert all(c.word_count <= 120 for c in flat)
    assert "ANONYMOUS" in " ".join(c.text for c in flat)
    assert "ANONYMOUS" in " ".join(c.text for c in structure)
