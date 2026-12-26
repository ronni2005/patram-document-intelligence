"""Targeted B/C diagnostic: why did structure-aware chunking score below flat chunking?

    python scripts/diagnose_bc.py

Part 1 lists every query whose gold page ranks differently in B and C, with the chunks, word
counts, heading prefixes, BM25 scores and ranks behind the change.
Parts 2 and 3 build two diagnostic variants and score them on the same 25 queries:

    C-noprefix   C's grouping, heading path as metadata only   isolates the prefix
    C-bounded    C's prefixes, tables split into row groups    isolates chunk length

Part 4 reports all four side by side.

These variants are diagnostics, not benchmark conditions. Conditions A, B and C and their
artefacts are read only and are never rewritten by this script; everything it produces lands in
data/processed/diagnostics/ and data/reports/bc_diagnostic.json.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.bm25 import B as BM25_B, BM25Index, K1
from src.chunk_variants import BOUNDED_WORDS, structure_chunks_bounded, structure_chunks_no_prefix
from src.chunks import read_chunks, write_chunks
from src.metrics import evaluate, ranked_pages
from src.parse import parse_page
from src.readers import load_patram_pages, manifest_pages

PROCESSED = ROOT / "data/processed"
DIAG_DIR = PROCESSED / "diagnostics"
QUERIES_PATH = ROOT / "data/queries/retrieval_queries.json"
REPORT_PATH = ROOT / "data/reports/bc_diagnostic.json"
KS = (1, 3, 5, 10)
K = 10


def load_existing(condition: str):
    chunks = read_chunks(PROCESSED / f"chunks_{condition}.jsonl")
    index = BM25Index.load(PROCESSED / f"index_{condition}.json")
    return chunks, index


def score_set(label: str, chunks, queries, k: int = K) -> dict:
    """Index a chunk set and score it. Identical settings for every label."""
    index = BM25Index([c.chunk_id for c in chunks], [c.text for c in chunks])
    by_id = {c.chunk_id: c for c in chunks}
    page_of = {c.chunk_id: c.page_ref for c in chunks}
    per_query = []
    for query in queries:
        hits = index.search(query["query"], k=k)
        per_query.append({
            "query_id": query["query_id"], "query": query["query"],
            "relevant_pages": query["relevant_pages"],
            "retrieved_pages": ranked_pages(hits, page_of),
            "hits": [{"chunk_id": cid, "score": s, "page_ref": page_of[cid],
                      "words": by_id[cid].word_count} for cid, s in hits],
        })
    scored = evaluate(per_query, ks=KS)
    words = [c.word_count for c in chunks]
    return {
        "label": label, "chunks": len(chunks), "index": index, "by_id": by_id,
        "summary": scored["summary"],
        "per_query": {row["query_id"]: row for row in scored["per_query"]},
        "hits": {q["query_id"]: q["hits"] for q in per_query},
        "stats": {"mean_words": round(sum(words) / len(words), 1) if words else 0,
                  "median_words": sorted(words)[len(words) // 2] if words else 0,
                  "max_words": max(words, default=0),
                  "chunks_over_180_words": sum(1 for w in words if w > 180),
                  "oversize_chunks": sum(1 for c in chunks if c.oversize),
                  "pages_covered": len({c.page_ref for c in chunks})},
    }


def rank_of(result: dict, query_id: str):
    return result["per_query"][query_id]["first_relevant_rank"]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--patram", default=str(ROOT / "patram_pages.zip"))
    args = parser.parse_args(argv)

    queries = json.loads(QUERIES_PATH.read_text(encoding="utf-8"))["queries"]
    manifest = json.loads((ROOT / "data/manifest.json").read_text(encoding="utf-8"))
    patram = load_patram_pages(Path(args.patram))

    b_chunks, _ = load_existing("B")
    c_chunks, _ = load_existing("C")
    results = {"B": score_set("B  PATRAM + flat", b_chunks, queries),
               "C": score_set("C  PATRAM + structure", c_chunks, queries)}

    # Guard: re-scoring the saved chunk sets must reproduce the committed metrics exactly.
    for condition in ("B", "C"):
        saved = json.loads((PROCESSED / f"retrieval_{condition}.json").read_text(encoding="utf-8"))
        if round(saved["summary"]["MRR"], 6) != round(results[condition]["summary"]["MRR"], 6):
            raise SystemExit(f"condition {condition} does not reproduce its saved MRR; "
                             f"rerun scripts/build_abc.py and scripts/run_retrieval.py")
    print("conditions B and C reproduce their saved metrics exactly.\n")

    # ---------------------------------------------------------------- Part 1
    print("=" * 78)
    print("PART 1  Queries whose gold page ranks differently in B and C")
    print("=" * 78)
    differing = [q for q in queries
                 if rank_of(results["B"], q["query_id"]) != rank_of(results["C"], q["query_id"])]
    print(f"{len(differing)} of {len(queries)} queries differ\n")

    diagnosis = []
    for query in differing:
        qid = query["query_id"]
        gold = set(query["relevant_pages"])
        print(f"--- {qid}  {query['query']}")
        print(f"    gold page: {query['relevant_pages'][0]}  |  rank in B: "
              f"{rank_of(results['B'], qid)}  rank in C: {rank_of(results['C'], qid)}")
        entry = {"query_id": qid, "query": query["query"],
                 "gold_pages": query["relevant_pages"],
                 "rank_B": rank_of(results["B"], qid), "rank_C": rank_of(results["C"], qid),
                 "top_chunks": {}}
        for condition in ("B", "C"):
            hits = results[condition]["hits"][qid]
            print(f"    {condition} top 5:")
            rows = []
            for position, hit in enumerate(hits[:5], 1):
                mark = "<<< GOLD" if hit["page_ref"] in gold else ""
                print(f"      {position}. {hit['score']:>7.3f} {hit['words']:>4}w "
                      f"{hit['page_ref']:<36} {mark}")
                rows.append({"rank": position, **hit, "is_gold": hit["page_ref"] in gold})
            gold_chunks = [c for c in results[condition]["by_id"].values()
                           if c.page_ref in gold]
            print(f"      gold page's own chunks: {len(gold_chunks)}, words "
                  f"{[c.word_count for c in gold_chunks]}")
            entry["top_chunks"][condition] = rows
            entry[f"gold_page_chunk_words_{condition}"] = [c.word_count for c in gold_chunks]
        diagnosis.append(entry)
        print()

    # ---------------------------------------------------------------- Parts 2 and 3
    print("=" * 78)
    print("PARTS 2 and 3  Building the diagnostic variants")
    print("=" * 78)
    variants = {"C-noprefix": [], "C-bounded": []}
    for page in manifest_pages(manifest):
        record = patram.get((page["document_id"], page["pdf_page"]))
        if record is None:
            continue
        provenance = {"model_revision": record["model_revision"],
                      "output_sha256": record["output_sha256"]}
        parsed = parse_page(record["output_markdown"], page["document_id"], page["pdf_page"],
                            reader="patram", source=provenance)
        variants["C-noprefix"] += structure_chunks_no_prefix(
            parsed, printed_page=page["printed_page"], source=provenance)
        variants["C-bounded"] += structure_chunks_bounded(
            parsed, printed_page=page["printed_page"], source=provenance)

    DIAG_DIR.mkdir(parents=True, exist_ok=True)
    labels = {"C-noprefix": "C-noprefix  heading path as metadata only",
              "C-bounded": f"C-bounded   tables split, <= {BOUNDED_WORDS} words"}
    for name, chunks in variants.items():
        write_chunks(chunks, DIAG_DIR / f"chunks_{name}.jsonl")
        results[name] = score_set(labels[name], chunks, queries)
        print(f"  {name}: {len(chunks)} chunks, max {results[name]['stats']['max_words']}w, "
              f"{results[name]['stats']['oversize_chunks']} oversize")

    # ---------------------------------------------------------------- Part 4
    order = ["B", "C", "C-noprefix", "C-bounded"]
    print("\n" + "=" * 78)
    print("PART 4  Comparison")
    print("=" * 78)
    print(f"{'':<40}{'MRR':>8}" + "".join(f"{'R@'+str(k):>8}" for k in KS))
    for name in order:
        s = results[name]["summary"]
        print(f"{results[name]['label']:<40}{s['MRR']:>8.3f}"
              + "".join(f"{s[f'Recall@{k}']:>8.3f}" for k in KS))

    print(f"\n{'':<40}{'chunks':>8}{'mean w':>8}{'med w':>8}{'max w':>8}{'>180w':>8}{'pages':>7}")
    for name in order:
        st = results[name]["stats"]
        print(f"{results[name]['label']:<40}{results[name]['chunks']:>8}"
              f"{st['mean_words']:>8.1f}{st['median_words']:>8}{st['max_words']:>8}"
              f"{st['chunks_over_180_words']:>8}{st['pages_covered']:>7}")

    print("\nper-query first relevant rank (- = not retrieved in the top 10):")
    header = f"{'query':<7}" + "".join(f"{n:>13}" for n in order) + "  gold page"
    print(header)
    changed = []
    for query in queries:
        qid = query["query_id"]
        ranks = {n: rank_of(results[n], qid) for n in order}
        cells = "".join(f"{(str(ranks[n]) if ranks[n] else '-'):>13}" for n in order)
        if len(set(ranks.values())) > 1:
            changed.append({"query_id": qid, "gold": query["relevant_pages"][0], **ranks})
        print(f"{qid:<7}{cells}  {query['relevant_pages'][0]}")

    summary = {
        "diagnostic": "bc-variants-v1",
        "created": "2026-12-26",
        "note": ("Diagnostic variants of condition C, not benchmark conditions. Conditions A, B "
                 "and C are unchanged and their results remain the benchmark."),
        "settings": {"bm25_k1": K1, "bm25_b": BM25_B, "k": K,
                     "bounded_words": BOUNDED_WORDS,
                     "query_set": "abc-retrieval-v1 (unchanged, 25 queries)"},
        "variants": {
            "C-noprefix": "C's block grouping; heading_path kept as metadata, excluded from "
                          "searchable text. Isolates the heading-prefix effect.",
            "C-bounded": f"C's heading prefixes; tables split into row groups of at most "
                         f"{BOUNDED_WORDS} words with the header rows repeated in each group. "
                         f"Isolates the chunk-length effect.",
        },
        "results": {n: {"label": results[n]["label"], "chunks": results[n]["chunks"],
                        **results[n]["summary"], **results[n]["stats"]} for n in order},
        "queries_with_differing_ranks": changed,
        "b_vs_c_diagnosis": diagnosis,
    }
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n",
                           encoding="utf-8")
    print(f"\nwrote diagnostic chunk sets to {DIAG_DIR.relative_to(ROOT)}")
    print(f"wrote the diagnostic summary to {REPORT_PATH.relative_to(ROOT)}")
    print("conditions A, B and C and their artefacts were not modified.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
