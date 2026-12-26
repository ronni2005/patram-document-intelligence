"""Run the query set against the A, B and C indexes and score Recall@K and MRR.

    python scripts/run_retrieval.py
    python scripts/run_retrieval.py --k 20 --processed data/processed

Every condition is retrieved with identical settings: the same query strings, the same
tokeniser, the same BM25 parameters, the same `k`, and the same page-level scoring. The only
things that differ between the three runs are the reader and the chunking strategy, which is
the comparison the project set out to make.

Artefacts:
    data/processed/retrieval_<condition>.json   ranked results and per-query metrics
    data/reports/retrieval_metrics.json         summary only, no document text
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
from src.chunks import read_chunks
from src.metrics import evaluate, ranked_pages

DEFAULT_PROCESSED = ROOT / "data/processed"
QUERIES_PATH = ROOT / "data/queries/retrieval_queries.json"
REPORT_PATH = ROOT / "data/reports/retrieval_metrics.json"
KS = (1, 3, 5, 10)


def run_condition(condition: str, processed: Path, queries: list[dict], k: int) -> dict:
    chunks = read_chunks(processed / f"chunks_{condition}.jsonl")
    index = BM25Index.load(processed / f"index_{condition}.json")
    page_of = {c.chunk_id: c.page_ref for c in chunks}
    printed_of = {c.page_ref: c.printed_page for c in chunks}
    if set(index.doc_ids) != set(page_of):
        raise SystemExit(f"condition {condition}: index and chunk file disagree; rerun build_abc.py")

    per_query = []
    for query in queries:
        hits = index.search(query["query"], k=k)
        pages = ranked_pages(hits, page_of)
        per_query.append({
            "query_id": query["query_id"],
            "query": query["query"],
            "verified_from": query["verified_from"],
            "relevant_pages": query["relevant_pages"],
            "retrieved_pages": pages,
            # printed folio of each retrieved page, which is what a citation must quote
            "retrieved_printed_pages": [printed_of.get(p) for p in pages],
            "retrieved_chunks": [{"chunk_id": cid, "score": score, "page_ref": page_of[cid]}
                                 for cid, score in hits],
        })

    scored = evaluate(per_query, ks=KS)
    merged = []
    for original, row in zip(per_query, scored["per_query"]):
        merged.append({**original, **{key: row[key] for key in row
                                      if key not in ("relevant_pages", "retrieved_pages")}})
    return {
        "condition": condition,
        "reader": chunks[0].reader if chunks else None,
        "strategy": chunks[0].strategy if chunks else None,
        "chunks": len(chunks),
        "settings": {"k": k, "bm25_k1": K1, "bm25_b": B, "ks": list(KS)},
        "summary": scored["summary"],
        "per_query": merged,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--processed", default=str(DEFAULT_PROCESSED))
    parser.add_argument("--queries", default=str(QUERIES_PATH))
    parser.add_argument("--k", type=int, default=10, help="chunks retrieved per query")
    args = parser.parse_args(argv)

    processed = Path(args.processed)
    query_data = json.loads(Path(args.queries).read_text(encoding="utf-8"))
    queries = query_data["queries"]
    print(f"query set {query_data['query_set']}: {len(queries)} queries, k={args.k}\n")

    results = {}
    for condition in ("A", "B", "C"):
        result = run_condition(condition, processed, queries, args.k)
        (processed / f"retrieval_{condition}.json").write_text(
            json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        results[condition] = result

    labels = {"A": "PyMuPDF + flat", "B": "PATRAM + flat", "C": "PATRAM + structure"}
    header = f"{'':<22}" + "".join(f"{m:>11}" for m in ("MRR", *[f'Recall@{k}' for k in KS]))
    print(header)
    for condition in ("A", "B", "C"):
        s = results[condition]["summary"]
        row = f"{condition} {labels[condition]:<20}"[:22]
        row += f"{s['MRR']:>11.3f}" + "".join(f"{s[f'Recall@{k}']:>11.3f}" for k in KS)
        print(row)

    # Where conditions disagree, listed so every aggregate can be traced to its queries.
    print("\nper-query first relevant rank (- = not retrieved):")
    print(f"{'query':<6} {'verified_from':<15} {'A':>4} {'B':>4} {'C':>4}  gold page")
    for i, query in enumerate(queries):
        ranks = []
        for condition in ("A", "B", "C"):
            rank = results[condition]["per_query"][i]["first_relevant_rank"]
            ranks.append(f"{rank:>4}" if rank else "   -")
        print(f"{query['query_id']:<6} {query['verified_from']:<15}"
              + "".join(ranks) + f"  {query['relevant_pages'][0]}")

    summary = {
        "query_set": query_data["query_set"],
        "queries": len(queries),
        "settings": {"k": args.k, "bm25_k1": K1, "bm25_b": B,
                     "relevance": "page level; a chunk list is collapsed to pages, "
                                  "each page taking its best chunk's rank"},
        "conditions": {c: {"label": labels[c], "reader": results[c]["reader"],
                           "strategy": results[c]["strategy"], "chunks": results[c]["chunks"],
                           **results[c]["summary"]} for c in ("A", "B", "C")},
        "queries_grounded_in_pdf_text_layer": sum(
            1 for q in queries if q["verified_from"] == "pdf_text_layer"),
        "queries_grounded_in_patram_output_only": sum(
            1 for q in queries if q["verified_from"] == "patram_output"),
    }
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n",
                           encoding="utf-8")
    print(f"\nwrote retrieval_[ABC].json to {processed}")
    print(f"wrote the metrics summary to {REPORT_PATH.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
