"""Verify the retrieval query set's page labels against the source documents.

    python scripts/check_queries.py

For every query this checks that its `grounding` string is present on the page it claims and
absent from all 24 other selected pages, so the gold label does not rest on anybody's memory.
Where `verified_from` is `pdf_text_layer` the check runs against the PDF's own text, which no
reader influences. Where it is `patram_output` the page has no usable text layer and the check
runs against PATRAM's saved output instead; those queries are listed separately because
condition A is expected to fail them.

Exit code 0 only if every query grounds on exactly the page it names.
"""
from __future__ import annotations

import argparse
import json
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pymupdf

from src.readers import load_patram_pages, manifest_pages

QUERIES_PATH = ROOT / "data/queries/retrieval_queries.json"
MANIFEST_PATH = ROOT / "data/manifest.json"
DEFAULT_PATRAM = ROOT / "patram_pages.zip"


def normalise(text: str) -> str:
    return " ".join(unicodedata.normalize("NFC", text).lower().split())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--queries", default=str(QUERIES_PATH))
    parser.add_argument("--manifest", default=str(MANIFEST_PATH))
    parser.add_argument("--patram", default=str(DEFAULT_PATRAM))
    args = parser.parse_args(argv)

    manifest = json.loads(Path(args.manifest).read_text(encoding="utf-8"))
    pages = manifest_pages(manifest)
    patram = load_patram_pages(Path(args.patram))

    pdf_text, patram_text = {}, {}
    for page in pages:
        ref = f"{page['document_id']}:p{page['pdf_page']}"
        path = ROOT / page["local_path"]
        if path.is_file():
            with pymupdf.open(path) as pdf:
                pdf_text[ref] = normalise(pdf[page["pdf_page"] - 1].get_text())
        record = patram.get((page["document_id"], page["pdf_page"]))
        if record:
            patram_text[ref] = normalise(record["output_markdown"])

    data = json.loads(Path(args.queries).read_text(encoding="utf-8"))
    queries = data["queries"]
    valid_refs = {f"{p['document_id']}:p{p['pdf_page']}" for p in pages}

    problems, by_source = [], {"pdf_text_layer": 0, "patram_output": 0}
    print(f"{'query':<6} {'source':<16} {'gold page':<34} grounding")
    for q in queries:
        gold = q["relevant_pages"]
        source = q["verified_from"]
        corpus = pdf_text if source == "pdf_text_layer" else patram_text
        needle = normalise(q["grounding"])

        unknown = [r for r in gold if r not in valid_refs]
        if unknown:
            problems.append(f"{q['query_id']}: page not in the manifest: {unknown}")
            continue
        hits = sorted(ref for ref, text in corpus.items() if needle in text)
        missing_gold = [r for r in gold if r not in hits]
        extra = [r for r in hits if r not in gold]
        if missing_gold:
            problems.append(f"{q['query_id']}: grounding {q['grounding']!r} NOT found on "
                            f"{missing_gold} in {source}")
        if extra:
            problems.append(f"{q['query_id']}: grounding {q['grounding']!r} also appears on "
                            f"{extra} - not unique")
        by_source[source] += 1
        mark = "ok " if not (missing_gold or extra) else "BAD"
        print(f"{q['query_id']:<6} {source:<16} {gold[0]:<34} {mark} {q['grounding']!r}")

    ids = [q["query_id"] for q in queries]
    if len(set(ids)) != len(ids):
        problems.append("duplicate query_ids")
    covered = {r for q in queries for r in q["relevant_pages"]}
    uncovered = sorted(valid_refs - covered)

    print(f"\nqueries: {len(queries)} | grounded in the PDF text layer: "
          f"{by_source['pdf_text_layer']} | grounded in PATRAM output only: "
          f"{by_source['patram_output']}")
    print(f"selected pages covered by at least one query: {len(covered)}/{len(valid_refs)}")
    if uncovered:
        print(f"pages with no query: {uncovered}")
    if problems:
        print(f"\n{len(problems)} PROBLEM(S):")
        for p in problems:
            print(f"  {p}")
        return 1
    print("\nevery query grounds on exactly the page it names.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
