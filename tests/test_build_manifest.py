"""Tests for src.build_manifest, on a spec and PDFs built in the test itself."""
from __future__ import annotations

import json

import pymupdf
import pytest

from src.build_manifest import build, build_document

LOREM = "The Ministry published the revised guidelines covering eligibility and appraisal. "


def make_pdf(path, pages: int = 5) -> str:
    document = pymupdf.open()
    for _ in range(pages):
        document.new_page().insert_textbox(pymupdf.Rect(50, 50, 550, 750), LOREM * 4, fontsize=11)
    document.save(path)
    document.close()
    return str(path)


def spec_entry(local_path: str, **over) -> dict:
    entry = {
        "document_id": "doc_a",
        "title": "A Report",
        "publisher": "Some Ministry",
        "source_url": "https://example.gov.in/a.pdf",
        "source_page": "https://example.gov.in/",
        "local_path": local_path,
        "publication_year": 2026,
        "publication_year_evidence": "printed on the cover",
        "document_type": "government_annual_report",
        "printed_page_offset": -2,
        "printed_page_note": "printed folio = PDF page - 2",
        "licence_status": "no explicit licence found",
        "licence_evidence": "no notice in the PDF",
        "redistribution_permission": "unclear",
        "git_tracked": False,
        "selected_pages": [
            {"pdf_pages": [2], "printed_pages": ["x"], "reason": "a table"},
            {"pdf_pages": [4], "printed_pages": ["y"], "reason": "a chart"},
        ],
    }
    entry.update(over)
    return entry


def write_spec(tmp_path, entries, excluded=None):
    path = tmp_path / "spec.json"
    path.write_text(json.dumps({"documents": entries, "excluded_candidates": excluded or []}),
                    encoding="utf-8")
    return path


def test_merges_curated_and_measured_fields(tmp_path):
    pdf = make_pdf(tmp_path / "a.pdf", pages=5)
    entry = build_document(spec_entry(pdf))
    assert entry["available"] is True
    assert entry["title"] == "A Report"                 # curated
    assert entry["redistribution_permission"] == "unclear"
    assert entry["total_pages"] == 5                    # measured
    assert len(entry["sha256"]) == 64
    assert entry["file_bytes"] > 0
    assert entry["selected_page_count"] == 2


def test_document_verdict_uses_the_whole_file_not_the_sample(tmp_path):
    """Regression: judging a 2-page sample against total_pages called everything scanned."""
    pdf = make_pdf(tmp_path / "a.pdf", pages=60)
    entry = build_document(spec_entry(pdf))
    assert entry["total_pages"] == 60
    assert entry["searchable_or_scanned"] == "searchable"
    assert entry["pages_with_text_layer"] == 60
    assert entry["pages_without_text_layer"] == 0


def test_measures_each_selected_page(tmp_path):
    pdf = make_pdf(tmp_path / "a.pdf", pages=5)
    entry = build_document(spec_entry(pdf))
    assert [m["pdf_page"] for m in entry["selected_page_measurements"]] == [2, 4]
    for m in entry["selected_page_measurements"]:
        assert m["has_text_layer"] is True
        assert m["chars_extractable"] > 0
        assert "measured_features" in m


def test_duplicate_page_numbers_are_counted_once(tmp_path):
    pdf = make_pdf(tmp_path / "a.pdf", pages=5)
    spec = spec_entry(pdf, selected_pages=[
        {"pdf_pages": [2, 3], "printed_pages": ["a", "b"], "reason": "r1"},
        {"pdf_pages": [3], "printed_pages": ["b"], "reason": "r2"},
    ])
    entry = build_document(spec)
    assert entry["selected_page_count"] == 2
    assert [m["pdf_page"] for m in entry["selected_page_measurements"]] == [2, 3]


def test_missing_pdf_is_recorded_not_fatal(tmp_path):
    entry = build_document(spec_entry(str(tmp_path / "absent.pdf")))
    assert entry["available"] is False
    assert "no such file" in entry["unavailable_reason"]
    assert entry["total_pages"] is None
    assert entry["sha256"] is None
    # The curated record survives so we still know what was intended.
    assert entry["selected_page_count"] == 2
    assert entry["selected_pages"][0]["reason"] == "a table"


def test_page_past_the_end_of_the_file_is_an_error(tmp_path):
    pdf = make_pdf(tmp_path / "a.pdf", pages=3)
    spec = spec_entry(pdf, selected_pages=[
        {"pdf_pages": [99], "printed_pages": ["z"], "reason": "typo"}])
    with pytest.raises(ValueError, match="past the end"):
        build_document(spec)


def test_build_totals_and_excluded_candidates(tmp_path):
    a = make_pdf(tmp_path / "a.pdf", pages=5)
    b = make_pdf(tmp_path / "b.pdf", pages=8)
    spec = write_spec(
        tmp_path,
        [spec_entry(a), spec_entry(b, document_id="doc_b")],
        excluded=[{"document_id": "doc_c", "status": "not_downloaded", "reason": "blocked"}],
    )
    manifest = build(spec)
    assert manifest["document_count"] == 2
    assert manifest["selected_page_total"] == 4
    assert [d["document_id"] for d in manifest["documents"]] == ["doc_a", "doc_b"]
    assert manifest["excluded_candidates"][0]["document_id"] == "doc_c"


def test_manifest_is_json_serialisable(tmp_path):
    spec = write_spec(tmp_path, [spec_entry(make_pdf(tmp_path / "a.pdf"))])
    manifest = build(spec)
    assert json.loads(json.dumps(manifest, ensure_ascii=False)) == manifest
