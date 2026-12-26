"""Inspect a source PDF before it enters the pipeline.

Answers the questions the dataset manifest needs: is the file a valid PDF, how many pages
does it have, is its text searchable or does it need OCR, and which structural features
(headings, tables, images/charts, lists, multi-column text) appear on each page.

Everything here is measured with PyMuPDF only. No model inference. Page numbers are 1-based
positions in the file, matching `Page.page_number` in `src.schema`.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Iterable

import pymupdf

# A page with fewer extractable characters than this is treated as having no usable text.
MIN_CHARS_FOR_TEXT = 50
# Share of pages that must carry text before the document counts as searchable throughout.
SEARCHABLE_PAGE_SHARE = 0.95
# An image covering at least this share of the page suggests a scan rather than a figure.
FULL_PAGE_IMAGE_COVERAGE = 0.80
# A heading line is at least this much larger than the page's most common body size.
HEADING_SIZE_RATIO = 1.15
# Two text columns must be separated by a gutter at least this wide, as a share of page width.
MIN_GUTTER_SHARE = 0.04
# Share of text lines drawn turned on their side before the page counts as sideways-set.
SIDEWAYS_TEXT_SHARE = 0.60


class PdfError(ValueError):
    """The file is not a PDF that can be read."""


@dataclass
class PageReport:
    """What one page looks like structurally."""

    page_number: int
    width: float
    height: float
    chars: int
    has_text: bool
    image_count: int
    largest_image_coverage: float
    looks_scanned: bool
    tables: int
    vector_drawings: int
    has_chart_like_graphics: bool
    heading_lines: int
    list_lines: int
    columns: int
    rotation: int
    sideways_text_share: float

    @property
    def has_sideways_text(self) -> bool:
        """True if most text is drawn turned on its side within an unrotated page.

        Wide statistical tables are often typeset this way. `rotation` stays 0 because the
        page carries no /Rotate, so that field alone would miss them.
        """
        return self.sideways_text_share >= SIDEWAYS_TEXT_SHARE

    @property
    def features(self) -> list[str]:
        """Structural feature labels for this page, for the manifest and page selection."""
        out = []
        if self.heading_lines:
            out.append("headings")
        if self.tables:
            out.append("tables")
        if self.has_chart_like_graphics:
            out.append("charts")
        if self.image_count and not self.looks_scanned:
            out.append("images")
        if self.list_lines:
            out.append("lists")
        if self.columns > 1:
            out.append("multi_column")
        if self.has_sideways_text:
            out.append("sideways_text")
        if self.looks_scanned:
            out.append("scanned_page")
        if not self.has_text:
            out.append("no_text_layer")
        return out


@dataclass
class DocumentReport:
    """What the whole file looks like structurally."""

    path: str
    file_bytes: int
    sha256: str
    pdf_version: str
    total_pages: int
    is_encrypted: bool
    metadata: dict[str, Any]
    pages: list[PageReport] = field(default_factory=list)

    @property
    def pages_with_text(self) -> int:
        return sum(1 for p in self.pages if p.has_text)

    @property
    def pages_looking_scanned(self) -> int:
        return sum(1 for p in self.pages if p.looks_scanned)

    @property
    def pages_measured(self) -> int:
        """How many pages were actually inspected: all of them unless a subset was asked for."""
        return len(self.pages)

    @property
    def searchable_or_scanned(self) -> str:
        """One of: searchable, scanned, mixed, empty.

        The verdict is over the pages measured, not over total_pages, so a partial
        inspection describes its own sample instead of silently reading as "scanned".
        """
        if not self.pages:
            return "empty"
        share = self.pages_with_text / self.pages_measured
        if share >= SEARCHABLE_PAGE_SHARE:
            return "searchable"
        if share <= 1 - SEARCHABLE_PAGE_SHARE:
            return "scanned"
        return "mixed"

    @property
    def structural_features(self) -> list[str]:
        """Every feature label seen anywhere in the document, in a stable order."""
        order = ["headings", "tables", "charts", "images", "lists", "multi_column",
                 "sideways_text", "scanned_page", "no_text_layer"]
        seen = {f for p in self.pages for f in p.features}
        return [f for f in order if f in seen]

    def feature_pages(self, feature: str) -> list[int]:
        """1-based page numbers carrying a feature label."""
        return [p.page_number for p in self.pages if feature in p.features]

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["pages"] = [{**asdict(p), "features": p.features,
                          "has_sideways_text": p.has_sideways_text} for p in self.pages]
        data["summary"] = {
            "searchable_or_scanned": self.searchable_or_scanned,
            "pages_measured": self.pages_measured,
            "pages_with_text": self.pages_with_text,
            "pages_looking_scanned": self.pages_looking_scanned,
            "structural_features": self.structural_features,
        }
        return data


def sha256_of(path: Path) -> str:
    import hashlib

    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _body_font_size(spans: Iterable[dict[str, Any]]) -> float:
    """The most common font size on the page, weighted by how much text uses it."""
    weight: dict[float, int] = {}
    for span in spans:
        size = round(float(span.get("size", 0)), 1)
        weight[size] = weight.get(size, 0) + len(span.get("text", ""))
    if not weight:
        return 0.0
    return max(weight.items(), key=lambda kv: (kv[1], kv[0]))[0]


def _count_columns(blocks: list[dict[str, Any]], page_width: float) -> int:
    """Number of text columns, from gaps in the horizontal span of the text blocks.

    Blocks wider than half the page are page-spanning (titles, tables) and are ignored, so a
    page with one wide heading above two columns still reports two.
    """
    spans = [(b["bbox"][0], b["bbox"][2]) for b in blocks
             if b.get("type") == 0 and b["bbox"][2] - b["bbox"][0] < page_width * 0.5]
    if len(spans) < 4 or page_width <= 0:
        return 1
    spans.sort()
    columns, (start, end) = 1, spans[0]
    for left, right in spans[1:]:
        if left - end > page_width * MIN_GUTTER_SHARE:
            columns += 1
            start, end = left, right
        else:
            end = max(end, right)
    return columns


def _is_list_line(text: str) -> bool:
    import re

    return bool(re.match(r"\s*(?:[-*\u2022\u25cf\u25aa\u2013\u2219]|\(?[a-zA-Z0-9]{1,3}[.)])\s+\S",
                         text))


def inspect_page(page: pymupdf.Page, detect_tables: bool = True) -> PageReport:
    """Measure one page. Table detection is the slow part and can be switched off."""
    rect = page.rect
    page_area = max(rect.width * rect.height, 1.0)
    text_dict = page.get_text("dict")
    blocks = text_dict.get("blocks", [])
    lines = [line for b in blocks if b.get("type") == 0 for line in b.get("lines", [])]
    spans = [span for line in lines for span in line.get("spans", [])]

    chars = sum(len(span.get("text", "")) for span in spans)
    body_size = _body_font_size(spans)

    # line["dir"] is the writing direction: (1, 0) is upright, (0, -1) is turned 90 degrees.
    upright = sum(1 for line in lines if abs(line.get("dir", (1, 0))[0]) > 0.7)
    sideways = sum(1 for line in lines if abs(line.get("dir", (1, 0))[1]) > 0.7)
    sideways_share = sideways / (upright + sideways) if upright + sideways else 0.0

    heading_lines = list_lines = 0
    for line in lines:
        line_spans = line.get("spans", [])
        text = "".join(s.get("text", "") for s in line_spans).strip()
        if not text:
            continue
        if _is_list_line(text):
            list_lines += 1
        size = max((float(s.get("size", 0)) for s in line_spans), default=0.0)
        bold = any("bold" in str(s.get("font", "")).lower() for s in line_spans)
        if len(text) < 200 and ((body_size and size >= body_size * HEADING_SIZE_RATIO)
                                or (bold and size >= body_size and len(text) < 120)):
            heading_lines += 1

    images = page.get_image_info()
    coverages = [min(abs(pymupdf.Rect(i["bbox"]).get_area()) / page_area, 1.0) for i in images]
    largest = max(coverages, default=0.0)

    drawings = page.get_drawings()
    # A chart draws many separate paths (axes, gridlines, bars); plain rules and table borders
    # draw few. Requiring text on the page keeps full-page scans out.
    chart_like = len(drawings) >= 25 and chars > 0

    tables = 0
    if detect_tables:
        try:
            tables = len(page.find_tables().tables)
        except Exception:  # noqa: BLE001 - detection is best effort, never fatal
            tables = 0

    has_text = chars >= MIN_CHARS_FOR_TEXT
    return PageReport(
        page_number=page.number + 1,
        width=round(rect.width, 1),
        height=round(rect.height, 1),
        chars=chars,
        has_text=has_text,
        image_count=len(images),
        largest_image_coverage=round(largest, 3),
        looks_scanned=largest >= FULL_PAGE_IMAGE_COVERAGE and not has_text,
        tables=tables,
        vector_drawings=len(drawings),
        has_chart_like_graphics=chart_like,
        heading_lines=heading_lines,
        list_lines=list_lines,
        columns=_count_columns(blocks, rect.width),
        rotation=page.rotation,
        sideways_text_share=round(sideways_share, 3),
    )


def inspect_pdf(path: str | Path, detect_tables: bool = True,
                page_numbers: Iterable[int] | None = None) -> DocumentReport:
    """Open a PDF and measure it. Raises PdfError if the file is not a readable PDF.

    `page_numbers` restricts the inspection to those 1-based pages; the report still records
    the document's real total_pages.
    """
    path = Path(path)
    if not path.is_file():
        raise PdfError(f"no such file: {path}")
    with open(path, "rb") as handle:
        if handle.read(5) != b"%PDF-":
            raise PdfError(f"{path.name} does not start with a %PDF- header")
    try:
        document = pymupdf.open(path)
    except Exception as e:  # noqa: BLE001 - any failure to open means it is unusable
        raise PdfError(f"{path.name} could not be opened: {e}") from e
    with document:
        if document.needs_pass:
            raise PdfError(f"{path.name} is password protected")
        wanted = (range(1, document.page_count + 1) if page_numbers is None
                  else sorted({n for n in page_numbers if 1 <= n <= document.page_count}))
        report = DocumentReport(
            path=str(path).replace("\\", "/"),
            file_bytes=path.stat().st_size,
            sha256=sha256_of(path),
            pdf_version=path.open("rb").readline().decode("latin-1").strip().lstrip("%"),
            total_pages=document.page_count,
            is_encrypted=bool(document.is_encrypted),
            metadata={k: v for k, v in (document.metadata or {}).items() if v},
            pages=[inspect_page(document[n - 1], detect_tables=detect_tables) for n in wanted],
        )
    return report


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="Inspect PDFs and write a structural report.")
    parser.add_argument("pdfs", nargs="+", help="PDF files to inspect")
    parser.add_argument("-o", "--out", help="write the full JSON report here")
    parser.add_argument("--no-tables", action="store_true", help="skip table detection (faster)")
    parser.add_argument("--pages", help="1-based pages to inspect, e.g. 1-20,35")
    args = parser.parse_args(argv)

    selected = None
    if args.pages:
        selected = set()
        for part in args.pages.split(","):
            if "-" in part.strip("-"):
                first, last = part.split("-", 1)
                selected.update(range(int(first), int(last) + 1))
            else:
                selected.add(int(part))

    reports = {}
    for name in args.pdfs:
        try:
            report = inspect_pdf(name, detect_tables=not args.no_tables, page_numbers=selected)
        except PdfError as e:
            print(f"FAILED  {name}: {e}")
            continue
        reports[report.path] = report.to_dict()
        print(f"{Path(name).name}: {report.total_pages} pages, {report.searchable_or_scanned}, "
              f"features={','.join(report.structural_features) or 'none'}")
    if args.out:
        Path(args.out).write_text(json.dumps(reports, indent=2) + "\n", encoding="utf-8")
        print(f"wrote {args.out}")
    return 0 if reports else 1


if __name__ == "__main__":
    raise SystemExit(main())
