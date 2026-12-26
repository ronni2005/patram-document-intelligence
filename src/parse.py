"""Parse PATRAM's Markdown output into schema blocks.

The parser is line based and never rejects a page. Malformed constructs are kept as text and
reported as warnings. Only markup is dropped: heading markers, one level of ">", code fences
and horizontal rules. List markers and table rows are kept as written.
"""
from __future__ import annotations

import re
from typing import Any

from src.schema import Block, Page

FENCE = re.compile(r"\s*(`{3,}|~{3,})\s*([^`]*?)\s*$")
HEADING = re.compile(r" {0,3}(#{1,6})(?:[ \t]+(.*))?$")
TIGHT_HEADING = re.compile(r" {0,3}(#{2,6})([^#\s].*)$")  # "##Title": missing space
RULE = re.compile(r" {0,3}([-*_])[ \t]*(?:\1[ \t]*){2,}$")
LIST_ITEM = re.compile(r"\s*(?:[-*+•]|\d{1,9}[.)])\s+\S")
QUOTE = re.compile(r" {0,3}> ?")
TABLE_SEPARATOR = re.compile(r"\s*\|?\s*:?-+:?\s*(?:\|\s*:?-+:?\s*)*\|?\s*$")
HTML_TABLE = re.compile(r"\s*<table\b", re.I)


def unwrap_fence(text: str) -> tuple[str, list[str]]:
    """Remove the code fence PATRAM puts around a whole page, even if it was never closed."""
    lines = text.strip("\n").split("\n")
    opening = FENCE.match(lines[0])
    if not opening or opening[2].lower() not in ("", "markdown", "md"):
        return text, []
    body = lines[1:]
    while body and not body[-1].strip():
        body.pop()
    fences = [i for i, line in enumerate(body) if FENCE.match(line)]
    closed = bool(fences) and fences[-1] == len(body) - 1 and not FENCE.match(body[-1])[2]
    if not opening[2]:
        # A bare fence may be an ordinary code block, so unwrap only if it spans the page.
        return ("\n".join(body[:-1]), []) if closed and len(fences) == 1 else (text, [])
    # Inner code blocks use fences in pairs, so an odd count means the last one is the wrapper's.
    if closed and len(fences) % 2 == 1:
        return "\n".join(body[:-1]), []
    if len(fences) == 1 and not FENCE.match(body[fences[0]])[2]:
        del body[fences[0]]
        return "\n".join(body), ["text found after the closing page fence"]
    return "\n".join(body), ["page fence is not closed; output may be truncated"]


def _cell_count(row: str) -> int:
    row = re.sub(r"\\\|", "", row).strip()
    return len(row.removeprefix("|").removesuffix("|").split("|"))


def _starts_table(lines: list[str], i: int) -> bool:
    if "|" not in lines[i] or i + 1 == len(lines):
        return False
    following = lines[i + 1]
    if "|" in following and TABLE_SEPARATOR.match(following):
        return True
    return lines[i].lstrip().startswith("|") and following.lstrip().startswith("|")


def _starts_block(lines: list[str], i: int) -> bool:
    """True if line i starts something other than a paragraph or a list."""
    line = lines[i]
    return bool(FENCE.match(line) or HEADING.match(line) or TIGHT_HEADING.match(line)
                or RULE.match(line) or QUOTE.match(line) or HTML_TABLE.match(line)
                or _starts_table(lines, i))


def _interrupts_paragraph(line: str) -> bool:
    # As in CommonMark, only "1." interrupts, so a wrapped line such as "1947. It was" stays text.
    return bool(LIST_ITEM.match(line)) and not re.match(r"\s*(?!1[.)])\d", line)


class _Builder:
    """Collects blocks and assigns IDs, order and heading hierarchy."""

    def __init__(self) -> None:
        self.blocks: list[Block] = []
        self.open_headings: list[Block] = []

    def add(self, kind: str, lines: list[str], level: int | None = None, language: str | None = None) -> None:
        if level is not None:
            while self.open_headings and self.open_headings[-1].level >= level:
                self.open_headings.pop()
        n = len(self.blocks) + 1
        block = Block(id=f"b{n}", order=n, type=kind, lines=lines, level=level,
                      parent=self.open_headings[-1].id if self.open_headings else None,
                      heading_path=[h.text for h in self.open_headings], language=language)
        self.blocks.append(block)
        if level is not None:
            self.open_headings.append(block)


def parse_markdown(markdown: str) -> tuple[list[Block], list[str]]:
    """Return the page's blocks in reading order, and warnings about malformed input."""
    if not isinstance(markdown, str):
        raise TypeError(f"markdown must be a string, not {type(markdown).__name__}")
    text = markdown.removeprefix("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    if not text.strip():
        return [], ["page is empty"]
    text, warnings = unwrap_fence(text)
    lines = [line.rstrip() for line in text.split("\n")]
    out = _Builder()
    end = len(lines)
    i = 0
    while i < end:
        line = lines[i]
        start = i
        if not line or RULE.match(line):
            i += 1

        elif fence := FENCE.match(line):
            i += 1
            while i < end and not _closes(fence[1], lines[i]):
                i += 1
            body = lines[start + 1:i]
            language = fence[2] or None
            if language and " " in language:  # more than a language name: keep it as text
                body, language = [language, *body], None
                warnings.append("text found on a code fence line")
            if i == end:
                warnings.append("code block is not closed")
            i += 1
            if any(body):
                out.add("code", body, language=language)
            else:
                warnings.append("empty code block dropped")

        elif heading := HEADING.match(line) or TIGHT_HEADING.match(line):
            i += 1
            title = re.sub(r"(?:^|[ \t]+)#+$", "", heading[2] or "").strip()
            if title:
                out.add("heading", [title], level=len(heading[1]))
                if not HEADING.match(line):
                    warnings.append(f"heading has no space after its marker: {line.strip()!r}")
            else:
                warnings.append("empty heading dropped")

        elif HTML_TABLE.match(line):
            i = _html_table_end(lines, start)
            body = [s for s in lines[start:i] if s]
            if _open_tables(body) > 0:
                warnings.append("HTML table is not closed")
            out.add("table", body)

        elif _starts_table(lines, i):
            while i < end and "|" in lines[i]:
                i += 1
            rows = lines[start:i]
            if not TABLE_SEPARATOR.match(rows[1]):
                warnings.append("table has no header separator")
            if len({_cell_count(r) for r in rows}) > 1:
                warnings.append("table rows have different numbers of cells")
            out.add("table", rows)

        elif QUOTE.match(line):
            while i < end and QUOTE.match(lines[i]):
                i += 1
            body = [QUOTE.sub("", s, count=1) for s in lines[start:i]]
            if any(s.strip() for s in body):
                out.add("blockquote", body)
            else:
                warnings.append("empty blockquote dropped")

        elif LIST_ITEM.match(line):
            i = _list_end(lines, start)
            out.add("list", [s for s in lines[start:i] if s])

        else:
            i += 1
            while i < end and lines[i] and not _starts_block(lines, i) and not _interrupts_paragraph(lines[i]):
                i += 1
            out.add("paragraph", [s.strip() for s in lines[start:i]])
    return out.blocks, warnings


def _closes(opening: str, line: str) -> bool:
    stripped = line.strip()
    return len(stripped) >= len(opening) and set(stripped) == {opening[0]}


def _open_tables(lines: list[str]) -> int:
    text = "\n".join(lines).lower()
    return len(re.findall(r"<table\b", text)) - text.count("</table>")


def _html_table_end(lines: list[str], start: int) -> int:
    """Line after the closing tag. An unclosed table stops at a blank line or heading."""
    depth = 0
    for i in range(start, len(lines)):
        depth += _open_tables([lines[i]])
        if depth <= 0:
            return i + 1
    i = start + 1
    while i < len(lines) and lines[i] and not HEADING.match(lines[i]):
        i += 1
    return i


def _list_end(lines: list[str], start: int) -> int:
    """Line after the list. Blank lines may separate items and indented continuations."""
    i = start + 1
    while i < len(lines):
        if not lines[i]:
            following = i + 1
            while following < len(lines) and not lines[following]:
                following += 1
            if following == len(lines) or _starts_block(lines, following):
                return i
            if not (LIST_ITEM.match(lines[following]) or lines[following].startswith(("  ", "\t"))):
                return i
            i = following
        elif _starts_block(lines, i):
            return i
        i += 1
    return i


def parse_page(markdown: str, document_id: str, page_number: int, reader: str = "patram",
               source: dict[str, Any] | None = None) -> Page:
    """Parse one page of Markdown into a validated Page."""
    blocks, warnings = parse_markdown(markdown)
    return Page(document_id=document_id, page_number=page_number, reader=reader,
                blocks=blocks, source=dict(source or {}), warnings=warnings)
