"""Diagnostic chunking variants for the B/C investigation. Not benchmark conditions.

Condition C scored below condition B, and C differs from B in two ways at once: its chunks
carry a heading-path prefix, and its chunks are much longer because a table is never split.
These two variants each hold one of those differences at C's value and change the other, so the
effect can be attributed:

    C             heading prefix YES   tables whole YES     (the benchmark condition)
    C-noprefix    heading prefix NO    tables whole YES     isolates the prefix
    C-bounded     heading prefix YES   tables split  NO     isolates chunk length

Both reuse `_grouped_blocks` from `src.chunks`, so block grouping is identical to C by
construction rather than by a second implementation that might drift.

`C-bounded` splits a long table into row groups and **repeats the header rows in every group**,
so a row group is still interpretable on its own: the column meanings travel with the numbers.
Its word budget is set to 120, the same as condition B's flat window, chosen once so that
C-bounded and B are comparable on length. It is not tuned against the scores.

Nothing here modifies conditions A, B or C or their artefacts.
"""
from __future__ import annotations

import re
from typing import Any

from src.chunks import Chunk, STRUCTURE_WORDS, _grouped_blocks, _heading_prefix
from src.parse import TABLE_SEPARATOR
from src.schema import Page

# Same as the flat window used by condition B, so length is comparable between B and C-bounded.
BOUNDED_WORDS = 120

TR_OPEN = re.compile(r"\s*<tr\b", re.I)
TABLE_TAG = re.compile(r"\s*</?table\b", re.I)


def _is_pipe_table(lines: list[str]) -> bool:
    return any(TABLE_SEPARATOR.match(line) and "|" in line for line in lines[:4])


def split_pipe_table(lines: list[str], budget_words: int) -> list[list[str]]:
    """Split a Markdown pipe table into row groups, repeating the header in each.

    The header is every row up to and including the `|---|` separator. A single body row longer
    than the budget is still emitted on its own rather than broken mid-row: a half row is worse
    than a long one.
    """
    separator = next((i for i, line in enumerate(lines) if TABLE_SEPARATOR.match(line)), None)
    if separator is None:
        return [lines]
    header, body = lines[:separator + 1], lines[separator + 1:]
    if not body:
        return [lines]
    header_words = sum(len(line.split()) for line in header)

    groups, current, words = [], [], 0
    for row in body:
        row_words = len(row.split())
        if current and header_words + words + row_words > budget_words:
            groups.append([*header, *current])
            current, words = [], 0
        current.append(row)
        words += row_words
    if current:
        groups.append([*header, *current])
    return groups


def split_html_table(lines: list[str], budget_words: int) -> list[list[str]]:
    """Split an HTML table on `<tr>` boundaries, repeating its first row in each group.

    Used for the pages where PATRAM emitted HTML rather than pipes (it does so for tables with
    merged cells). If the rows cannot be located the table is returned whole: a broken fragment
    of markup is worse than one long chunk.
    """
    starts = [i for i, line in enumerate(lines) if TR_OPEN.match(line)]
    if len(starts) < 2:
        return [lines]
    opening = [line for line in lines[:starts[0]] if TABLE_TAG.match(line)] or ["<table>"]
    rows = [lines[a:b] for a, b in zip(starts, [*starts[1:], len(lines)])]
    head, rest = rows[0], rows[1:]
    if not rest:
        return [lines]
    head_words = sum(len(line.split()) for line in head)

    groups, current, words = [], [], 0
    for row in rest:
        row_words = sum(len(line.split()) for line in row)
        if current and head_words + words + row_words > budget_words:
            groups.append([*opening, *head, *[line for r in current for line in r], "</table>"])
            current, words = [], 0
        current.append(row)
        words += row_words
    if current:
        groups.append([*opening, *head, *[line for r in current for line in r], "</table>"])
    return groups


def split_table_lines(lines: list[str], budget_words: int) -> list[list[str]]:
    """Split a table block's lines into header-carrying row groups."""
    if _is_pipe_table(lines):
        return split_pipe_table(lines, budget_words)
    if any("<table" in line.lower() for line in lines[:4]):
        return split_html_table(lines, budget_words)
    return [lines]


def _path_of_group(group) -> list[str]:
    body = [b for b in group if b.type != "heading"]
    return body[0].heading_path if body else [*group[0].heading_path, group[0].text]


def _emit(condition: str, strategy: str, page: Page, printed_page: str | None,
          source: dict[str, Any] | None, number: int, path: list[str], parts: list[str],
          group, oversize: bool) -> Chunk | None:
    text = "\n".join(p for p in parts if p.strip())
    if not text.strip():
        return None
    return Chunk(
        chunk_id=f"{condition}:{page.document_id}:p{page.page_number}:c{number}",
        condition=condition, strategy=strategy, document_id=page.document_id,
        pdf_page=page.page_number, printed_page=printed_page, reader=page.reader, text=text,
        block_ids=[b.id for b in group], block_types=[b.type for b in group],
        heading_path=list(path), oversize=oversize, source=dict(source or {}),
    )


def structure_chunks_no_prefix(page: Page, *, printed_page: str | None = None,
                               source: dict[str, Any] | None = None,
                               max_words: int = STRUCTURE_WORDS) -> list[Chunk]:
    """Diagnostic C-noprefix: C's grouping, but heading text is metadata only.

    `heading_path` is still populated, so a retrieved chunk can still be shown with its
    hierarchy and cited; it is simply not part of the searchable text.
    """
    chunks, number = [], 0
    for group in _grouped_blocks(page, max_words):
        path = _path_of_group(group)
        parts = [b.text for b in group if b.type != "heading"]
        if not any(p.strip() for p in parts):
            # A heading-only group would have no text at all without its prefix. Keep the
            # heading so the page does not silently lose content.
            parts = [b.text for b in group]
        number += 1
        chunk = _emit("C-noprefix", "structure-noprefix", page, printed_page, source, number,
                      path, parts, group,
                      oversize=any(b.type == "table" for b in group)
                      and len(" ".join(parts).split()) > max_words)
        if chunk:
            chunks.append(chunk)
        else:
            number -= 1
    return chunks


def structure_chunks_bounded(page: Page, *, printed_page: str | None = None,
                             source: dict[str, Any] | None = None,
                             max_words: int = BOUNDED_WORDS) -> list[Chunk]:
    """Diagnostic C-bounded: C's grouping and heading prefixes, but no oversized chunks.

    A table longer than the budget becomes several row-group chunks, each repeating the table's
    header rows so the columns stay interpretable. Non-table groups are grouped at the same
    budget.
    """
    chunks, number = [], 0
    for group in _grouped_blocks(page, max_words):
        path = _path_of_group(group)
        prefix = [_heading_prefix(path)] if path else []
        body = [b for b in group if b.type != "heading"]
        if not body:
            number += 1
            chunk = _emit("C-bounded", "structure-bounded", page, printed_page, source, number,
                          path, [*prefix, group[0].text], group, oversize=False)
            if chunk:
                chunks.append(chunk)
            else:
                number -= 1
            continue

        # The prefix is part of the chunk, so it comes out of the budget. Without this the
        # chunks would exceed max_words by the length of the heading path and stop being
        # comparable with condition B's windows.
        prefix_words = len(" ".join(prefix).split())
        body_budget = max(max_words - prefix_words, 1)

        tables = [b for b in body if b.type == "table"]
        if len(tables) == 1 and len(body) == 1:
            pieces = split_table_lines(tables[0].lines, body_budget)
        else:
            pieces = [[line for b in body for line in b.lines]]

        for piece in pieces:
            number += 1
            chunk = _emit("C-bounded", "structure-bounded", page, printed_page, source, number,
                          path, [*prefix, *piece], group,
                          oversize=len(" ".join(piece).split()) > max_words)
            if chunk:
                chunks.append(chunk)
            else:
                number -= 1
    return chunks
