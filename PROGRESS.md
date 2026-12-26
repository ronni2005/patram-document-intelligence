# Project Progress

## Current Status
PATRAM inference milestone closed: dataset, batch inference and initial output quality
verification complete. Retrieval experiments not started.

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
- [ ] Finalized system architecture.
- [ ] Implemented baseline pipeline.
- [ ] Conducted experiments.
- [ ] Evaluated and optimized the system.
- [ ] Prepared final submission.

## Current Task
PATRAM batch inference over the 25 selected pages — **complete**.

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
Retrieval experiments comparing structured and flattened document representations, over the 25
page outputs. E2 (chunking strategy comparison) follows.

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
| E2 | Best chunking strategy | Index construction | Next |
| E3 | Retrieval performance | Retrieval engine | Pending |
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
