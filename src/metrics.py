"""Retrieval metrics: Recall@K and MRR, scored at page level.

Relevance is judged per **page**, not per chunk. A chunk is an artefact of one condition's
chunking strategy, so chunk-level judgements would not be comparable between A, B and C; the
page a passage sits on is the same fact in every condition and is also what a citation has to
name. A ranked list of chunks is therefore collapsed to a ranked list of pages, each page taking
the rank of its best-scoring chunk, before anything is measured.

These are retrieval metrics only. E0's WER and CER measure how accurately PATRAM reads a page
and are a separate evaluation; the two are never combined into one score.
"""
from __future__ import annotations

from typing import Any, Iterable, Sequence


def ranked_pages(results: Sequence[tuple[str, float]], page_of: dict[str, str]) -> list[str]:
    """Collapse a ranked chunk list to a ranked page list, keeping each page's best rank.

    `results` is (chunk_id, score) best first; `page_of` maps chunk_id to page_ref.
    """
    pages: list[str] = []
    seen: set[str] = set()
    for chunk_id, _score in results:
        page = page_of[chunk_id]
        if page not in seen:
            seen.add(page)
            pages.append(page)
    return pages


def recall_at_k(retrieved: Sequence[str], relevant: Iterable[str], k: int) -> float:
    """Proportion of the relevant pages that appear in the top k.

    With a single relevant page this is 1.0 or 0.0, i.e. hit rate. With several it is a genuine
    recall, so a query whose answer spans two pages is not counted as solved by finding one.
    """
    if k < 1:
        raise ValueError("k must be >= 1")
    relevant = set(relevant)
    if not relevant:
        raise ValueError("a query must have at least one relevant page")
    found = relevant.intersection(retrieved[:k])
    return len(found) / len(relevant)


def reciprocal_rank(retrieved: Sequence[str], relevant: Iterable[str]) -> float:
    """1 / rank of the first relevant page, or 0.0 if none was retrieved."""
    relevant = set(relevant)
    if not relevant:
        raise ValueError("a query must have at least one relevant page")
    for position, page in enumerate(retrieved, 1):
        if page in relevant:
            return 1.0 / position
    return 0.0


def evaluate(per_query: Sequence[dict[str, Any]], ks: Sequence[int] = (1, 3, 5, 10)
             ) -> dict[str, Any]:
    """Aggregate metrics over queries.

    Each entry of `per_query` needs `query_id`, `relevant_pages` and `retrieved_pages`
    (a ranked list of page_refs). Returns the mean of each metric plus the per-query values,
    so a mean can always be traced back to the queries that produced it.
    """
    if not per_query:
        raise ValueError("no queries to evaluate")
    rows = []
    for entry in per_query:
        relevant = entry["relevant_pages"]
        retrieved = entry["retrieved_pages"]
        row = {
            "query_id": entry["query_id"],
            "relevant_pages": list(relevant),
            "retrieved_pages": list(retrieved),
            "reciprocal_rank": reciprocal_rank(retrieved, relevant),
            **{f"recall@{k}": recall_at_k(retrieved, relevant, k) for k in ks},
        }
        row["first_relevant_rank"] = (
            int(round(1 / row["reciprocal_rank"])) if row["reciprocal_rank"] else None)
        rows.append(row)

    n = len(rows)
    summary = {"queries": n, "MRR": sum(r["reciprocal_rank"] for r in rows) / n}
    for k in ks:
        summary[f"Recall@{k}"] = sum(r[f"recall@{k}"] for r in rows) / n
    return {"summary": summary, "per_query": rows}
