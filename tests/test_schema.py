import copy

import pytest

from src.schema import Block, Page, SchemaError


def make_page(**changes):
    data = dict(
        document_id="doc", page_number=2, reader="patram",
        blocks=[
            Block("b1", 1, "heading", ["Budget"], level=1),
            Block("b2", 2, "heading", ["Health"], level=2, parent="b1", heading_path=["Budget"]),
            Block("b3", 3, "table", ["| a | b |"], parent="b2", heading_path=["Budget", "Health"]),
        ],
        source={"file": "doc.pdf"}, warnings=["a warning"])
    return Page(**{**data, **changes})


def test_json_round_trip_keeps_every_field_and_unicode():
    page = make_page(document_id="बजट")
    text = page.to_json()
    assert "बजट" in text
    assert Page.from_json(text) == page


def test_block_ref_identifies_document_page_and_block():
    page = make_page()
    assert page.block_ref(page.blocks[2]) == "doc:p2:b3"


def test_page_without_blocks_is_valid():
    assert make_page(blocks=[]).blocks == []


def test_flat_reader_output_fits_the_schema():
    page = make_page(reader="pymupdf", blocks=[Block("b1", 1, "paragraph", ["plain text"])])
    assert page.blocks[0].parent is None and page.blocks[0].heading_path == []


@pytest.mark.parametrize("changes, message", [
    ({"document_id": " "}, "document_id"),
    ({"reader": ""}, "reader"),
    ({"page_number": 0}, "page_number"),
    ({"page_number": "1"}, "page_number"),
    ({"page_number": True}, "page_number"),
    ({"source": None}, "source"),
    ({"warnings": "text"}, "warnings"),
    ({"blocks": [{"id": "b1"}]}, "list of Block"),
])
def test_invalid_page_fields(changes, message):
    with pytest.raises(SchemaError, match=message):
        make_page(**changes)


@pytest.mark.parametrize("index, changes, message", [
    (1, {"id": "b1"}, "duplicate id"),
    (1, {"order": 5}, "order"),
    (2, {"type": "chart"}, "unknown type"),
    (0, {"level": None}, "heading level"),
    (0, {"level": 7}, "heading level"),
    (2, {"level": 1}, "only headings"),
    (2, {"lines": []}, "no text"),
    (2, {"lines": "text"}, "list of strings"),
    (2, {"parent": "b9"}, "not an earlier heading"),
    (0, {"parent": "b2"}, "not an earlier heading"),
    (1, {"level": 1}, "not a higher level"),
    (2, {"heading_path": ["Budget"]}, "heading_path"),
])
def test_invalid_blocks(index, changes, message):
    blocks = copy.deepcopy(make_page().blocks)
    for name, value in changes.items():
        setattr(blocks[index], name, value)
    with pytest.raises(SchemaError, match=message):
        make_page(blocks=blocks)


def test_from_dict_rejects_missing_and_unknown_fields():
    data = make_page().to_dict()
    with pytest.raises(SchemaError):
        Page.from_dict({k: v for k, v in data.items() if k != "blocks"})
    with pytest.raises(SchemaError):
        Page.from_dict({**data, "extra": 1})
