"""Page and block schema shared by every document reader (PATRAM and PyMuPDF)."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from typing import Any

BLOCK_TYPES = ("heading", "paragraph", "list", "table", "blockquote", "code")


class SchemaError(ValueError):
    """The data does not follow the page/block schema."""


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


@dataclass
class Block:
    """One structural element of a page.

    `parent` is the ID of the nearest governing heading on the same page, and `heading_path`
    holds the text of all governing headings, outermost first. A heading's own text is not
    part of its own path.
    """

    id: str
    order: int
    type: str
    lines: list[str]
    level: int | None = None
    parent: str | None = None
    heading_path: list[str] = field(default_factory=list)
    language: str | None = None  # info string of a code block, e.g. "python"

    @property
    def text(self) -> str:
        return "\n".join(self.lines)


@dataclass
class Page:
    """One page as produced by one reader. Validated on construction."""

    document_id: str
    page_number: int  # 1-based position in the source file, not the printed page number
    reader: str  # e.g. "patram" or "pymupdf"
    blocks: list[Block]
    source: dict[str, Any] = field(default_factory=dict)  # file name, hash, model revision, ...
    warnings: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.validate()

    def block_ref(self, block: Block) -> str:
        """Block identifier that is unique across documents and pages."""
        return f"{self.document_id}:p{self.page_number}:{block.id}"

    def validate(self) -> None:
        """Raise SchemaError listing every problem found."""
        problems = []
        for name in ("document_id", "reader"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                problems.append(f"{name} must be a non-empty string")
        if not _is_int(self.page_number) or self.page_number < 1:
            problems.append("page_number must be an integer >= 1")
        if not isinstance(self.source, dict):
            problems.append("source must be a dict")
        if not isinstance(self.warnings, list) or not all(isinstance(w, str) for w in self.warnings):
            problems.append("warnings must be a list of strings")
        if not isinstance(self.blocks, list) or not all(isinstance(b, Block) for b in self.blocks):
            problems.append("blocks must be a list of Block")
        else:
            problems += self._block_problems()
        if problems:
            raise SchemaError("; ".join(problems))

    def _block_problems(self) -> list[str]:
        problems = []
        seen: set[str] = set()
        headings: dict[str, Block] = {}
        for position, b in enumerate(self.blocks, 1):
            where = f"block {position}"
            if not isinstance(b.id, str) or not b.id:
                problems.append(f"{where}: id must be a non-empty string")
                continue
            if b.id in seen:
                problems.append(f"{where}: duplicate id {b.id!r}")
            seen.add(b.id)
            if b.order != position:
                problems.append(f"{where}: order is {b.order!r}, expected {position}")
            if b.type not in BLOCK_TYPES:
                problems.append(f"{where}: unknown type {b.type!r}")
            if b.type == "heading":
                if not _is_int(b.level) or not 1 <= b.level <= 6:
                    problems.append(f"{where}: heading level must be 1 to 6")
            elif b.level is not None:
                problems.append(f"{where}: only headings have a level")
            if not isinstance(b.lines, list) or not all(isinstance(s, str) for s in b.lines):
                problems.append(f"{where}: lines must be a list of strings")
                continue
            if not b.text.strip():
                problems.append(f"{where}: block has no text")
            if b.parent is None:
                expected_path = []
            elif isinstance(b.parent, str) and b.parent in headings:
                parent = headings[b.parent]
                expected_path = [*parent.heading_path, parent.text]
                if b.type == "heading" and _is_int(b.level) and _is_int(parent.level) and parent.level >= b.level:
                    problems.append(f"{where}: parent heading is not a higher level")
            else:
                problems.append(f"{where}: parent {b.parent!r} is not an earlier heading")
                expected_path = b.heading_path
            if b.heading_path != expected_path:
                problems.append(f"{where}: heading_path does not match its parent")
            if b.type == "heading":
                headings[b.id] = b
        return problems

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=2) + "\n"

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Page:
        try:
            return cls(**{**data, "blocks": [Block(**b) for b in data["blocks"]]})
        except (TypeError, KeyError) as e:  # missing or unknown fields
            raise SchemaError(f"invalid page data: {e}") from e

    @classmethod
    def from_json(cls, text: str) -> Page:
        return cls.from_dict(json.loads(text))
