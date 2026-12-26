"""Tests for src.inspect_pdf, on small PDFs built in the test itself.

No test reads a document from data/, so the suite runs without the dataset present.
"""
from __future__ import annotations

import pymupdf
import pytest

from src.inspect_pdf import (
    FULL_PAGE_IMAGE_COVERAGE,
    MIN_CHARS_FOR_TEXT,
    PdfError,
    _count_columns,
    _is_list_line,
    inspect_pdf,
)

LOREM = ("The Ministry published the revised guidelines in a circular dated the fourth of "
         "July, covering eligibility, appraisal and the release of central funds. ")


def write_pdf(path, build) -> str:
    """Build a PDF with `build(document)` and save it to `path`."""
    document = pymupdf.open()
    build(document)
    document.save(path)
    document.close()
    return str(path)


def text_pdf(path, pages: int = 1, body: str = LOREM * 3) -> str:
    def build(document):
        for _ in range(pages):
            page = document.new_page()
            page.insert_textbox(pymupdf.Rect(50, 50, 550, 750), body, fontsize=11)
    return write_pdf(path, build)


# --- file-level validation -------------------------------------------------

def test_rejects_missing_file(tmp_path):
    with pytest.raises(PdfError, match="no such file"):
        inspect_pdf(tmp_path / "absent.pdf")


def test_rejects_html_saved_as_pdf(tmp_path):
    """The RBI download returned an HTML bot-challenge page with a .pdf name."""
    fake = tmp_path / "report.pdf"
    fake.write_bytes(b"<!DOCTYPE html><html><body>Oops...</body></html>")
    with pytest.raises(PdfError, match="%PDF- header"):
        inspect_pdf(fake)


def test_rejects_truncated_pdf(tmp_path):
    broken = tmp_path / "broken.pdf"
    broken.write_bytes(b"%PDF-1.7\n" + b"\x00" * 200)
    with pytest.raises(PdfError, match="could not be opened"):
        inspect_pdf(broken)


def test_rejects_password_protected_pdf(tmp_path):
    out = tmp_path / "locked.pdf"
    document = pymupdf.open()
    document.new_page().insert_text((72, 72), "secret")
    document.save(out, encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="pw", owner_pw="pw")
    document.close()
    with pytest.raises(PdfError, match="password protected"):
        inspect_pdf(out)


def test_records_file_facts(tmp_path):
    path = text_pdf(tmp_path / "doc.pdf", pages=3)
    report = inspect_pdf(path)
    assert report.total_pages == 3
    assert len(report.pages) == 3
    assert [p.page_number for p in report.pages] == [1, 2, 3]
    assert report.file_bytes == (tmp_path / "doc.pdf").stat().st_size
    assert len(report.sha256) == 64
    assert report.pdf_version.startswith("PDF-")
    assert report.is_encrypted is False


def test_sha256_matches_hashlib(tmp_path):
    import hashlib

    path = text_pdf(tmp_path / "doc.pdf")
    expected = hashlib.sha256((tmp_path / "doc.pdf").read_bytes()).hexdigest()
    assert inspect_pdf(path).sha256 == expected


# --- searchable vs scanned -------------------------------------------------

def test_text_pdf_is_searchable(tmp_path):
    report = inspect_pdf(text_pdf(tmp_path / "doc.pdf", pages=4))
    assert report.searchable_or_scanned == "searchable"
    assert report.pages_with_text == 4
    assert report.pages_looking_scanned == 0
    assert "no_text_layer" not in report.structural_features


def test_image_only_pdf_is_scanned(tmp_path):
    """A page that is one full-bleed image with no text layer needs OCR."""
    pixmap = pymupdf.Pixmap(pymupdf.csGRAY, pymupdf.IRect(0, 0, 600, 800), False)
    pixmap.set_rect(pixmap.irect, (220,))
    png = pixmap.tobytes("png")

    def build(document):
        for _ in range(2):
            page = document.new_page(width=600, height=800)
            page.insert_image(page.rect, stream=png)
    report = inspect_pdf(write_pdf(tmp_path / "scan.pdf", build))
    assert report.searchable_or_scanned == "scanned"
    assert report.pages_with_text == 0
    assert report.pages_looking_scanned == 2
    page = report.pages[0]
    assert page.looks_scanned is True
    assert page.largest_image_coverage >= FULL_PAGE_IMAGE_COVERAGE
    assert {"scanned_page", "no_text_layer"} <= set(page.features)


def test_empty_pages_have_no_text(tmp_path):
    def build(document):
        document.new_page()
    report = inspect_pdf(write_pdf(tmp_path / "blank.pdf", build))
    assert report.pages[0].chars == 0
    assert report.pages[0].has_text is False
    # A blank page carries no image, so it is not a scan.
    assert report.pages[0].looks_scanned is False


def test_short_text_counts_as_no_text(tmp_path):
    def build(document):
        document.new_page().insert_text((72, 72), "Page 7")
    report = inspect_pdf(write_pdf(tmp_path / "stub.pdf", build))
    assert 0 < report.pages[0].chars < MIN_CHARS_FOR_TEXT
    assert report.pages[0].has_text is False


def test_mixed_document_is_mixed(tmp_path):
    pixmap = pymupdf.Pixmap(pymupdf.csGRAY, pymupdf.IRect(0, 0, 600, 800), False)
    pixmap.set_rect(pixmap.irect, (200,))
    png = pixmap.tobytes("png")

    def build(document):
        for _ in range(2):
            document.new_page(width=600, height=800).insert_textbox(
                pymupdf.Rect(50, 50, 550, 750), LOREM * 3, fontsize=11)
        for _ in range(2):
            page = document.new_page(width=600, height=800)
            page.insert_image(page.rect, stream=png)
    report = inspect_pdf(write_pdf(tmp_path / "mixed.pdf", build))
    assert report.searchable_or_scanned == "mixed"
    assert report.pages_with_text == 2
    assert report.pages_looking_scanned == 2


# --- structure -------------------------------------------------------------

def test_detects_headings_by_font_size(tmp_path):
    def build(document):
        page = document.new_page()
        page.insert_text((50, 60), "Chapter 2: State of the Economy", fontsize=22)
        page.insert_textbox(pymupdf.Rect(50, 90, 550, 700), LOREM * 4, fontsize=10)
    report = inspect_pdf(write_pdf(tmp_path / "h.pdf", build))
    assert report.pages[0].heading_lines >= 1
    assert "headings" in report.pages[0].features


def test_detects_tables(tmp_path):
    """A ruled grid with text in its cells should be found by find_tables."""
    def build(document):
        page = document.new_page()
        rows, cols = 4, 3
        x0, y0, width, height = 60, 100, 150, 30
        for r in range(rows):
            for c in range(cols):
                cell = pymupdf.Rect(x0 + c * width, y0 + r * height,
                                    x0 + (c + 1) * width, y0 + (r + 1) * height)
                page.draw_rect(cell, color=(0, 0, 0), width=0.8)
                page.insert_text((cell.x0 + 5, cell.y0 + 20), f"R{r}C{c}", fontsize=10)
    report = inspect_pdf(write_pdf(tmp_path / "t.pdf", build))
    assert report.pages[0].tables >= 1
    assert "tables" in report.pages[0].features


def test_table_detection_can_be_skipped(tmp_path):
    def build(document):
        page = document.new_page()
        for r in range(4):
            for c in range(3):
                cell = pymupdf.Rect(60 + c * 150, 100 + r * 30, 60 + (c + 1) * 150,
                                    100 + (r + 1) * 30)
                page.draw_rect(cell, color=(0, 0, 0), width=0.8)
                page.insert_text((cell.x0 + 5, cell.y0 + 20), f"R{r}C{c}", fontsize=10)
    path = write_pdf(tmp_path / "t.pdf", build)
    assert inspect_pdf(path, detect_tables=False).pages[0].tables == 0
    assert inspect_pdf(path, detect_tables=True).pages[0].tables >= 1


def test_detects_chart_like_graphics(tmp_path):
    """Many separate vector paths plus text look like a chart, not a rule."""
    def build(document):
        page = document.new_page()
        page.insert_text((50, 60), "Figure 1: Growth by sector", fontsize=12)
        for i in range(40):
            page.draw_rect(pymupdf.Rect(60 + i * 10, 400 - i * 5, 66 + i * 10, 400),
                           color=(0, 0, 1), fill=(0, 0, 1))
    report = inspect_pdf(write_pdf(tmp_path / "chart.pdf", build))
    assert report.pages[0].vector_drawings >= 25
    assert report.pages[0].has_chart_like_graphics is True
    assert "charts" in report.pages[0].features


def test_plain_text_page_is_not_chart_like(tmp_path):
    report = inspect_pdf(text_pdf(tmp_path / "plain.pdf"))
    assert report.pages[0].has_chart_like_graphics is False
    assert "charts" not in report.pages[0].features


def test_detects_lists(tmp_path):
    items = "\n".join(f"({chr(97 + i)}) eligibility criterion number {i}" for i in range(5))

    def build(document):
        document.new_page().insert_textbox(pymupdf.Rect(50, 50, 550, 400), items, fontsize=11)
    report = inspect_pdf(write_pdf(tmp_path / "l.pdf", build))
    assert report.pages[0].list_lines >= 3
    assert "lists" in report.pages[0].features


def test_records_landscape_geometry(tmp_path):
    """Wide statistical tables are printed landscape; the report must show that."""
    def build(document):
        page = document.new_page(width=842, height=595)  # A4 landscape
        page.insert_textbox(pymupdf.Rect(50, 50, 790, 540), LOREM * 3, fontsize=11)
    report = inspect_pdf(write_pdf(tmp_path / "land.pdf", build))
    assert report.pages[0].rotation == 0
    assert report.pages[0].width > report.pages[0].height


def test_geometry_follows_page_rotation(tmp_path):
    """`width`/`height` are what the reader sees, so a rotated page swaps them."""
    def build(document):
        page = document.new_page(width=842, height=595)
        page.insert_textbox(pymupdf.Rect(50, 50, 790, 540), LOREM * 3, fontsize=11)
        page.set_rotation(90)
    report = inspect_pdf(write_pdf(tmp_path / "rot.pdf", build))
    assert report.pages[0].rotation == 90
    assert (report.pages[0].width, report.pages[0].height) == (595.0, 842.0)


# --- column counting -------------------------------------------------------

def block(x0: float, x1: float) -> dict:
    return {"type": 0, "bbox": (x0, 0.0, x1, 10.0)}


def test_single_column_text():
    blocks = [block(50, 250) for _ in range(6)]
    assert _count_columns(blocks, 600) == 1


def test_two_columns_separated_by_a_gutter():
    blocks = [block(50, 250) for _ in range(3)] + [block(320, 520) for _ in range(3)]
    assert _count_columns(blocks, 600) == 2


def test_page_spanning_blocks_are_ignored():
    """A wide title above two columns must not hide the columns."""
    blocks = ([block(50, 550)]  # full-width heading
              + [block(50, 250) for _ in range(3)]
              + [block(320, 520) for _ in range(3)])
    assert _count_columns(blocks, 600) == 2


def test_too_few_blocks_is_one_column():
    assert _count_columns([block(50, 250), block(320, 520)], 600) == 1


def test_narrow_gap_is_not_a_gutter():
    blocks = [block(50, 250) for _ in range(3)] + [block(258, 450) for _ in range(3)]
    assert _count_columns(blocks, 600) == 1


def test_zero_width_page_is_one_column():
    assert _count_columns([block(0, 1) for _ in range(6)], 0) == 1


# --- list-line heuristic ---------------------------------------------------

@pytest.mark.parametrize("line", [
    "- first item",
    "* first item",
    "\u2022 first item",
    "1. first item",
    "(a) first item",
    "iv) first item",
    "  2) indented item",
])
def test_list_lines_recognised(line):
    assert _is_list_line(line) is True


@pytest.mark.parametrize("line", [
    "The Ministry published the guidelines.",
    "2025-26 was a year of consolidation.",
    "",
    "1.first item without a space",
])
def test_non_list_lines_rejected(line):
    assert _is_list_line(line) is False


# --- selection and serialisation -------------------------------------------

def test_page_numbers_restrict_the_inspection(tmp_path):
    path = text_pdf(tmp_path / "doc.pdf", pages=10)
    report = inspect_pdf(path, page_numbers=[2, 5, 7])
    assert report.total_pages == 10  # the real length, not the sample size
    assert [p.page_number for p in report.pages] == [2, 5, 7]


def test_out_of_range_page_numbers_are_dropped(tmp_path):
    path = text_pdf(tmp_path / "doc.pdf", pages=3)
    report = inspect_pdf(path, page_numbers=[0, 2, 99])
    assert [p.page_number for p in report.pages] == [2]


def test_feature_pages_lists_page_numbers(tmp_path):
    def build(document):
        document.new_page().insert_textbox(pymupdf.Rect(50, 50, 550, 700), LOREM * 3, fontsize=11)
        page = document.new_page()
        page.insert_text((50, 60), "A Large Heading", fontsize=24)
        page.insert_textbox(pymupdf.Rect(50, 90, 550, 700), LOREM * 3, fontsize=10)
    report = inspect_pdf(write_pdf(tmp_path / "doc.pdf", build))
    assert report.feature_pages("headings") == [2]
    assert report.feature_pages("tables") == []


def test_to_dict_is_json_serialisable(tmp_path):
    import json

    report = inspect_pdf(text_pdf(tmp_path / "doc.pdf", pages=2))
    data = report.to_dict()
    assert json.loads(json.dumps(data)) == data
    assert data["summary"]["searchable_or_scanned"] == "searchable"
    assert data["summary"]["pages_with_text"] == 2
    assert data["pages"][0]["features"] == report.pages[0].features
    assert data["pages"][0]["page_number"] == 1


def test_cli_writes_a_report(tmp_path, capsys):
    from src.inspect_pdf import main

    path = text_pdf(tmp_path / "doc.pdf", pages=2)
    out = tmp_path / "report.json"
    assert main([path, "-o", str(out), "--no-tables"]) == 0
    assert out.is_file()
    assert "2 pages, searchable" in capsys.readouterr().out


def test_cli_reports_a_bad_file_and_returns_nonzero(tmp_path, capsys):
    from src.inspect_pdf import main

    fake = tmp_path / "bad.pdf"
    fake.write_bytes(b"<html>not a pdf</html>")
    assert main([str(fake)]) == 1
    assert "FAILED" in capsys.readouterr().out


# --- sideways text ---------------------------------------------------------

def test_upright_page_has_no_sideways_text(tmp_path):
    report = inspect_pdf(text_pdf(tmp_path / "doc.pdf"))
    assert report.pages[0].sideways_text_share == 0.0
    assert report.pages[0].has_sideways_text is False
    assert "sideways_text" not in report.pages[0].features


def test_detects_text_turned_within_an_unrotated_page(tmp_path):
    """Wide tables are often typeset sideways on a page whose /Rotate is still 0."""
    def build(document):
        page = document.new_page(width=595, height=842)
        for i in range(12):
            page.insert_text((60 + i * 40, 700), f"Column heading {i}", fontsize=9, rotate=90)
    report = inspect_pdf(write_pdf(tmp_path / "side.pdf", build))
    page = report.pages[0]
    assert page.rotation == 0  # the page itself is not rotated
    assert page.sideways_text_share >= 0.6
    assert page.has_sideways_text is True
    assert "sideways_text" in page.features


def test_sideways_flag_reaches_the_document_summary(tmp_path):
    def build(document):
        document.new_page().insert_textbox(pymupdf.Rect(50, 50, 550, 700), LOREM * 3, fontsize=11)
        page = document.new_page()
        for i in range(12):
            page.insert_text((60 + i * 40, 700), f"Column heading {i}", fontsize=9, rotate=90)
    report = inspect_pdf(write_pdf(tmp_path / "doc.pdf", build))
    assert "sideways_text" in report.structural_features
    assert report.feature_pages("sideways_text") == [2]


def test_sideways_share_is_serialised(tmp_path):
    report = inspect_pdf(text_pdf(tmp_path / "doc.pdf"))
    data = report.to_dict()
    assert data["pages"][0]["sideways_text_share"] == 0.0
    assert data["pages"][0]["has_sideways_text"] is False


# --- partial inspection must not distort the verdict -----------------------

def test_partial_inspection_judges_only_the_pages_measured(tmp_path):
    """A 4-page sample of a 200-page searchable file is searchable, not scanned."""
    path = text_pdf(tmp_path / "long.pdf", pages=200)
    report = inspect_pdf(path, page_numbers=[3, 10, 50, 120], detect_tables=False)
    assert report.total_pages == 200
    assert report.pages_measured == 4
    assert report.pages_with_text == 4
    assert report.searchable_or_scanned == "searchable"


def test_pages_measured_is_the_whole_file_by_default(tmp_path):
    report = inspect_pdf(text_pdf(tmp_path / "doc.pdf", pages=6), detect_tables=False)
    assert report.pages_measured == report.total_pages == 6


def test_summary_reports_pages_measured(tmp_path):
    path = text_pdf(tmp_path / "doc.pdf", pages=20)
    data = inspect_pdf(path, page_numbers=[1, 2], detect_tables=False).to_dict()
    assert data["summary"]["pages_measured"] == 2
    assert data["total_pages"] == 20
