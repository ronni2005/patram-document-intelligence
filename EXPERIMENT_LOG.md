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
