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

