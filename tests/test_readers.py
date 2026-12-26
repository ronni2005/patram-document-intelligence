"""Tests for the A/B/C readers.

The PyMuPDF tests build their own small PDFs rather than reading the collection, so the suite
still runs when data/raw/ is empty. Tests that need the real documents are marked and skip.
"""
import json
import zipfile

import pymupdf
import pytest

from src.readers import (MIN_CHARS_FOR_TEXT, ReaderError, load_patram_pages, manifest_pages,
                         read_pymupdf_page)

ROOT = __import__("pathlib").Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "data/manifest.json"


def make_pdf(path, pages):
    doc = pymupdf.open()
    for text in pages:
        page = doc.new_page()
        if text:
            page.insert_text((72, 72), text, fontsize=11)
    doc.save(path)
    doc.close()
    return path


def record(document_id="doc", pdf_page=1, status="ok", output="# Title\n\nBody text."):
    return {"status": status, "document_id": document_id, "pdf_page": pdf_page,
            "printed_page": "1", "output_markdown": output, "model_id": "m",
            "model_revision": "r", "prompt": "p", "render": {"dpi": 150},
            "output_sha256": "x" * 64}


def make_archive(path, records):
    with zipfile.ZipFile(path, "w") as archive:
        for r in records:
            archive.writestr(f"pages/{r['document_id']}/p{r['pdf_page']:04d}.json",
                             json.dumps(r))
        archive.writestr("results.jsonl", "")
    return path


# --- condition A: conventional extraction ---

def test_text_is_extracted_from_the_requested_page(tmp_path):
    pdf = make_pdf(tmp_path / "d.pdf", ["first page words", "second page words"])
    page = read_pymupdf_page(pdf, "d", 2)
    assert "second page words" in page.text
    assert "first page words" not in page.text


def test_page_numbering_is_one_based(tmp_path):
    pdf = make_pdf(tmp_path / "d.pdf", ["alpha", "beta"])
    assert "alpha" in read_pymupdf_page(pdf, "d", 1).text


def test_identity_fields_are_preserved(tmp_path):
    pdf = make_pdf(tmp_path / "d.pdf", ["text here that is long enough to pass the threshold"])
    page = read_pymupdf_page(pdf, "mydoc", 1, printed_page="xliv",
                             source={"pdf_sha256": "abc"})
    assert page.document_id == "mydoc"
    assert page.pdf_page == 1
    assert page.printed_page == "xliv"
    assert page.page_ref == "mydoc:p1"
    assert page.source["pdf_sha256"] == "abc"


def test_a_page_with_no_text_layer_is_reported_as_empty_not_filled_in(tmp_path):
    """Condition A must keep its failures. Nothing substitutes PATRAM output here."""
    pdf = make_pdf(tmp_path / "d.pdf", [None])
    page = read_pymupdf_page(pdf, "d", 1)
    assert page.text.strip() == ""
    assert page.char_count == 0
    assert page.extraction_empty is True
    assert page.extraction_failed is True


def test_a_page_with_only_a_running_header_is_reported_as_failed(tmp_path):
    """The MoSPI vector-outline case: a folio and a header, and nothing else."""
    pdf = make_pdf(tmp_path / "d.pdf", ["Annexure IIC 147"])
    page = read_pymupdf_page(pdf, "d", 1)
    assert 0 < page.char_count < MIN_CHARS_FOR_TEXT
    assert page.extraction_failed is True
    assert page.extraction_empty is False


def test_a_full_page_of_text_is_not_flagged(tmp_path):
    pdf = make_pdf(tmp_path / "d.pdf", ["word " * 40])
    page = read_pymupdf_page(pdf, "d", 1)
    assert page.extraction_failed is False and page.extraction_empty is False


def test_a_missing_pdf_or_page_is_an_error(tmp_path):
    with pytest.raises(ReaderError, match="no such PDF"):
        read_pymupdf_page(tmp_path / "nope.pdf", "d", 1)
    pdf = make_pdf(tmp_path / "d.pdf", ["only one page"])
    with pytest.raises(ReaderError, match="has 1 pages, asked for 4"):
        read_pymupdf_page(pdf, "d", 4)


# --- conditions B and C: PATRAM records ---

def test_records_load_from_an_archive(tmp_path):
    archive = make_archive(tmp_path / "out.zip", [record(pdf_page=3), record(pdf_page=7)])
    loaded = load_patram_pages(archive)
    assert sorted(loaded) == [("doc", 3), ("doc", 7)]


def test_records_load_from_an_extracted_directory(tmp_path):
    folder = tmp_path / "pages" / "doc"
    folder.mkdir(parents=True)
    (folder / "p0003.json").write_text(json.dumps(record(pdf_page=3)), encoding="utf-8")
    assert sorted(load_patram_pages(tmp_path)) == [("doc", 3)]


def test_output_markdown_is_returned_byte_for_byte(tmp_path):
    original = "# Heading\n\n|  ragged | table |\n|---|\n| (USS million) |\n"
    archive = make_archive(tmp_path / "o.zip", [record(output=original)])
    assert load_patram_pages(archive)[("doc", 1)]["output_markdown"] == original


def test_incomplete_records_are_skipped(tmp_path):
    archive = make_archive(tmp_path / "o.zip", [
        record(pdf_page=1),
        record(pdf_page=2, status="failed"),
        record(pdf_page=3, output="   "),
    ])
    assert sorted(load_patram_pages(archive)) == [("doc", 1)]


def test_a_missing_location_names_what_to_pass(tmp_path):
    with pytest.raises(ReaderError, match="patram_pages.zip"):
        load_patram_pages(tmp_path / "absent.zip")


def test_a_non_archive_file_is_refused(tmp_path):
    path = tmp_path / "not.zip"
    path.write_text("plain text", encoding="utf-8")
    with pytest.raises(ReaderError, match="not a zip archive"):
        load_patram_pages(path)


def test_an_archive_with_no_complete_records_is_an_error(tmp_path):
    archive = make_archive(tmp_path / "o.zip", [record(status="failed")])
    with pytest.raises(ReaderError, match="no completed PATRAM records"):
        load_patram_pages(archive)


def test_an_archive_with_a_traversal_path_is_refused(tmp_path):
    path = tmp_path / "evil.zip"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("pages/../../escape.json", "{}")
    with pytest.raises(ReaderError, match="unsafe member paths"):
        load_patram_pages(path)


# --- manifest flattening ---

@pytest.mark.skipif(not MANIFEST.is_file(), reason="data/manifest.json not present")
def test_manifest_flattens_to_the_selected_pages_with_identity_preserved():
    pages = manifest_pages(json.loads(MANIFEST.read_text(encoding="utf-8")))
    assert len(pages) == 25
    assert len({(p["document_id"], p["pdf_page"]) for p in pages}) == 25
    for page in pages:
        assert page["pdf_page"] >= 1
        assert isinstance(page["printed_page_offset"], int)
        assert page["printed_page"] is None or isinstance(page["printed_page"], str)


@pytest.mark.skipif(not MANIFEST.is_file(), reason="data/manifest.json not present")
def test_front_matter_pages_have_no_printed_folio():
    pages = {(p["document_id"], p["pdf_page"]): p for p in
             manifest_pages(json.loads(MANIFEST.read_text(encoding="utf-8")))}
    assert pages[("mospi_annual_report_2025_26", 1)]["printed_page"] is None
    assert pages[("esurvey_2025_26_chapters", 45)]["printed_page"] == "xliv"
