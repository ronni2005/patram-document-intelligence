# Experiment Log

This file records all experiments and their measured outcomes.

## Experiment Template

### Experiment ID:
### Date:
### Objective:
### Hypothesis:
### Dataset:
### Method:
### Configuration:
### Variables Changed:
### Evaluation Metrics:
### Results:
### Observations:
### Conclusion:
### Next Experiment:

---

## Initial Experiments

## E0: Single-document OCR pilot

**Status:** Completed
**Logged:** 2026-12-24
**Document:** Historical poem, "BEGONE DULL CARE!"
**Model:** `bharatgenai/Patram1.5-7B`
**Setup:** Tesla T4; 8-bit quantization with `vision_tower` and `lm_head` excluded
**Metrics library:** `jiwer==4.0.0`
**Inference time:** 29.53 seconds (initial successful inference)

### Method

PATRAM's Markdown output was compared with a manually prepared ground truth.

- Markdown syntax, including the heading marker and code fences, was removed from the prediction before scoring.
- Both texts were normalized with Unicode NFC and whitespace normalization.
- Meaningful punctuation was preserved.
- Case-insensitive scores additionally lowercase both texts.
- No recognition errors were manually corrected.

### Results

| Metric | Case-insensitive | Case-sensitive |
|---|---|---|
| WER | 0.0149 (1.49%) | 0.0224 (2.24%) |
| CER | 0.0029 (0.29%) | 0.0101 (1.01%) |
| Word S/D/I | 1/0/1 | 2/0/1 |
| Character S/D/I | 2/0/0 | 7/0/0 |

| Normalized length | Reference | Prediction |
|---|---|---|
| Words | 134 | 135 |
| Characters | 693 | 693 |

### Observations

- **Recognition discrepancy:** ground truth `i'faith`, PATRAM prediction `if aith`.
- **Capitalization:** differs in some text, e.g. `Begone` vs `BEGONE`.
- Decorative horizontal ornaments visible in the source image were not represented in the generated Markdown. This was not included in WER/CER scoring.

### Integrity and artifacts

- SHA-256 hashes of the original output and ground truth remained unchanged.
- Results were saved to `e0_results.json`.

### Limitations

This is a pilot on a single document. It does not establish PATRAM's general OCR accuracy, and these text metrics do not evaluate layout fidelity or retrieval quality.

---

## Reconciliation Notes (2026-12-25)

Added after a repository audit. The historical E0/E1 entries, notebooks and result files are unchanged.

### E0: inference time

- The E0 entry above reports 29.53 seconds ("initial successful inference").
- The saved output in `patram15_t4).ipynb` shows **29.60 seconds** for 209 new tokens.
- No committed artifact contains 29.53. It may come from an earlier run, but this cannot be confirmed.
- Use 29.60 seconds when citing a figure that can be traced to an artifact. Both are single, unrepeated timings.

### E1: representation comparison

E1 had no entry in this log. Its record is `02_e1_representation_comparison .ipynb` and `e1_results.json`.

- **Deterministic conversion:** Markdown, HTML and JSON were all generated from one parse of the saved E0 Markdown. Equal scores were therefore expected by construction and do not show that any format is better. PATRAM's native HTML and JSON output modes were not tested.
- **Missing annotation:** `structure_ground_truth.json` is not committed (recorded SHA-256 `cdecc53377584aaa99e97d615131debfc592d25d86b35cd3e89990436a19547e`). The structural scores cannot be independently recomputed without it.
- **No saved outputs:** the committed notebook has no execution counts or cell outputs.
- **Verified in the audit:** regenerating the three files in memory from the E0 output reproduced all three SHA-256 hashes in `e1_results.json`. The E0 WER and CER values were also recomputed and match.

### Supporting artifacts not committed

| Artifact | Effect |
|---|---|
| E0 source image (`gettyimages-2249915984-612x612.jpg`) | OCR and annotation cannot be checked against the page. Check its licence before publishing it. |
| `structure_ground_truth.json` | E1 structural scores cannot be recomputed. |
| `ground_truth.txt` | None: its text is stored in `e0_results.json`. |
| `e1_html.html`, `e1_json.json` | Low: both can be regenerated and checked against the recorded hashes. |
| `patram_report.json` | Its save cell shows no execution. Model revision, versions and memory use are visible only in the E0 notebook outputs. |

### File hashes on Windows

Recorded hashes refer to files with LF line endings. Windows checkouts made before `.gitattributes` was added may contain CRLF and hash differently. The committed content is unaffected.

---

## PATRAM batch inference over the evaluation dataset — smoke test

**Status:** Complete. 25 of 25 pages processed.
**Logged:** 2026-12-26
**Notebook:** `03_patram_batch.ipynb`
**Dataset:** `data/manifest.json` — 5 documents, 25 selected pages
**Model:** `bharatgenai/Patram1.5-7B`
**Setup:** Colab Tesla T4; 8-bit quantization with `llm_int8_skip_modules=["vision_tower", "lm_head"]`,
`device_map="auto"` — the E0 configuration, unchanged
**Prompt:** `"Parse this document to Markdown."` (E0 prompt; first Markdown template in the model
repository's `examples/hf_examples.py`)
**Decoding:** greedy (`do_sample=False`), `max_new_tokens=4096`
**Page rendering:** PyMuPDF 2.3 at 150 dpi, no rotation or de-skew applied

### Objective

Confirm, before committing GPU time to all 25 pages, that PATRAM reads this collection's pages
at all, and see how it behaves on three deliberately different layout problems.

This is a qualitative check, not a scored experiment. No hypothesis was tested and no metric
was computed.

### Pages and why they were chosen

| Page | Layout problem |
|---|---|
| `pmusha_guidelines` p3 (printed 2) | Plain 3-column ruled table of contents, searchable text. Easy baseline. |
| `esurvey_2025_26_stat_appendix` p115 (printed 108) | Balance of Payments table; `page.rotation == 0` but 99.7% of text lines drawn at 90°, ~25 numeric columns, `Contd....` continuation marker. Hardest layout in the collection. |
| `mospi_annual_report_2025_26` p152 (printed 147) | Table drawn as vector outlines: PyMuPDF extracts 37 characters from 515 drawing operations. Conventional extraction cannot read it. |

### Results

All three pages produced non-empty output. No inference failures.

| Page | Finding |
|---|---|
| `pmusha_guidelines` p3 | Read correctly. Minor spacing errors only. |
| `esurvey_2025_26_stat_appendix` p115 | Text read, but **row alignment breaks across the bottom five rows and a phantom trailing row is emitted** that has no counterpart on the page. The header reads `(USS million)` where the page prints `(US$ million)`. |
| `mospi_annual_report_2025_26` p152 | Read correctly, verified against the page image. PATRAM recovers a page that has no usable text layer. |

### Provenance of these findings

The accuracy judgements above are **visual inspections made by the project owner against the
rendered page images**. They are not computed scores. No ground truth was annotated for these
three pages and no WER, CER or table-structure metric was calculated. The "approximately 99%"
figure noted for `pmusha_guidelines` p3 is an eyeball estimate and should not be cited as a
measurement.

Per-page inference time, token counts and output lengths were recorded by the notebook in
`pages/<document_id>/p<NNNN>.json` and `results.jsonl`. They have not yet been transcribed into
this log.

### Observations

- The two cases that motivated this collection behaved in opposite directions. The vector-outline
  page (MoSPI p152), which conventional extraction cannot read at all, came back accurate. The
  sideways wide table (Statistical Appendix p115), which conventional extraction also mishandles,
  came back readable but **structurally wrong at the foot of the table**.
- A phantom trailing row is worse than a missing row for this project's purposes: it is content
  that exists in the index but not in the document, so it can be retrieved and cited.
- `(US$ million)` → `(USS million)` is a single-character recognition slip in a unit header. Units
  in headers govern the interpretation of every figure beneath them.

### Integrity

PATRAM's outputs are stored verbatim. No OCR or formatting correction was applied to any page,
including p115. The p115 output was not retried, regenerated or discarded.

### Known limitation recorded

**Table-structure limitation on wide rotated tables.** Observed once, on one page. A single
observation does not establish how general the failure is; the Statistical Appendix contains a
second sideways table (p151, printed 144) selected precisely so the effect can be checked for
reproducibility. That page is part of the full run and has not yet been processed.

**Resolved by the full run (see the next entry):** p151 was processed and inspected. Its data rows
came out **correctly aligned with no phantom row**, so the p115 row-alignment failure did not
reproduce. What both pages share is a collapsed multi-level column header. This paragraph is left
as written to preserve the record of what was known at the time.

### Next step

Run the remaining 22 pages with this configuration unchanged, retaining all outputs and recording
failures separately. Then E2 (chunking strategy comparison).

---

## PATRAM batch inference over the evaluation dataset — full run

**Status:** Complete
**Logged:** 2026-12-26
**Notebook:** `03_patram_batch.ipynb`
**Run started:** 2026-12-26T05:00:02Z (`run_manifest.json`)
**Model:** `bharatgenai/Patram1.5-7B`, revision `02bef1fe7f87ee19288aacca852a7314567e3d96`
**Hardware:** Colab Tesla T4
**Configuration:** identical to the smoke test and to E0's load configuration — 8-bit
bitsandbytes with `llm_int8_skip_modules=["vision_tower", "lm_head"]`, `device_map="auto"`,
greedy decoding, `max_new_tokens=4096`, prompt `"Parse this document to Markdown."`,
PyMuPDF 2.3 page rendering at 150 dpi with no rotation or de-skew.

Configuration uniformity was checked across all 25 saved records: prompt, `max_new_tokens`,
`do_sample`, `model_id`, `model_revision`, `render_dpi`, `reader`, quantization string and GPU
each hold exactly one value. The 25 pages are directly comparable.

### Results

| Metric | Value |
|---|---|
| Pages completed | 25 / 25 |
| Pages incomplete | 0 |
| Inference failures | 0 (`failures.jsonl` was never created) |
| Empty outputs | 0 |
| Token-limit hits (4096) | 0 |
| Total inference time | 3,298.9 s = 55.0 min |
| Mean per page | 132.0 s |
| Fastest / slowest page | 27.1 s / 300.5 s |

### By document

| Document | Pages | Total s | Mean s | Mean new tokens | Total output chars |
|---|---|---|---|---|---|
| `pmusha_guidelines` | 4 | 326.0 | 81.5 | 372 | 5,803 |
| `mospi_annual_report_2025_26` | 6 | 815.7 | 136.0 | 674 | 11,784 |
| `esurvey_2025_26_chapters` | 5 | 640.6 | 128.1 | 639 | 11,617 |
| `esurvey_2025_26_infographics` | 5 | 370.7 | 74.1 | 336 | 5,732 |
| `esurvey_2025_26_stat_appendix` | 5 | 1,145.8 | 229.2 | 1,172 | 12,092 |

The Statistical Appendix is the most expensive document per page (229 s mean against 74 s for
the infographics), consistent with it holding the widest and densest tables.

### Output extremes

| Shortest | Chars | Tokens | | Longest | Chars | Tokens |
|---|---|---|---|---|---|---|
| `mospi_annual_report_2025_26:p1` | 239 | 69 | | `esurvey_2025_26_stat_appendix:p115` | 3,470 | 1,535 |
| `esurvey_2025_26_infographics:p1` | 256 | 107 | | `mospi_annual_report_2025_26:p19` | 3,189 | 1,357 |
| `pmusha_guidelines:p3` | 818 | 269 | | `esurvey_2025_26_stat_appendix:p151` | 2,767 | 1,483 |

The two shortest are both front covers, which carry little text. Short output on these pages is
expected and is not evidence of truncation: no page hit the token limit and no output was empty.

### Archive verification

The downloaded `patram_pages.zip` (89,004 bytes, 52 files) was checked against
`data/manifest.json`:

- All 25 expected `(document_id, pdf_page)` pairs present as both `.md` and `.json`. No missing files.
- Every record has `status: "ok"` and non-empty output.
- Every `.md` is byte-identical to its record's `output_markdown`.
- Every recorded `output_sha256` recomputes correctly — no output was altered after writing.
- Every `printed_page` and `pdf_page` matches the manifest.
- `results.jsonl` holds 25 lines covering 25 unique pages.
- `failures.jsonl` is absent, which is the expected representation of zero failures: the notebook
  creates it only on first failure.

### Schema round-trip

All 25 outputs were parsed with `src.parse.parse_page` and validated against `src.schema.Page`:
25 validated, 0 failures. Blocks recovered across the collection: 118 paragraphs, 56 headings,
30 tables, 7 lists.

### Observation: Devanagari in a legacy non-Unicode font

`esurvey_2025_26_infographics` p1 was selected because its Hindi text is set in a legacy
non-Unicode Devanagari font. Measured on the source PDF:

| Reader | Output for the Department of Economic Affairs line |
|---|---|
| PyMuPDF `get_text()` | `vkfFkZd dk;Z foHkkx` (mojibake) |
| PATRAM 1.5 | `आर्थिक कार्य विभाग` (correct Unicode) |

Verified by extracting the page with PyMuPDF and searching both strings in each output. This is a
case where reading rendered pixels recovers text that byte-level extraction cannot, and it bears
on research question 5 (Indian-language questions over these documents).

### Page-level quality inspection (all pages inspected by the project owner)

Every finding below is a **visual comparison of PATRAM's output against the rendered page**, made
by the project owner. None is a computed metric: no ground truth was annotated for these pages and
no WER, CER or table-structure score was calculated. Percentages quoted are eyeball estimates.

PDF page and printed folio are both given, because the two differ in every document and the
findings were reported by printed folio.

| Page (PDF / printed) | Verdict | Finding |
|---|---|---|
| `pmusha_guidelines` p3 / 2 | Good | Ruled table of contents read correctly; approximately 99% accurate, minor spacing issues only. |
| `mospi_annual_report_2025_26` p152 / 147 | Good | Abbreviation table read accurately. A page with no usable text layer (37 extractable characters from 515 drawing operations). |
| `esurvey_2025_26_stat_appendix` p115 / 108 | **Poor (structural)** | Significant bottom-row displacement and a **phantom trailing row** with no counterpart on the page. Header reads `(USS million)` for `(US$ million)`. |
| `esurvey_2025_26_stat_appendix` p151 / 144 | **Partial** | **All 20 data rows correctly aligned**, including `3.2 Latin America` and `17) Cayman Is.`; spot-checked numeric values match the source; no bottom-row shift and no phantom rows. The multi-level **13-column header collapsed into a 9-column Markdown table**. The `Contd....` margin text was omitted. |
| `esurvey_2025_26_infographics` p30 / 29 | **Partial** | Headings, labels, sources, notes and chart callouts accurately recovered; numeric values match the source. Chart data was **flattened into row-per-period tables with empty headers**, losing series context. Jal Jeevan Mission map callouts (3.33 Crore to 15.76 Crore) and legend/scale details are **not fully preserved**. |

### The p115 failure is not reproducible on p151

p151 was selected specifically as the reproducibility check for p115: both are sideways-typeset
tables (`page.rotation == 0`, 99.7% of text lines drawn at 90°) in the same document.

p151's **data rows came out correctly aligned, with no phantom row**. The row-alignment failure and
phantom row seen on p115 therefore do **not** generalise to sideways tables as a class. On the
evidence available, p115 remains a single observation on a single page.

What p151 does share with p115 is damage to the **multi-level column header**, collapsed from 13
columns to 9. That is the failure mode supported by two observations, not row misalignment.

### Parser warnings are not the same as verified errors

`parse_markdown` raised `table rows have different numbers of cells` on exactly three pages. Set
against the visual inspections:

| Page (PDF / printed) | Parser warning | Visual verdict |
|---|---|---|
| `esurvey_2025_26_stat_appendix` p115 / 108 | yes | Rows genuinely misaligned, phantom row |
| `esurvey_2025_26_stat_appendix` p151 / 144 | yes | **Rows correct**; the ragged cell counts come from the collapsed header, not misaligned data |
| `esurvey_2025_26_infographics` p30 / 29 | yes | Rows accurate; raggedness comes from flattened chart tables with empty headers |

The warning reliably locates pages whose table structure is damaged, but it does not say how, and
on two of three pages the data rows were fine. Treat it as a screening signal for inspection, never
as a quality verdict.

### Successful inference is not accurate document interpretation

This run produced output for 25 of 25 pages with zero failures, zero empty outputs and zero
truncations. That is a statement about the **inference pipeline**, not about reading quality.

Of the five pages inspected against their source: two good, two partial, one structurally poor. The
run's 100% completion rate and its reading accuracy are separate measurements, and the first must
never be reported as if it implied the second. Twenty of the twenty-five pages have not been
compared with their source at all.

### Known PATRAM limitations recorded

1. **Multi-level column headers collapse.** Two observations (p115/108 and p151/144). A 13-column
   three-level header became a 9-column single-row header. Bears directly on attributing a figure
   to the right column.
2. **Row alignment can fail on wide rotated tables, producing phantom rows.** One observation
   (p115/108), not reproduced on p151/144. A phantom row is worse than a missing one here: it is
   content that exists in the index but not in the document, so it can be retrieved and cited.
3. **Chart data is flattened.** (p30/29.) Charts become row-per-period tables with empty headers;
   series context, legends and map scales are lost or partial. Relevant to research questions 3
   and 4 (tables, charts and structured content).
4. **Margin and continuation markers may be dropped.** `Contd....` omitted on p151/144, which
   matters for tables that span pages.
5. **Occasional character-level slips in unit headers.** `(US$ million)` read as `(USS million)` on
   p115/108. Units in headers govern every figure beneath them.

### Integrity

All 25 outputs are stored exactly as PATRAM produced them. Nothing was corrected, regenerated,
retried or discarded, including `esurvey_2025_26_stat_appendix:p115`. Output hashes were verified
after the fact rather than recomputed from edited text.

### Milestone status

Dataset acquisition, batch inference and initial output quality verification are **complete**.
Five of twenty-five pages have been compared against their source; the remaining twenty have not.

### Next step

Retrieval experiments comparing structured and flattened document representations, over these 25
page outputs. The collapsed-header and flattened-chart limitations above are the ones most likely
to shape that comparison.

---

## E2/E3: A/B/C retrieval and indexing

**Status:** Pipeline complete, first measurement taken. Result is preliminary; see limitations.
**Logged:** 2026-12-26
**Implementation:** `docs/retrieval_abc.md`
**Corpus:** the 25 PATRAM page outputs and the 5 source PDFs of `data/manifest.json`

### Research question

Does preserving document structure improve retrieval accuracy compared with conventional
flattened-text RAG?

### Hypothesis

C (structure-aware chunking over PATRAM output) retrieves the correct page more often than B
(flat chunking over the same output), and both beat A (flat chunking over PyMuPDF extraction).

### Design

| | Reader | Chunking | Isolates |
|---|---|---|---|
| A | PyMuPDF text layer | flat, 120 words, 30 overlap | conventional baseline |
| B | PATRAM Markdown | the same flat chunker as A | A vs B = reader only |
| C | PATRAM Markdown | structure-aware, 180-word budget, tables never split | B vs C = chunking only |

**Controlled:** query set, tokeniser, BM25 (Okapi, k1=1.5, b=0.75), k=10, page-level relevance,
and the PATRAM outputs themselves, which are byte-identical in B and C.
**Changed:** the reader (A vs B) and the chunking strategy (B vs C), one at a time.

### Dataset and relevance judgements

25 queries, one per selected page, in `data/queries/retrieval_queries.json`. Each carries a
grounding string that `scripts/check_queries.py` verifies is present on the page the query names
and absent from all 24 others. 22 are grounded in the source PDF's own text layer, so their
labels depend on no reader; 3 are grounded in PATRAM output only, because those pages have no
usable text layer.

Relevance is judged per **page**, never per chunk: a chunk is an artefact of one condition's
chunking, so chunk-level judgements would not be comparable across conditions, while the page is
the same fact everywhere and is what a citation must name.

### Index statistics

| Condition | Chunks | Pages covered | Mean words/chunk | Longest chunk | Oversize | Vocabulary |
|---|---|---|---|---|---|---|
| A | 69 | 24 / 25 | 103.0 | 120 | 0 | 2,461 |
| B | 101 | 25 / 25 | 107.8 | 120 | 0 | 2,585 |
| C | 99 | 25 / 25 | 90.7 | **767** | 10 | 2,584 |

(Corrected 2026-12-26: this table first recorded C's mean as 93.1 words and the vocabularies as
2,591 and 2,590. Those were measured before the heading-duplication and Devanagari tokeniser
fixes and were stale. The figures above come from the current `data/processed/build_report.json`.
The retrieval metrics below were always measured after both fixes and are unaffected.)

### Results

| Condition | MRR | Recall@1 | Recall@3 | Recall@5 | Recall@10 |
|---|---|---|---|---|---|
| A  PyMuPDF + flat | 0.848 | 0.840 | 0.840 | 0.880 | 0.880 |
| B  PATRAM + flat | **0.980** | **0.960** | **1.000** | **1.000** | **1.000** |
| C  PATRAM + structure | 0.910 | 0.880 | 0.920 | 0.960 | 0.960 |

Per-query first relevant rank, for the five queries where the conditions disagree (all twenty
others are rank 1 in all three):

| Query | Page | A | B | C |
|---|---|---|---|---|
| q05 | `mospi:p19` GVA table | 5 | 2 | **not retrieved** |
| q08 | `mospi:p152` abbreviations | **not retrieved** | 1 | 4 |
| q09 | `mospi:p156` NE budget table | **not retrieved** | 1 | 1 |
| q10 | `chapters:p45` list of charts | 1 | 1 | 2 |
| q25 | `mospi:p1` cover | **not retrieved** | 1 | 1 |

### Conclusion

**On this evidence the hypothesis is half right and half wrong.**

1. **The reader matters, and PATRAM wins decisively.** B beats A on every metric (MRR 0.980 vs
   0.848). The entire gap is the three pages conventional extraction cannot read: `mospi:p1`
   yields no text at all, `p152` and `p156` yield 39 and 40 characters of running header. A
   cannot retrieve what it never indexed. This is the clearest result of the stage and it is a
   property of the documents, not of the retriever.
2. **Structure-aware chunking did not improve retrieval. It made it worse.** C scores below B on
   every metric. The research question's answer, for this configuration, is **no**.

### Why C underperforms

Two mechanisms, both visible in the artefacts:

1. **BM25 length normalisation penalises whole tables.** Keeping a table intact is the point of
   C, but it produces chunks up to 767 words against a uniform 120 in B, and with b=0.75 a long
   chunk is scored down. On q05 the gold page's two GVA tables became 248-word chunks in C and
   were beaten by shorter chunks elsewhere; in B the same content sat in 120-word windows and
   ranked 2nd. The page was not retrieved at all in C.
2. **Heading paths add matchable terms to competing pages.** Prefixing every chunk with its
   heading path helps when the heading is the query's subject and hurts when another page's
   heading happens to match the query wording better than the target page's body.

A defect found and fixed during the run is worth recording: the first implementation emitted
each heading's text **twice**, once as the path prefix and once as its own block, doubling its
term frequency. Fixed in `src/chunks.py`, with a regression test. Before the fix C scored MRR
0.940; after it, 0.910. The pre-fix number was inflated by an artefact and should not be cited.

### Limitations

These numbers are weak evidence and should not be reported as settled.

1. **The task is close to saturated.** 20 of 25 queries are answered at rank 1 by all three
   conditions. With a 25-page corpus and keyword-bearing queries, BM25 has little room to
   discriminate, so the metrics measure the three unreadable pages more than they measure
   chunking.
2. **One query per page, 25 queries total.** A single query changing rank moves MRR by about
   0.04, so the B/C gap of 0.07 rests on roughly two queries.
3. **BM25 only.** No dense or hybrid retrieval was tried. Structure-aware chunking may well
   behave differently under an embedding model, where chunk length is not penalised the same way.
   The conclusion above is specific to lexical retrieval.
4. **Chunk sizes were not tuned.** 120/30 and 180 words were chosen once and never varied. C's
   disadvantage is partly a length-normalisation effect, which a size sweep or a per-condition
   budget could change.
5. **Queries were written by the project with knowledge of the corpus**, so they are not a
   neutral sample of what a user would ask.
6. **No answer quality is measured here.** Retrieving the right page says nothing about whether
   the text on it is read correctly; the collapsed headers and phantom row recorded in the
   previous entry are untouched by these metrics.

### Separation from E0

Recall@K and MRR measure retrieval. E0's WER 0.0149 and CER 0.0029 measure reading accuracy on
one page, and remain a separate evaluation. The two are not combined into any single score.

### Next experiment

Before concluding anything about structure, the discriminating power of the evaluation has to
rise. In order: harder queries that do not share surface vocabulary with their page; a chunk
size sweep so C is not judged at one arbitrary budget; and dense or hybrid retrieval, where the
length penalty that dominates C's result does not apply. Stage 3 (answers, citations,
abstention) is separate from all of these.

---

## B/C diagnostic: why did structure-aware chunking score below flat chunking?

**Status:** Complete. **These are diagnostics, not benchmark conditions.** A, B and C remain the
benchmark; the variants below exist only to attribute C's deficit and must not be quoted as
independent results.
**Logged:** 2026-12-26
**Script:** `scripts/diagnose_bc.py` | **Variants:** `src/chunk_variants.py`
**Summary artefact:** `data/reports/bc_diagnostic.json`

### Question

Condition C differs from condition B in two ways at once: its chunks carry a heading-path prefix,
and its chunks are far longer because a table is never split. Which of the two causes the deficit?

### Method

Two variants, each holding one difference at C's value and changing the other. Both reuse C's
block grouping (`_grouped_blocks`) so the grouping is identical by construction.

| | Heading prefix | Tables kept whole |
|---|---|---|
| C (benchmark) | yes | yes |
| C-noprefix | **no** (kept as metadata) | yes |
| C-bounded | yes | **no**, split into row groups of at most 120 words with the header rows repeated |

**Controls.** The 25-query benchmark is unchanged. BM25 (k1=1.5, b=0.75), k=10, the tokeniser,
page-level relevance and the PATRAM outputs are identical across all four. C-bounded's budget was
set once to 120 words, matching condition B's flat window so the two are comparable on length; it
was not tuned against the scores. The script asserts that re-scoring the saved B and C chunk sets
reproduces their committed MRR before it does anything else, and writes only to
`data/processed/diagnostics/`. No original artefact is overwritten.

### Results

| | MRR | Recall@1 | Recall@3 | Recall@5 | Recall@10 |
|---|---|---|---|---|---|
| B  PATRAM + flat | **0.980** | **0.960** | **1.000** | **1.000** | **1.000** |
| C  PATRAM + structure | 0.910 | 0.880 | 0.920 | 0.960 | 0.960 |
| C-noprefix *(diagnostic)* | 0.838 | 0.800 | 0.840 | 0.920 | 0.920 |
| C-bounded *(diagnostic)* | 0.940 | 0.920 | 0.960 | 0.960 | 0.960 |

| | Chunks | Mean words | Median | Max | Over 180 words | Pages |
|---|---|---|---|---|---|---|
| B | 101 | 107.8 | 120 | 120 | 0 | 25 |
| C | 99 | 90.7 | 38 | 767 | 13 | 25 |
| C-noprefix | 99 | 82.9 | 31 | 767 | 13 | 25 |
| C-bounded | 157 | 72.4 | 84 | 210 | 2 | 25 |

Per-query first relevant rank, for the five queries where any condition differs. The other twenty
are rank 1 everywhere.

| Query | Gold page | B | C | C-noprefix | C-bounded |
|---|---|---|---|---|---|
| q05 | `mospi:p19` GVA table | 2 | – | – | – |
| q08 | `mospi:p152` abbreviations | 1 | 4 | – | 2 |
| q10 | `chapters:p45` list of charts | 1 | 2 | 2 | 1 |
| q24 | `stat_appendix:p205` mortality | 1 | 1 | 5 | 1 |
| q25 | `mospi:p1` cover | 1 | 1 | 4 | 1 |

### Finding 1: heading prefixes help. The earlier speculation was wrong.

Removing the prefix makes retrieval **worse**, not better: MRR 0.910 to 0.838, and q08, q24 and
q25 all degrade. The previous entry suggested prefixes might be hurting C by adding matchable
terms to competing pages. **That was speculation and the diagnostic contradicts it.** Heading
context is a net benefit; it should be kept.

### Finding 2: chunk length is the main cause, and it is partly recoverable

Bounding chunk length lifts C from 0.910 to 0.940 and recovers q08 (rank 4 to 2) and q10 (2 to 1).
BM25's length normalisation with b=0.75 scores a long chunk down, and C's whole-table chunks run
to 767 words against a uniform 120 in B.

The mechanism is visible per query. On q08 the gold page's content sits in a single 239-word chunk
in C but in three 120-word windows in B, and C's best gold chunk scores 9.97 against B's 14.74. On
q10 the gold page is one 509-word chunk in C against six 120-word windows in B.

Repeating table header rows in every row group means a split table stays interpretable: the column
meanings travel with the numbers.

### Finding 3: bounding does not fix q05, and the reason is a third mechanism

q05 is not retrieved by C, C-noprefix **or** C-bounded, while B ranks it 2nd. Best-scoring chunk
for the gold page against the winning distractor:

| | Distractor `infographics:p5` | Gold `mospi:p19` |
|---|---|---|
| B | 13.89 (120 w) | 12.22 (120 w) |
| C | **16.10** (63 w) | 7.16 (248 w) |
| C-noprefix | 3.98 (5 w) | 7.40 (245 w) |
| C-bounded | — | 8.33 (122 w) |

Two things are happening, and they compound:

1. **The distractor's heading is almost the query.** `infographics:p5` carries the heading
   "Broad-Based Growth in Real Gross Value Added (%)". The prefix lifts its chunk from 3.98 to
   16.10. The gold page's only heading is the running header "Annual Report 2025-26", which is
   shared with every other page of that document and matches nothing. The prefix mechanism that
   helps on average hurts here, because heading quality is uneven: PATRAM emitted a running header
   as a heading on the gold page and a real section title on the distractor.
2. **Splitting a table separates co-occurring query terms.** In B one 120-word window happens to
   contain the table title, the primary-sector rows and the unit together, so several query terms
   co-occur in one chunk and BM25 rewards that. In C-bounded the title sits in a 23-word group and
   the numbers in later row groups, so no single chunk holds them all; the best gold chunk reaches
   only 8.33. Bounding cures the length penalty and introduces a dispersion penalty in its place.

This is the most informative result of the diagnostic: **flat overlapping windows have a real
advantage for lexical retrieval that structure-aware chunking gives up**, independent of chunk
length. Overlapping windows maximise the chance that query terms land in one chunk; structural
boundaries deliberately do the opposite.

### Interpretation

C's deficit is not one effect but two, pulling in opposite directions from the prefix:

- heading prefixes: **helping** (+0.072 MRR, from the C vs C-noprefix contrast)
- oversized chunks: **hurting** (+0.030 MRR recovered by bounding)
- term dispersion across structural boundaries: **hurting**, not fixed by bounding, and the sole
  remaining cause of the q05 failure

Even the best diagnostic variant (C-bounded, 0.940) stays below B (0.980). On this benchmark,
**structure-aware chunking still does not beat flat chunking for BM25 retrieval**, and the Stage 2
conclusion stands. What changed is the explanation: it is chunk length plus term dispersion, not
heading prefixes.

### Limitations

1. **The benchmark is still near-saturated.** 20 of 25 queries are rank 1 in every condition. All
   four systems are separated by about two queries, and a 0.04 MRR step is one query changing rank.
   No difference reported here is statistically meaningful on 25 queries; these are diagnostic
   attributions, not measurements of general performance.
2. **q05 alone accounts for most of the residual B/C gap.** With one query driving a conclusion,
   the mechanism in Finding 3 should be regarded as a hypothesis supported by one worked example,
   not an established property.
3. **Two parameter values were chosen, not swept.** C-bounded uses 120 words because B does. No
   sweep over chunk sizes or over BM25's `b` was run, and the length effect is precisely the kind
   that a `b` sweep would change.
4. **Lexical retrieval only.** The dispersion advantage of overlapping windows is specific to bag-
   of-words matching. Under a dense retriever, a coherent table with its header is plausibly a
   better unit than an arbitrary 120-word slice. Nothing here speaks to that.
5. **Two C-bounded chunks still exceed the budget** (max 210 words): single table rows wide enough
   that splitting them would cut a row in half, which the implementation refuses to do.
6. A defect was found and fixed during this diagnostic: the bounded splitter budgeted the table
   body only, excluding the heading prefix, so chunks came out at up to 123 words while claiming
   120. Fixed in `src/chunk_variants.py` with a regression test, and the figures above are from
   after the fix.

### Remaining concerns

- The evaluation cannot currently distinguish these systems, and no amount of further variant
  building will change that. Harder queries are the prerequisite for every other question here.
- Heading quality is uneven in PATRAM's output: a running header and a section title both arrive
  as a `heading` block. The q05 distractor wins partly because of this. Distinguishing running
  headers from real headings is a concrete, testable improvement to condition C, and it is a change
  to the chunker rather than to the model or the dataset.

### Next step

Not more variants. Harder queries first, then a chunk-size and `b` sweep, then dense or hybrid
retrieval. Stage 3 remains separate.
