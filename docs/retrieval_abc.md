# A/B/C retrieval and indexing

Research question: **does preserving document structure improve retrieval accuracy compared
with conventional flattened-text RAG?**

## The three conditions

| | Reader | Chunking | What it isolates |
|---|---|---|---|
| **A** | PyMuPDF text layer | flat, 120-word windows, 30-word overlap | the conventional baseline |
| **B** | PATRAM Markdown | **the same flat chunker as A** | A vs B = reader only |
| **C** | PATRAM Markdown | structure-aware | B vs C = chunking only |

A and B call the same `flat_chunks`, and B and C read the same PATRAM records, so each
comparison moves one variable. Retrieval settings are identical in all three: same queries,
same tokeniser, BM25 with k1=1.5 and b=0.75, same `k`, same page-level scoring.

## What each module does

| File | Responsibility |
|---|---|
| `src/chunks.py` | `Chunk` schema shared by A, B and C; `flat_windows`/`flat_chunks`; `structure_chunks` |
| `src/bm25.py` | tokeniser and Okapi BM25, with save/load |
| `src/readers.py` | `read_pymupdf_page` (A), `load_patram_pages` (B and C), `manifest_pages` |
| `src/metrics.py` | Recall@K and MRR, scored at page level |
| `src/parse.py` | existing Markdown to blocks parser, used by C (unchanged) |
| `scripts/build_abc.py` | builds the three chunk sets and three BM25 indexes |
| `scripts/check_queries.py` | verifies every query's gold page against the source documents |
| `scripts/run_retrieval.py` | runs the query set against all three indexes and scores it |

## Structure-aware chunking, precisely

`structure_chunks` walks a parsed page's blocks in reading order and groups them by these
rules, in priority order:

1. **A table is always its own chunk and is never split**, however long. A table longer than the
   word budget is kept whole and flagged `oversize`.
2. **A group never spans two heading paths.**
3. Otherwise blocks accumulate until the group reaches 180 words.

Every chunk's text begins with its heading path (`Chapter One > Table section`), so a figure in
a table row stays attached to the heading that gives it meaning. A heading is never indexed on
its own, and its text is **not** repeated in the body — repeating it double-counts its terms and
lets a page win on its heading alone.

## Page identity

Everything keys on `document_id` plus `pdf_page`, the 1-based position in the file, matching
`Page.page_number` and `data/manifest.json`. Each chunk also carries `printed_page`, the folio a
citation must quote, and `printed_page_offset`. The two differ in every document: offsets are
−1, −5, −51, −1 and −7, and the Economic Survey chapter volume uses roman numerals in its front
matter where the offset does not apply at all.

`page_ref` is `<document_id>:p<pdf_page>` and is the unit of relevance.

## Condition A keeps its failures

Three pages defeat conventional extraction, and `build_abc.py` reports them rather than filling
them in from PATRAM:

| Page | PyMuPDF yields |
|---|---|
| `mospi_annual_report_2025_26:p1` | nothing at all — **no chunk is produced** |
| `mospi_annual_report_2025_26:p152` | 39 characters: a running header and a folio |
| `mospi_annual_report_2025_26:p156` | 40 characters: same |

That is why A covers 24 of 25 pages while B and C cover all 25. Substituting PATRAM output on
these pages would destroy the comparison.

## Query set

`data/queries/retrieval_queries.json` holds 25 queries, one per selected page. Each carries a
`grounding` string, and `scripts/check_queries.py` verifies that it appears on the page the
query claims and **on no other selected page**, so no gold label rests on memory.

- 22 queries are grounded in the **source PDF's own text layer**, so their labels are
  independent of any reader.
- 3 are grounded in **PATRAM output only**, because those pages have no usable text layer. They
  are tagged `verified_from: "patram_output"`, and condition A is expected to fail them. That is
  the measurement, not a flaw in the query set.

## Reproducing

```
python scripts/build_abc.py          # chunks + indexes  -> data/processed/
python scripts/check_queries.py      # verify the gold labels
python scripts/run_retrieval.py      # retrieve + score   -> data/processed/, data/reports/
python -m pytest -q
```

`build_abc.py` reads `./patram_pages.zip` by default; pass `--patram <dir>` for an extracted
output directory. No new dependency was added for any of this: PyMuPDF was already pinned, and
BM25 is implemented in `src/bm25.py`.

## Separation of evaluations

Recall@K and MRR measure **retrieval**. E0's WER and CER measure **reading accuracy** and
remain a separate evaluation in `EXPERIMENT_LOG.md`. The two are never combined into one score.
Answer correctness, citation correctness and abstention belong to Stage 3 and are not measured
here.
