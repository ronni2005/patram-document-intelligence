"""Chunk schema and the two chunking strategies shared by conditions A, B and C.

One `Chunk` is one unit that gets indexed and retrieved. The schema is identical across all
three conditions so that the only differences between them are the reader that produced the
text and the strategy that cut it up:

    A  pymupdf + flat        conventional baseline
    B  patram  + flat        same chunking as A, different reader
    C  patram  + structure   same reader as B, structure-aware chunking

`flat_chunks` is used by both A and B without modification. That is what makes A/B a clean
reader comparison and B/C a clean chunking comparison.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from typing import Any, Iterator

from src.schema import Block, Page

CONDITIONS = ("A", "B", "C")
# Labels reserved for diagnostic variants in src/chunk_variants.py. They are accepted by the
# schema so variants can reuse it, and kept separate from CONDITIONS so a variant can never be
# mistaken for one of the three benchmark conditions.
DIAGNOSTIC_CONDITIONS = ("C-noprefix", "C-bounded")
STRATEGIES = ("flat", "structure", "structure-noprefix", "structure-bounded")

# Flat chunking, applied identically to A and B.
FLAT_WORDS = 120
FLAT_OVERLAP = 30
# Structure-aware chunking: a group of blocks is flushed once it reaches this many words.
# A table is never split, so a single table may exceed it.
STRUCTURE_WORDS = 180


class ChunkError(ValueError):
    """The data does not follow the chunk schema."""


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


@dataclass
class Chunk:
    """One indexed unit of one page.

    `text` is exactly what gets tokenised. For condition C it includes the heading path, which
    is the point of structure-aware chunking: a table row is retrievable by the heading that
    governs it. `block_ids` point back into the `Page.blocks` the chunk came from, and are
    empty for condition A, which has no block structure.
    """

    chunk_id: str
    condition: str
    strategy: str
    document_id: str
    pdf_page: int           # 1-based position in the PDF file, not the printed folio
    printed_page: str | None
    reader: str
    text: str
    block_ids: list[str] = field(default_factory=list)
    block_types: list[str] = field(default_factory=list)
    heading_path: list[str] = field(default_factory=list)
    oversize: bool = False  # a table kept whole although it exceeds the word budget
    source: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.validate()

    @property
    def page_ref(self) -> str:
        """Page identity, shared by every chunk of that page in every condition."""
        return f"{self.document_id}:p{self.pdf_page}"

    @property
    def word_count(self) -> int:
        return len(self.text.split())

    @property
    def char_count(self) -> int:
        return len(self.text)

    def validate(self) -> None:
        problems = []
        for name in ("chunk_id", "document_id", "reader", "text"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                problems.append(f"{name} must be a non-empty string")
        if self.condition not in CONDITIONS + DIAGNOSTIC_CONDITIONS:
            problems.append(f"condition must be one of {CONDITIONS + DIAGNOSTIC_CONDITIONS}, "
                            f"not {self.condition!r}")
        if self.strategy not in STRATEGIES:
            problems.append(f"strategy must be one of {STRATEGIES}, not {self.strategy!r}")
        if not _is_int(self.pdf_page) or self.pdf_page < 1:
            problems.append("pdf_page must be an integer >= 1")
        if self.printed_page is not None and not isinstance(self.printed_page, str):
            problems.append("printed_page must be a string or None")
        for name in ("block_ids", "block_types", "heading_path"):
            value = getattr(self, name)
            if not isinstance(value, list) or not all(isinstance(s, str) for s in value):
                problems.append(f"{name} must be a list of strings")
        if isinstance(self.block_ids, list) and isinstance(self.block_types, list):
            if len(self.block_ids) != len(self.block_types):
                problems.append("block_ids and block_types must have the same length")
        if not isinstance(self.oversize, bool):
            problems.append("oversize must be a bool")
        if not isinstance(self.source, dict):
            problems.append("source must be a dict")
        if problems:
            raise ChunkError("; ".join(problems))

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["page_ref"] = self.page_ref
        data["word_count"] = self.word_count
        data["char_count"] = self.char_count
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Chunk:
        fields = {k: v for k, v in data.items()
                  if k not in ("page_ref", "word_count", "char_count")}
        try:
            return cls(**fields)
        except TypeError as e:
            raise ChunkError(f"invalid chunk data: {e}") from e


# --- strategy 1: flat, used by A and B -------------------------------------------------

def flat_windows(text: str, size: int = FLAT_WORDS, overlap: int = FLAT_OVERLAP) -> list[str]:
    """Split text into overlapping fixed-size word windows.

    This is deliberately the plainest possible chunker: it knows nothing about headings,
    tables or line structure, which is what makes it the conventional baseline. The final
    window is not padded, and a text shorter than one window becomes a single chunk.
    """
    if size < 1:
        raise ValueError("size must be >= 1")
    if not 0 <= overlap < size:
        raise ValueError("overlap must be >= 0 and < size")
    words = text.split()
    if not words:
        return []
    step = size - overlap
    windows = []
    for start in range(0, len(words), step):
        window = words[start:start + size]
        if not window:
            break
        windows.append(" ".join(window))
        if start + size >= len(words):
            break
    return windows


def flat_chunks(text: str, *, condition: str, document_id: str, pdf_page: int,
                printed_page: str | None, reader: str, source: dict[str, Any] | None = None,
                size: int = FLAT_WORDS, overlap: int = FLAT_OVERLAP) -> list[Chunk]:
    """Flat chunks for one page. Identical code path for A and B."""
    return [
        Chunk(chunk_id=f"{condition}:{document_id}:p{pdf_page}:c{n}", condition=condition,
              strategy="flat", document_id=document_id, pdf_page=pdf_page,
              printed_page=printed_page, reader=reader, text=window, source=dict(source or {}))
        for n, window in enumerate(flat_windows(text, size, overlap), 1)
    ]


# --- strategy 2: structure-aware, used by C --------------------------------------------

def _heading_prefix(heading_path: list[str]) -> str:
    return " > ".join(heading_path)


def _grouped_blocks(page: Page, max_words: int) -> Iterator[list[Block]]:
    """Group a page's blocks into chunk-sized runs that respect its structure.

    Rules, in order of priority:
      1. A table is always its own group and is never split, however long it is.
      2. A group never spans two different heading paths.
      3. Otherwise blocks accumulate until the group reaches `max_words`.
    A heading is attached to the group that follows it so the heading text is never indexed
    on its own, and it stays in `heading_path` for everything beneath it.
    """
    group: list[Block] = []
    words = 0
    pending_heading: list[Block] = []

    def path_of(block: Block) -> list[str]:
        return [*block.heading_path, block.text] if block.type == "heading" else block.heading_path

    for block in page.blocks:
        if block.type == "heading":
            if group:
                yield group
                group, words = [], 0
            pending_heading = [block]
            continue

        if block.type == "table":
            if group:
                yield group
                group, words = [], 0
            yield [*pending_heading, block]
            pending_heading = []
            continue

        if group and path_of(group[0]) != path_of(block):
            yield group
            group, words = [], 0

        if pending_heading:
            group.extend(pending_heading)
            words += sum(len(b.text.split()) for b in pending_heading)
            pending_heading = []

        group.append(block)
        words += len(block.text.split())
        if words >= max_words:
            yield group
            group, words = [], 0

    if group:
        yield group
    elif pending_heading:
        # A heading with nothing after it on the page: keep it rather than lose the text.
        yield pending_heading


def structure_chunks(page: Page, *, condition: str = "C", printed_page: str | None = None,
                     source: dict[str, Any] | None = None,
                     max_words: int = STRUCTURE_WORDS) -> list[Chunk]:
    """Structure-aware chunks for one parsed page.

    Each chunk's text is its heading path followed by the text of its blocks, so a figure in a
    table stays attached to the heading that gives it meaning. Tables are never split.
    """
    chunks = []
    for n, group in enumerate(_grouped_blocks(page, max_words), 1):
        body_blocks = [b for b in group if b.type != "heading"]
        path = (body_blocks[0].heading_path if body_blocks
                else [*group[0].heading_path, group[0].text])
        parts = [_heading_prefix(path)] if path else []
        # Heading blocks are already in `path`; emitting their text again would double their
        # term frequency and let a page win on its heading alone.
        parts += [b.text for b in group if b.type != "heading"]
        text = "\n".join(p for p in parts if p.strip())
        if not text.strip():
            continue
        has_table = any(b.type == "table" for b in group)
        chunks.append(Chunk(
            chunk_id=f"{condition}:{page.document_id}:p{page.page_number}:c{n}",
            condition=condition, strategy="structure", document_id=page.document_id,
            pdf_page=page.page_number, printed_page=printed_page, reader=page.reader,
            text=text,
            block_ids=[b.id for b in group], block_types=[b.type for b in group],
            heading_path=list(path),
            oversize=has_table and len(text.split()) > max_words,
            source=dict(source or {}),
        ))
    return chunks


# --- persistence -----------------------------------------------------------------------

def write_chunks(chunks: list[Chunk], path) -> None:
    """One JSON object per line, in chunk order."""
    from pathlib import Path

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        for chunk in chunks:
            handle.write(json.dumps(chunk.to_dict(), ensure_ascii=False) + "\n")


def read_chunks(path) -> list[Chunk]:
    from pathlib import Path

    text = Path(path).read_text(encoding="utf-8")
    return [Chunk.from_dict(json.loads(line)) for line in text.splitlines() if line.strip()]
