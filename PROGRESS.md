# Project Progress

## Current Status
Stage 2 complete: A/B/C retrieval and indexing implemented, tested and measured.
Stage 3 (answers, citations, abstention) not started.

## Completed
- [x] Created public GitHub repository.
- [x] Added PROJECT_MASTER.md.
- [x] Added CLAUDE.md.
- [x] Created project tracking files.
- [x] Verified Patram 1.5 inference feasibility.
- [x] E0: single-document OCR pilot.
- [x] E1: representation comparison (structural only).
- [x] Evaluation dataset built: 5 documents, 25 selected pages (`data/manifest.json`).
- [x] Created `03_patram_batch.ipynb` (Colab T4 batch inference over the 25 pages).
- [x] PATRAM smoke test on 3 pages, inspected by hand (2026-12-26).
- [x] **PATRAM inference on all 25 pages: 25/25 complete, 0 failures, 55.0 min** (2026-12-26).
- [x] Initial output quality verification: 5 pages inspected against their source (2026-12-26).
- [x] **Stage 2: A/B/C retrieval and indexing** — common chunk schema, BM25, 25-query
      evaluation set with verified page labels, Recall@K and MRR (2026-12-26).
- [ ] Finalized system architecture.
- [ ] Implemented baseline pipeline.
- [ ] Conducted experiments.
- [ ] Evaluated and optimized the system.
- [ ] Prepared final submission.

## Current Task
Stage 2, A/B/C retrieval and indexing — **complete**. See `docs/retrieval_abc.md`.

| Step | Status |
|---|---|
| `03_patram_batch.ipynb` created | Done (2026-12-26) |
| Notebook logic verified | Partly: every non-GPU path dry-run locally with a stubbed `infer_page` (manifest to task list, 150 dpi rendering, incremental save, resume, stale detection, failure log, approval gate, summary, `parse_page` round-trip). The model-loading and `generate` cells have **not** been executed. |
| Smoke test (3 pages) | **Done (2026-12-26)** — 3/3 pages produced output. Findings in `EXPERIMENT_LOG.md`. |
| Full run (25 pages) | **Done (2026-12-26)** — 25/25 pages, 0 failures, 0 token-limit hits, 55.0 min. Archive verified against the manifest. |

Smoke-test outcome, as inspected by the project owner against the page images:

| Page | Outcome |
|---|---|
| `pmusha_guidelines` p3 (ruled TOC table) | Read correctly; minor spacing errors only |
| `esurvey_2025_26_stat_appendix` p115 (Balance of Payments, sideways) | Text read, but **row alignment breaks in the bottom five rows and a phantom trailing row is emitted**; header reads `(USS million)` for `(US$ million)` |
| `mospi_annual_report_2025_26` p152 (vector-outline text) | Read correctly — PATRAM recovers a page conventional extraction cannot |

These are visual judgements, not computed metrics. No WER/CER was scored on these pages.
The p115 output is **retained unchanged** and recorded as a known table-structure limitation.

## Next Stage
Stage 3: answer generation, page-level citations and abstention. Before any claim is made about
structure, the retrieval evaluation needs more discriminating power — see the limitations in
`EXPERIMENT_LOG.md`.

### Stage 2 result (2026-12-26)

**Research question:** does preserving document structure improve retrieval accuracy compared
with conventional flattened-text RAG?

| Condition | Reader | Chunking | MRR | Recall@1 | Recall@5 |
|---|---|---|---|---|---|
| A | PyMuPDF | flat | 0.848 | 0.840 | 0.880 |
| B | PATRAM | flat (same chunker as A) | **0.980** | **0.960** | **1.000** |
| C | PATRAM | structure-aware | 0.910 | 0.880 | 0.960 |

**The reader matters: PATRAM beats conventional extraction.** The whole A-to-B gap is three
pages PyMuPDF cannot read (`mospi:p1` yields nothing, `p152` and `p156` yield 39 and 40
characters of running header). Condition A keeps those failures rather than borrowing PATRAM's
text, so it indexes 24 of 25 pages.

**Structure-aware chunking did not help. It scored below flat chunking on every metric**, mainly
because BM25's length normalisation penalises the whole-table chunks that are the point of C
(up to 767 words against a uniform 120 in B). On the evidence available the answer to the
research question is **no**, for lexical retrieval at these chunk sizes.

Treat this as preliminary: 20 of 25 queries are rank 1 in all three conditions, so the task is
close to saturated and the B/C gap rests on about two queries. Limitations are listed in full in
`EXPERIMENT_LOG.md`.

### B/C diagnostic (2026-12-26) — diagnostics, not benchmark conditions

Two controlled variants of C, each changing one thing, to attribute the deficit:

| | MRR | Recall@1 |
|---|---|---|
| B (benchmark) | 0.980 | 0.960 |
| C (benchmark) | 0.910 | 0.880 |
| C-noprefix *(diagnostic)* — heading path as metadata only | 0.838 | 0.800 |
| C-bounded *(diagnostic)* — tables split at 120 words, headers repeated | 0.940 | 0.920 |

- **Heading prefixes help.** Removing them makes things worse (0.910 to 0.838). The earlier
  speculation that prefixes were hurting C was wrong and has been corrected in the log.
- **Chunk length hurts and is partly recoverable.** Bounding lifts C to 0.940 and fixes two
  queries. BM25 scores a 767-word chunk down against B's uniform 120.
- **A third mechanism remains.** q05 fails in C, C-noprefix *and* C-bounded. Splitting a table
  separates query terms that a flat overlapping window keeps together, and on that query the
  distractor page's heading is nearly the query text while the gold page's only heading is a
  running header. Overlapping windows have a real lexical-retrieval advantage that structural
  boundaries give up.

C-bounded (0.940) still trails B (0.980), so the Stage 2 conclusion stands; only the explanation
changed. Concrete follow-up identified: PATRAM emits running headers and real section titles both
as `heading` blocks, and telling them apart is a testable improvement to C.

### Inference output inventory (2026-12-26)

`patram_pages.zip`, 52 files, verified complete against `data/manifest.json`:

| Document | Pages | Mean s/page | Mean new tokens |
|---|---|---|---|
| `pmusha_guidelines` | 4/4 | 81.5 | 372 |
| `mospi_annual_report_2025_26` | 6/6 | 136.0 | 674 |
| `esurvey_2025_26_chapters` | 5/5 | 128.1 | 639 |
| `esurvey_2025_26_infographics` | 5/5 | 74.1 | 336 |
| `esurvey_2025_26_stat_appendix` | 5/5 | 229.2 | 1,172 |
| **Total** | **25/25** | **132.0** | **638** |

All 25 outputs parse cleanly through `src.parse.parse_page` into validated `Page` objects
(118 paragraphs, 56 headings, 30 tables, 7 lists). Details in `EXPERIMENT_LOG.md`.

## Roadmap
Part A (research) runs in parallel with Part B (building the system from its findings).

| Experiment | What we learn | Contributes to | Status |
|---|---|---|---|
| E0 | PATRAM reading quality | Document processing | Done (pilot) |
| E1 | Best representation | Storage/indexing | Done (structural only; no format selected) |
| E2 | Best chunking strategy | Index construction | First pass done (flat vs structure-aware; flat won on BM25, evaluation not yet discriminating) |
| E3 | Retrieval performance | Retrieval engine | First pass done (BM25 A/B/C, Recall@K and MRR) |
| E4 | Tables, charts and structure | Structured retrieval | Pending |
| E5 | Reranking and answer quality | QA pipeline | Pending |
| E6 | Citations and abstention | Reliable answers | Pending |
| E7 | Benchmark and comparative evaluation | Final validation | Pending |

Part B: multi-document ingestion, PATRAM processing, structured storage and indexing, retrieval and reranking, question answering, page-level citations, abstention.

## Open Items
- Conventional text extraction baseline (planned for E1, not run).
- Downstream retrieval evaluation of representations.
- **20 of the 25 pages have not been compared against their source.** Five were inspected;
  the rest are unverified for reading accuracy.
- **The retrieval evaluation is close to saturated** and cannot yet separate chunking
  strategies: harder queries, a chunk-size sweep and dense or hybrid retrieval are all needed
  before the structure question is answered properly. The B/C diagnostic confirmed that no
  further variant building will help until the queries get harder.
- **Running headers are indexed as headings.** PATRAM emits `# Annual Report 2025-26` as a
  heading on body pages, so condition C prefixes chunks with a string shared across a whole
  document. Identified as a concrete fix to the chunker, not yet implemented.
- **Generated retrieval artefacts stay local.** `data/processed/` holds the chunk sets and
  indexes, which embed the document text, so it is gitignored for the same reason as
  `data/raw/`. Only the numbers-only `data/reports/retrieval_metrics.json` is committed.
  Everything rebuilds with `python scripts/build_abc.py && python scripts/run_retrieval.py`.
- **Undecided: whether the 25 page outputs are committed to the public repository.** They are
  close transcriptions of documents whose `redistribution_permission` is recorded as `unclear`,
  which is why `data/raw/` is gitignored. Reproducibility argues for committing them; the
  licensing position argues against. Not yet decided, so `patram_pages.zip` is untracked.
- **Known PATRAM limitations (verified by visual inspection, 2026-12-26):**
  1. *Multi-level column headers collapse* — two observations (`stat_appendix` p115/printed 108 and
     p151/printed 144). A 13-column three-level header became a 9-column single-row header.
  2. *Row alignment can fail on wide rotated tables, producing a phantom row* — one observation
     (p115/108). **Did not reproduce on p151/144**, whose 20 data rows came out correctly aligned.
  3. *Chart data is flattened* (`infographics` p30/29) into row-per-period tables with empty
     headers; series context, legends and map scales lost or partial.
  4. *Margin and continuation markers may be dropped* — `Contd....` omitted on p151/144.
  5. *Occasional character-level slips in unit headers* — `(US$ million)` read as `(USS million)`
     on p115/108.
- **Successful inference is not accurate interpretation.** 25/25 completion with zero failures
  describes the pipeline, not reading quality. Of five pages inspected: two good, two partial, one
  structurally poor. The two figures must never be reported as if one implied the other.
- **Parser warnings are a screening signal, not a verdict.** `table rows have different numbers of
  cells` fired on p115, p151 and p30; on two of the three the data rows were actually fine.
- `pmusha.education.gov.in` serves a chain terminating at ISRG Root YR, which Colab's CA bundle
  does not carry, so `fetch_dataset.py` cannot download that PDF in Colab
  (`CERTIFICATE_VERIFY_FAILED`). Worked around by uploading the hash-verified local copy through
  the notebook's `# 5b` fallback. Certificate verification was not disabled.

## Implementation decisions (03_patram_batch.ipynb)
- Reuses E0's load configuration unchanged: 8-bit bitsandbytes with
  `llm_int8_skip_modules=["vision_tower", "lm_head"]`, `device_map="auto"`, greedy decoding,
  and the prompt `"Parse this document to Markdown."`.
- `MAX_NEW_TOKENS` raised from E0's 1536 to 4096: this dataset's pages are dense statistical
  tables, not a 134-word poem. `hit_token_limit` is recorded per page so truncation is visible.
- Pages are rendered with PyMuPDF at 150 dpi (A4 to about 1240x1754 px). DPI is a run
  variable, recorded per page, and a candidate for its own experiment.
- **No de-skewing or rotation.** The two Statistical Appendix pages with 99.7% sideways text
  are handed to the model as a reader sees them; how PATRAM copes is a measurement, not a bug
  to correct upstream.
- PATRAM's output is saved verbatim. No OCR or formatting corrections.
- One `.md` plus one `.json` per page under `pages/<document_id>/p<NNNN>.*`, written
  immediately after each page. The `.json` is authoritative and carries `document_id`,
  `pdf_page`, `printed_page`, `printed_page_offset`, the manifest's selection reason and
  measurements, model revision, timings and hashes, so a record feeds `src.parse.parse_page`
  directly for the A/B/C retrieval comparison and page-level citations.
- Resume is by on-disk state: a page is complete only if its `.json` says `status: "ok"` with
  non-empty output. Failures append to `failures.jsonl` and write nothing under `pages/`, so a
  failed page is never mistaken for a completed one and is retried on the next run.
- The 25-page run is gated behind `APPROVE_FULL_RUN`, which asserts false by default.

## Known limitations (03_patram_batch.ipynb)
- Colab-only. The notebook asserts it is running in Colab with CUDA; the 8-bit configuration
  was only verified on a T4.
- Outputs live in `/content` and are lost when the session ends unless `USE_DRIVE = True`.
- A Colab disconnect loses the page in flight; completed pages survive and are skipped.
- If a publisher answers Colab's IP with a bot challenge, that document's PDF cannot be
  fetched and its pages are dropped from the run with a printed warning. The fallback is a
  manual upload, not a workaround.
- Runtime estimate (roughly 2-5 minutes per page, extrapolated from E0's 0.14 s/token) is an
  estimate, not a measurement.

## Blockers
None identified yet.

## Last Updated
December 26, 2026
