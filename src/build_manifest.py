"""Build data/manifest.json from the curated spec plus measurements taken from the PDFs.

The split matters: `data/dataset_spec.json` holds only what a person decided (source URLs,
licensing evidence, why each page was chosen). Everything countable -- page totals, file
hashes, whether a page carries text, which structural features it has -- is measured here by
`src.inspect_pdf` and never typed by hand, so the manifest can be regenerated and checked.

A document whose PDF is missing is still written to the manifest, with `available: false`
and its measured fields left null, so the record of what we intended survives.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from src.inspect_pdf import DocumentReport, PdfError, inspect_pdf

SPEC_PATH = Path("data/dataset_spec.json")
MANIFEST_PATH = Path("data/manifest.json")


def _selected_page_numbers(spec: dict[str, Any]) -> list[int]:
    seen: list[int] = []
    for span in spec.get("selected_pages", []):
        for page in span["pdf_pages"]:
            if page not in seen:
                seen.append(page)
    return sorted(seen)


def _page_entry(report: DocumentReport, pdf_page: int) -> dict[str, Any]:
    page = next(p for p in report.pages if p.page_number == pdf_page)
    return {
        "pdf_page": page.page_number,
        "chars_extractable": page.chars,
        "has_text_layer": page.has_text,
        "tables_detected": page.tables,
        "images": page.image_count,
        "vector_drawings": page.vector_drawings,
        "text_columns": page.columns,
        "page_rotation": page.rotation,
        "sideways_text_share": page.sideways_text_share,
        "measured_features": page.features,
    }


def build_document(spec: dict[str, Any]) -> dict[str, Any]:
    """Merge one spec entry with measurements from its PDF."""
    entry: dict[str, Any] = {
        "document_id": spec["document_id"],
        "title": spec["title"],
        "publisher": spec["publisher"],
        "source_url": spec["source_url"],
        "source_page": spec.get("source_page"),
        "local_path": spec["local_path"],
        "publication_year": spec["publication_year"],
        "publication_year_evidence": spec["publication_year_evidence"],
        "document_type": spec["document_type"],
        "printed_page_offset": spec["printed_page_offset"],
        "printed_page_note": spec["printed_page_note"],
        "licence_status": spec["licence_status"],
        "licence_evidence": spec["licence_evidence"],
        "redistribution_permission": spec["redistribution_permission"],
        "git_tracked": spec["git_tracked"],
    }

    wanted = _selected_page_numbers(spec)
    try:
        # Two passes. The whole file, without table detection, decides whether the document
        # is searchable or scanned and which features it holds anywhere -- a verdict over a
        # handful of pages would not describe the document. Then the selected pages only,
        # with table detection, which is far too slow to run over hundreds of pages.
        whole = inspect_pdf(spec["local_path"], detect_tables=False)
        report = inspect_pdf(spec["local_path"], page_numbers=wanted)
    except PdfError as e:
        entry.update(available=False, unavailable_reason=str(e), sha256=None, file_bytes=None,
                     total_pages=None, searchable_or_scanned=None, structural_features=None,
                     pages_with_text_layer=None, pages_without_text_layer=None,
                     selected_pages=spec["selected_pages"], selected_page_count=len(wanted),
                     selected_page_measurements=None)
        return entry

    out_of_range = [n for n in wanted if n > whole.total_pages]
    if out_of_range:
        raise ValueError(f"{spec['document_id']}: selected pages past the end of the file: "
                         f"{out_of_range} (file has {whole.total_pages})")

    entry.update(
        available=True,
        sha256=whole.sha256,
        file_bytes=whole.file_bytes,
        pdf_version=whole.pdf_version,
        total_pages=whole.total_pages,
        searchable_or_scanned=whole.searchable_or_scanned,
        pages_with_text_layer=whole.pages_with_text,
        pages_without_text_layer=whole.total_pages - whole.pages_with_text,
        structural_features=whole.structural_features,
        structural_features_note=(
            "Heuristic, measured over the whole file without table detection, so 'tables' "
            "never appears here; per-page table counts are in selected_page_measurements. "
            "'charts' counts pages with 25 or more vector drawing operations and some text, "
            "which also fires on ruled table grids: it was confirmed by eye for the MoSPI "
            "report and the Economic Survey infographics and chapters, and is a known false "
            "positive for the PM-USHA guidelines and the Statistical Appendix, whose pages "
            "are tables rather than charts. Treat per-page reasons in selected_pages as the "
            "verified description."),
        selected_pages=spec["selected_pages"],
        selected_page_count=len(wanted),
        selected_page_measurements=[_page_entry(report, n) for n in wanted],
    )
    return entry


def build(spec_path: Path = SPEC_PATH) -> dict[str, Any]:
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    documents = [build_document(d) for d in spec["documents"]]
    return {
        "dataset": "PATRAM 1.5 evaluation collection",
        "built_from": str(spec_path).replace("\\", "/"),
        "note": ("Measured fields come from src.inspect_pdf; curated fields come from the "
                 "spec. Page numbers are 1-based positions in the PDF file. Printed folios "
                 "differ -- see printed_page_offset on each document."),
        "measurement_tool": "PyMuPDF via src/inspect_pdf.py",
        "document_count": len(documents),
        "selected_page_total": sum(d["selected_page_count"] for d in documents),
        "documents": documents,
        "excluded_candidates": spec.get("excluded_candidates", []),
    }


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spec", default=str(SPEC_PATH))
    parser.add_argument("-o", "--out", default=str(MANIFEST_PATH))
    args = parser.parse_args(argv)

    manifest = build(Path(args.spec))
    Path(args.out).write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
                              encoding="utf-8")
    missing = [d["document_id"] for d in manifest["documents"] if not d["available"]]
    print(f"{args.out}: {manifest['document_count']} documents, "
          f"{manifest['selected_page_total']} selected pages")
    for d in manifest["documents"]:
        state = (f"{d['total_pages']} pages, {d['searchable_or_scanned']}"
                 if d["available"] else f"UNAVAILABLE ({d['unavailable_reason']})")
        print(f"  {d['document_id']}: {state}, {d['selected_page_count']} selected")
    if missing:
        print(f"missing PDFs: {', '.join(missing)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
