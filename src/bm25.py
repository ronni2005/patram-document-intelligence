"""Tokenisation and Okapi BM25, implemented here rather than taken from a library.

Three reasons for writing it out: the corpus is 25 pages so nothing needs to be fast, the
tokeniser has to be right for this dataset rather than right in general (Indian digit grouping,
Devanagari, numbers with decimal points, years written 2025-26), and an A/B/C comparison is
only fair if every condition is scored by identical code with identical parameters.

Standard Okapi BM25 with the usual defaults, k1=1.5 and b=0.75:

    score(q, d) = sum over terms t in q of  IDF(t) * f(t,d) * (k1 + 1)
                                          -------------------------------------
                                          f(t,d) + k1 * (1 - b + b * |d| / avgdl)

    IDF(t) = ln( 1 + (N - n(t) + 0.5) / (n(t) + 0.5) )

The `+1` inside the logarithm is the standard non-negative variant: a term appearing in every
document scores slightly above zero instead of negative, so a common word cannot push a
document below a document that lacks the term entirely.
"""
from __future__ import annotations

import json
import math
import re
import unicodedata
from collections import Counter
from pathlib import Path
from typing import Any, Iterable, Sequence

K1 = 1.5
B = 0.75

# Combining marks have to be listed explicitly: Python's `\w` matches only characters that are
# alphanumeric, and a Devanagari vowel sign or virama is a mark, not a letter. Without these,
# "आर्थिक" would be cut at every virama into "आर", "थ", "क". The ranges are the combining
# diacritical marks (Latin) and the Devanagari block except the danda and double danda at
# U+0964-U+0965, which are sentence punctuation. Another Indic script would need its own range.
MARKS = "\u0300-\u036f\u0900-\u0963\u0966-\u097f"

# A token is a run of letters/digits/marks in any script, optionally continuing through an
# internal . , - / followed by more of the same. That keeps "2025-26", "3.33", "1,23,456",
# "GDP/GVA" and "आर्थिक" whole, which matters when the corpus is statistical tables.
WORD = rf"[^\W_{MARKS}]|[{MARKS}]"
TOKEN = re.compile(rf"(?:{WORD})+(?:[.,\-/](?:{WORD})+)*", re.UNICODE)


def tokenize(text: str) -> list[str]:
    """Lowercased tokens of `text`, Unicode-normalised to NFC.

    No stemming and no stop-word list. Stemming an English/Hindi mixed corpus of statistical
    tables would do more harm than good, and BM25's IDF already discounts common words.
    """
    if not isinstance(text, str):
        raise TypeError(f"text must be a string, not {type(text).__name__}")
    normalised = unicodedata.normalize("NFC", text)
    return [m.group(0).lower() for m in TOKEN.finditer(normalised)]


class BM25Index:
    """An in-memory BM25 index over a fixed list of documents.

    `doc_ids` and `texts` are parallel. Nothing is mutated after construction, so the same
    index object can be queried repeatedly and saved verbatim.
    """

    def __init__(self, doc_ids: Sequence[str], texts: Sequence[str],
                 k1: float = K1, b: float = B) -> None:
        if len(doc_ids) != len(texts):
            raise ValueError(f"doc_ids ({len(doc_ids)}) and texts ({len(texts)}) differ in length")
        if len(set(doc_ids)) != len(doc_ids):
            duplicates = [d for d, n in Counter(doc_ids).items() if n > 1]
            raise ValueError(f"duplicate doc_ids: {duplicates[:5]}")
        self.doc_ids = list(doc_ids)
        self.k1 = float(k1)
        self.b = float(b)
        self.term_frequencies: list[dict[str, int]] = []
        self.lengths: list[int] = []
        document_frequency: Counter[str] = Counter()
        for text in texts:
            tokens = tokenize(text)
            counts = Counter(tokens)
            self.term_frequencies.append(dict(counts))
            self.lengths.append(len(tokens))
            document_frequency.update(counts.keys())
        self.n_docs = len(self.doc_ids)
        self.avg_length = (sum(self.lengths) / self.n_docs) if self.n_docs else 0.0
        self.idf = {
            term: math.log(1 + (self.n_docs - freq + 0.5) / (freq + 0.5))
            for term, freq in document_frequency.items()
        }

    @property
    def vocabulary_size(self) -> int:
        return len(self.idf)

    def score(self, query_tokens: Iterable[str]) -> list[float]:
        """BM25 score of every document for these query tokens, in `doc_ids` order."""
        scores = [0.0] * self.n_docs
        if not self.n_docs:
            return scores
        for term in query_tokens:
            idf = self.idf.get(term)
            if idf is None:
                continue
            for i, counts in enumerate(self.term_frequencies):
                f = counts.get(term)
                if not f:
                    continue
                norm = 1 - self.b + self.b * (self.lengths[i] / self.avg_length
                                              if self.avg_length else 0.0)
                scores[i] += idf * (f * (self.k1 + 1)) / (f + self.k1 * norm)
        return scores

    def search(self, query: str, k: int = 10) -> list[tuple[str, float]]:
        """Top `k` (doc_id, score), best first. Zero-scoring documents are not returned.

        Ties break on the document's position in `doc_ids`, which is the order chunks were
        built in, so results are deterministic and identical across runs and conditions.
        """
        if k < 1:
            raise ValueError("k must be >= 1")
        scores = self.score(tokenize(query))
        ranked = sorted(((s, i) for i, s in enumerate(scores) if s > 0),
                        key=lambda pair: (-pair[0], pair[1]))
        return [(self.doc_ids[i], round(score, 6)) for score, i in ranked[:k]]

    # --- persistence ---

    def to_dict(self) -> dict[str, Any]:
        return {
            "format": "bm25-okapi-1",
            "k1": self.k1, "b": self.b,
            "n_docs": self.n_docs,
            "avg_length": self.avg_length,
            "vocabulary_size": self.vocabulary_size,
            "doc_ids": self.doc_ids,
            "lengths": self.lengths,
            "term_frequencies": self.term_frequencies,
            "idf": self.idf,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> BM25Index:
        if data.get("format") != "bm25-okapi-1":
            raise ValueError(f"unknown index format: {data.get('format')!r}")
        index = cls.__new__(cls)
        index.doc_ids = list(data["doc_ids"])
        index.k1 = float(data["k1"])
        index.b = float(data["b"])
        index.term_frequencies = [dict(d) for d in data["term_frequencies"]]
        index.lengths = list(data["lengths"])
        index.n_docs = int(data["n_docs"])
        index.avg_length = float(data["avg_length"])
        index.idf = dict(data["idf"])
        return index

    def save(self, path) -> None:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.to_dict(), ensure_ascii=False) + "\n", encoding="utf-8")

    @classmethod
    def load(cls, path) -> BM25Index:
        return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))
