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
