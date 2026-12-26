# Evaluation dataset

Five public Government of India documents, 25 selected pages, chosen for structural
diversity rather than topic.

## The PDFs are not in this repository

No publisher among the four candidates grants redistribution in writing. Every document is
therefore recorded as `redistribution_permission: "unclear"` and `data/raw/` is in
`.gitignore`. Rebuild the collection locally:

```
python scripts/fetch_dataset.py          # download what is missing, then check hashes
python scripts/fetch_dataset.py --verify # check only
python -m src.build_manifest             # regenerate data/manifest.json
```

On Windows PowerShell the commands are the same; only the venv activation differs
(`.venv\Scripts\Activate.ps1` rather than `source .venv/bin/activate`).

## Files

| File | Tracked | What it is |
|---|---|---|
| `dataset_spec.json` | yes | The curated half: source URLs, licensing evidence, and the reason for every page range. Edited by hand. |
| `manifest.json` | yes | Generated. The spec plus measurements taken from the PDFs (page counts, SHA-256, per-page structure). Do not edit; run `src/build_manifest.py`. |
| `reports/selected_pages_inspection.json` | yes | Full `src/inspect_pdf.py` output for the 25 selected pages, including table detection. |
| `raw/` | **no** | The PDFs. Fetched by `scripts/fetch_dataset.py`. |

## Page numbering

`pdf_page` everywhere means the 1-based position in the file, matching `Page.page_number`
in `src/schema.py`. It is **not** the printed folio. Each document records
`printed_page_offset` and `printed_page_note`; the offsets are −1, −5, −51, −1 and −7.
The Economic Survey chapter volume uses roman numerals in its front matter, where the
offset does not apply at all. Citations shown to a user should quote the printed folio;
everything internal should key on `pdf_page`.

## What the collection covers

| Document | Pages | Text layer | Selected | Why it is in the set |
|---|---|---|---|---|
| PM-USHA Guidelines | 49 | searchable | 4 | Born-digital Word export. Plain ruled tables, merged row headers, empty cells. The easy baseline. |
| MoSPI Annual Report 2025-26 | 163 | mixed (16 pages without) | 6 | An image-only cover, nested statistical headers, a chart printed above its own data table, and two annexures whose table text is drawn as vector outlines. |
| Economic Survey 2025-26, chapters | 740 | searchable | 5 | Running prose with banded tables, a boxed case study, a dual-axis chart, endnotes, and roman-numbered front matter. |
| Economic Survey 2025-26, infographics | 45 | searchable | 5 | Chart-dense multi-panel layouts, rotated axis labels, choropleth maps, and legacy non-Unicode Devanagari on the cover. |
| Economic Survey 2025-26, Statistical Appendix | 233 | searchable | 5 | Three-level column headers, symbol footnotes bound to cells, and two tables typeset sideways on unrotated pages. |

Two cases are worth naming because they decide the PATRAM-versus-baseline comparison:

- **MoSPI PDF pages 152 and 156** look like ordinary tables but carry no text layer: their
  glyphs are vector outlines. PyMuPDF extracts 37 and 38 characters respectively (the
  running header and folio) from 515 and 820 drawing operations. Conventional extraction
  cannot read these pages at all.
- **Statistical Appendix PDF pages 115 and 151** have `page.rotation == 0` while 100% of
  their text lines are drawn at 90°. Code that trusts the page's `/Rotate` attribute will
  treat them as upright.

## Known limits of the measurements

`structural_features` is heuristic. In particular `charts` counts any page with 25 or more
vector drawing operations plus some text, which also fires on ruled table grids: it is a
confirmed false positive for the PM-USHA guidelines and the Statistical Appendix. The
per-page `reason` fields in `dataset_spec.json` were checked by rendering the pages and
looking at them, and are the verified description.

## Excluded candidate

The **RBI Annual Report 2025-26** is listed in `manifest.json` under
`excluded_candidates` and was not downloaded. The correct PDF link was found on
`rbi.org.in`, but `rbidocs.rbi.org.in` answers automated requests with an F5/TSPD
JavaScript bot challenge instead of the file. Working around that would mean circumventing
an access control, so it was not attempted. To add the document, download it manually in a
browser to `data/raw/rbi/rbi_annual_report_2025_26.pdf`, move its entry from
`excluded_candidates` into `documents` in `dataset_spec.json` with page selections, and
rerun `src/build_manifest.py`.
