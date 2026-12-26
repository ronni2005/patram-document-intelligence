"""The two document readers the A/B/C comparison contrasts.

`read_pymupdf_page` is condition A's reader: conventional text-layer extraction. It reports
what PyMuPDF actually returns, including nothing at all. The dataset was chosen partly for
pages where that fails (MoSPI PDF pages 152 and 156 draw their table text as vector outlines,
so 37 and 38 characters come back out of 515 and 820 drawing operations), and those failures
are the measurement. Nothing here substitutes PATRAM output for missing baseline text.

`load_patram_pages` is the loader for conditions B and C: it reads the saved inference records
produced by `03_patram_batch.ipynb`, from either the downloaded zip or an extracted directory.
The records are read only; their `output_markdown` is passed through untouched.
"""
from __future__ import annotations

import json
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pymupdf

# Below this many extracted characters a page is reported as a baseline extraction failure.
# It matches MIN_CHARS_FOR_TEXT in src/inspect_pdf.py, which data/manifest.json was built with.
MIN_CHARS_FOR_TEXT = 50


class ReaderError(ValueError):
    """A source could not be read."""


@dataclass
class BaselinePage:
    """One page as conventional extraction sees it."""

    document_id: str
    pdf_page: int
    printed_page: str | None
    text: str
    char_count: int
    extraction_failed: bool          # below MIN_CHARS_FOR_TEXT: effectively unreadable
    extraction_empty: bool           # literally no characters at all
    source: dict[str, Any] = field(default_factory=dict)

    @property
    def page_ref(self) -> str:
        return f"{self.document_id}:p{self.pdf_page}"


def read_pymupdf_page(pdf_path, document_id: str, pdf_page: int,
                      printed_page: str | None = None,
                      source: dict[str, Any] | None = None) -> BaselinePage:
    """Extract one page's text layer with PyMuPDF, exactly as it comes.

    `pdf_page` is 1-based, matching `Page.page_number` and `data/manifest.json`. The text is
    not cleaned, de-hyphenated or reordered: condition A is meant to be the conventional
    approach, not an improved one.
    """
    pdf_path = Path(pdf_path)
    if not pdf_path.is_file():
        raise ReaderError(f"no such PDF: {pdf_path}")
    with pymupdf.open(pdf_path) as pdf:
        if not 1 <= pdf_page <= pdf.page_count:
            raise ReaderError(f"{pdf_path.name} has {pdf.page_count} pages, asked for {pdf_page}")
        text = pdf[pdf_page - 1].get_text()
    stripped = text.strip()
    return BaselinePage(
        document_id=document_id, pdf_page=pdf_page, printed_page=printed_page,
        text=text, char_count=len(stripped),
        extraction_failed=len(stripped) < MIN_CHARS_FOR_TEXT,
        extraction_empty=not stripped,
        source=dict(source or {}),
    )


def load_patram_pages(location) -> dict[tuple[str, int], dict[str, Any]]:
    """Load every completed PATRAM record, keyed by (document_id, pdf_page).

    `location` is either the downloaded archive (`patram_pages.zip`) or a directory holding the
    extracted `pages/<document_id>/pNNNN.json` tree. Only records with `status == "ok"` and a
    non-empty output are returned, the same definition of complete the notebook resumes on.
    """
    location = Path(location)
    if not location.exists():
        raise ReaderError(
            f"no PATRAM outputs at {location}. Point --patram at patram_pages.zip or at a "
            f"directory containing pages/<document_id>/pNNNN.json")

    if location.is_file():
        if not zipfile.is_zipfile(location):
            raise ReaderError(f"{location} is not a zip archive")
        with zipfile.ZipFile(location) as archive:
            unsafe = [n for n in archive.namelist()
                      if n.startswith("/") or ".." in Path(n).parts]
            if unsafe:
                raise ReaderError(f"archive has unsafe member paths: {unsafe[:3]}")
            names = [n for n in archive.namelist()
                     if n.startswith("pages/") and n.endswith(".json")]
            payloads = [archive.read(n).decode("utf-8") for n in sorted(names)]
    else:
        files = sorted(location.glob("pages/*/p*.json"))
        if not files:
            files = sorted(location.glob("*/p*.json"))
        payloads = [f.read_text(encoding="utf-8") for f in files]

    records: dict[tuple[str, int], dict[str, Any]] = {}
    for payload in payloads:
        record = json.loads(payload)
        if record.get("status") != "ok" or not record.get("output_markdown", "").strip():
            continue
        key = (record["document_id"], int(record["pdf_page"]))
        if key in records:
            raise ReaderError(f"two records for {key}")
        records[key] = record
    if not records:
        raise ReaderError(f"no completed PATRAM records found in {location}")
    return records


def manifest_pages(manifest: dict[str, Any]) -> list[dict[str, Any]]:
    """The selected pages of every available document, flattened and in manifest order.

    Each entry carries the identity fields every condition must preserve: `document_id`,
    `pdf_page` (position in the file), `printed_page` (the folio a citation should quote) and
    `printed_page_offset`.
    """
    pages = []
    for document in manifest["documents"]:
        for selection in document["selected_pages"]:
            for pdf_page, printed in zip(selection["pdf_pages"], selection["printed_pages"]):
                pages.append({
                    "document_id": document["document_id"],
                    "title": document["title"],
                    "local_path": document["local_path"],
                    "pdf_sha256": document.get("sha256"),
                    "pdf_page": int(pdf_page),
                    "printed_page": printed,
                    "printed_page_offset": document["printed_page_offset"],
                    "reason": selection["reason"],
                })
    return pages
