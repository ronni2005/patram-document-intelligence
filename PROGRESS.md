# Project Progress

## Current Status
Dataset built. PATRAM batch inference notebook created; not yet run.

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
- [ ] Finalized system architecture.
- [ ] Implemented baseline pipeline.
- [ ] Conducted experiments.
- [ ] Evaluated and optimized the system.
- [ ] Prepared final submission.

## Current Task
PATRAM batch inference over the 25 selected pages.

| Step | Status |
|---|---|
| `03_patram_batch.ipynb` created | Done (2026-12-26) |
| Notebook logic verified | Partly: every non-GPU path dry-run locally with a stubbed `infer_page` (manifest to task list, 150 dpi rendering, incremental save, resume, stale detection, failure log, approval gate, summary, `parse_page` round-trip). The model-loading and `generate` cells have **not** been executed. |
| Smoke test (3 pages) | **Pending** — not run |
| Full run (25 pages) | **Not started** |

## Next Stage
Run the smoke test in Colab, inspect the three outputs by hand, then the remaining pages.
E2 (chunking strategy comparison) follows once page outputs exist.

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
- `data/`, `src/` and `scripts/` are untracked. `03_patram_batch.ipynb` clones the repository
  in Colab to get `data/manifest.json` and `scripts/fetch_dataset.py`, so they must be pushed
  before the notebook can run. Cell 5 asserts this and stops with a message.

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
