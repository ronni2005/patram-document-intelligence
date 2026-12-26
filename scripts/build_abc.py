"""Build the A/B/C chunk sets and BM25 indexes over the 25 selected pages.

    python scripts/build_abc.py                          # reads ./patram_pages.zip
    python scripts/build_abc.py --patram path/to/dir      # or an extracted output directory
    python scripts/build_abc.py --out data/processed      # where artefacts go

Conditions:
    A  PyMuPDF text layer   + flat chunking        conventional baseline
    B  PATRAM Markdown      + flat chunking        same chunker as A
    C  PATRAM Markdown      + structure chunking   headings, tables, hierarchy preserved

A and B call the same `flat_chunks`, so A/B isolates the reader. B and C read the same PATRAM
records, so B/C isolates the chunking strategy. Pages where PyMuPDF extracts little or nothing
stay that way in A and are reported, never backfilled from PATRAM.

Artefacts written to --out:
    chunks_A.jsonl, chunks_B.jsonl, chunks_C.jsonl
    index_A.json, index_B.json, index_C.json
    build_report.json
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.bm25 import B, BM25Index, K1
from src.chunks import (FLAT_OVERLAP, FLAT_WORDS, STRUCTURE_WORDS, flat_chunks,
                        structure_chunks, write_chunks)
from src.parse import parse_page
from src.readers import load_patram_pages, manifest_pages, read_pymupdf_page

MANIFEST_PATH = ROOT / "data/manifest.json"
DEFAULT_PATRAM = ROOT / "patram_pages.zip"
DEFAULT_OUT = ROOT / "data/processed"


def build(manifest_path: Path, patram_location: Path, out_dir: Path) -> dict:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    pages = manifest_pages(manifest)
    patram = load_patram_pages(patram_location)
    print(f"manifest: {len(pages)} selected pages | PATRAM records: {len(patram)}")

    chunks = {"A": [], "B": [], "C": []}
    baseline_failures, baseline_empty, missing_patram, parser_warnings = [], [], [], []

    for page in pages:
        key = (page["document_id"], page["pdf_page"])
        common = dict(document_id=page["document_id"], pdf_page=page["pdf_page"],
                      printed_page=page["printed_page"])

        # --- A: conventional extraction, failures preserved as failures ---
        pdf_path = ROOT / page["local_path"]
        if pdf_path.is_file():
            baseline = read_pymupdf_page(pdf_path, page["document_id"], page["pdf_page"],
                                         page["printed_page"],
                                         source={"local_path": page["local_path"],
                                                 "pdf_sha256": page["pdf_sha256"],
                                                 "printed_page_offset": page["printed_page_offset"]})
            if baseline.extraction_empty:
                baseline_empty.append(baseline.page_ref)
            elif baseline.extraction_failed:
                baseline_failures.append({"page_ref": baseline.page_ref,
                                          "chars": baseline.char_count})
            chunks["A"] += flat_chunks(baseline.text, condition="A", reader="pymupdf",
                                       source=baseline.source, **common)
        else:
            print(f"  WARNING: PDF missing for {key}, condition A has no text for it")

        # --- B and C: the same PATRAM record, untouched ---
        record = patram.get(key)
        if record is None:
            missing_patram.append(f"{page['document_id']}:p{page['pdf_page']}")
            continue
        markdown = record["output_markdown"]
        provenance = {"model_id": record["model_id"], "model_revision": record["model_revision"],
                      "prompt": record["prompt"], "render_dpi": record["render"]["dpi"],
                      "output_sha256": record["output_sha256"],
                      "printed_page_offset": page["printed_page_offset"]}

        chunks["B"] += flat_chunks(markdown, condition="B", reader="patram",
                                   source=provenance, **common)

        parsed = parse_page(markdown, page["document_id"], page["pdf_page"],
                            reader="patram", source=provenance)
        if parsed.warnings:
            parser_warnings.append({"page_ref": f"{page['document_id']}:p{page['pdf_page']}",
                                    "warnings": parsed.warnings})
        chunks["C"] += structure_chunks(parsed, condition="C",
                                        printed_page=page["printed_page"], source=provenance)

    out_dir.mkdir(parents=True, exist_ok=True)
    report = {
        "built_from": {"manifest": str(manifest_path.relative_to(ROOT)),
                       "patram": str(patram_location)},
        "selected_pages": len(pages),
        "patram_records_loaded": len(patram),
        "settings": {"flat_words": FLAT_WORDS, "flat_overlap": FLAT_OVERLAP,
                     "structure_words": STRUCTURE_WORDS, "bm25_k1": K1, "bm25_b": B},
        "conditions": {},
        "baseline_extraction_empty": baseline_empty,
        "baseline_extraction_failed": baseline_failures,
        "missing_patram_records": missing_patram,
        "parser_warnings": parser_warnings,
    }

    for condition in ("A", "B", "C"):
        items = chunks[condition]
        write_chunks(items, out_dir / f"chunks_{condition}.jsonl")
        index = BM25Index([c.chunk_id for c in items], [c.text for c in items])
        index.save(out_dir / f"index_{condition}.json")
        covered = sorted({c.page_ref for c in items})
        words = [c.word_count for c in items]
        report["conditions"][condition] = {
            "reader": items[0].reader if items else None,
            "strategy": items[0].strategy if items else None,
            "chunks": len(items),
            "pages_with_at_least_one_chunk": len(covered),
            "pages_with_no_chunk": sorted({f"{p['document_id']}:p{p['pdf_page']}"
                                           for p in pages} - set(covered)),
            "total_words": sum(words),
            "mean_words_per_chunk": round(sum(words) / len(words), 1) if words else 0,
            "max_words_in_a_chunk": max(words, default=0),
            "oversize_chunks": sum(1 for c in items if c.oversize),
            "vocabulary_size": index.vocabulary_size,
        }
        print(f"  {condition}: {len(items):>4} chunks, {len(covered):>2}/{len(pages)} pages, "
              f"vocab {index.vocabulary_size}")

    (out_dir / "build_report.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--manifest", default=str(MANIFEST_PATH))
    parser.add_argument("--patram", default=str(DEFAULT_PATRAM),
                        help="patram_pages.zip or a directory of extracted outputs")
    parser.add_argument("--out", default=str(DEFAULT_OUT))
    args = parser.parse_args(argv)

    report = build(Path(args.manifest), Path(args.patram), Path(args.out))

    print(f"\nwrote chunks_[ABC].jsonl, index_[ABC].json and build_report.json to {args.out}")
    if report["baseline_extraction_empty"]:
        print(f"condition A, no text at all: {report['baseline_extraction_empty']}")
    if report["baseline_extraction_failed"]:
        print("condition A, below the readable threshold: "
              + ", ".join(f"{f['page_ref']} ({f['chars']} chars)"
                          for f in report["baseline_extraction_failed"]))
    if report["missing_patram_records"]:
        print(f"MISSING PATRAM records: {report['missing_patram_records']}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
