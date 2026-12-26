import math

import pytest

from src.bm25 import BM25Index, tokenize


# --- tokeniser ---

def test_tokens_are_lowercased_and_split_on_punctuation():
    assert tokenize("Gross Value Added (GVA)!") == ["gross", "value", "added", "gva"]


@pytest.mark.parametrize("text, expected", [
    ("2025-26", ["2025-26"]),           # a year range stays one token
    ("3.33 Crore", ["3.33", "crore"]),  # a decimal is not split
    ("1,23,456", ["1,23,456"]),         # Indian digit grouping survives
    ("GDP/GVA", ["gdp/gva"]),
    ("Table 6.4 (B)", ["table", "6.4", "b"]),
])
def test_numeric_and_compound_forms_relevant_to_this_corpus(text, expected):
    assert tokenize(text) == expected


def test_devanagari_is_tokenised_not_dropped():
    assert tokenize("आर्थिक कार्य विभाग") == ["आर्थिक", "कार्य", "विभाग"]


def test_mojibake_and_real_devanagari_do_not_tokenise_alike():
    """The infographics cover: what PyMuPDF returns vs what PATRAM returns."""
    assert tokenize("vkfFkZd dk;Z foHkkx") != tokenize("आर्थिक कार्य विभाग")


def test_unicode_is_normalised_so_equivalent_spellings_match():
    composed, decomposed = "\u00e9conomie", "e\u0301conomie"
    assert tokenize(composed) == tokenize(decomposed)


def test_markdown_table_pipes_do_not_become_tokens():
    assert tokenize("| Year | Value |") == ["year", "value"]


def test_empty_and_punctuation_only_text_yields_no_tokens():
    assert tokenize("") == []
    assert tokenize("|---|---|") == []


def test_tokenize_rejects_non_strings():
    with pytest.raises(TypeError):
        tokenize(None)


# --- index construction ---

CORPUS = {
    "d1": "the balance of payments table reports credit and debit",
    "d2": "gross value added by the primary sector",
    "d3": "under five mortality rates across states",
}


def build(corpus=CORPUS):
    return BM25Index(list(corpus), list(corpus.values()))


def test_index_records_lengths_and_average():
    index = build()
    assert index.n_docs == 3
    assert index.lengths == [len(tokenize(t)) for t in CORPUS.values()]
    assert index.avg_length == pytest.approx(sum(index.lengths) / 3)


def test_mismatched_inputs_are_rejected():
    with pytest.raises(ValueError, match="differ in length"):
        BM25Index(["a", "b"], ["only one"])


def test_duplicate_doc_ids_are_rejected():
    with pytest.raises(ValueError, match="duplicate doc_ids"):
        BM25Index(["a", "a"], ["one", "two"])


def test_an_empty_index_scores_nothing_without_crashing():
    index = BM25Index([], [])
    assert index.search("anything") == []


# --- scoring ---

def test_search_returns_the_document_containing_the_query_terms():
    assert build().search("mortality rates")[0][0] == "d3"


def test_documents_without_any_query_term_are_not_returned():
    results = build().search("mortality")
    assert [doc for doc, _ in results] == ["d3"]


def test_unknown_terms_score_nothing():
    assert build().search("zzzznotaword") == []


def test_scores_are_sorted_descending():
    scores = [s for _, s in build().search("the balance of payments value")]
    assert scores == sorted(scores, reverse=True)


def test_k_limits_the_number_of_results():
    assert len(build().search("the", k=2)) <= 2


def test_k_must_be_at_least_one():
    with pytest.raises(ValueError):
        build().search("the", k=0)


def test_a_term_in_every_document_still_scores_above_zero():
    """The +1 inside the IDF logarithm keeps a universal term non-negative."""
    index = BM25Index(["a", "b"], ["common word", "common thing"])
    assert all(score > 0 for _, score in index.search("common"))


def test_idf_falls_as_a_term_gets_more_common():
    index = BM25Index(["a", "b", "c"], ["rare common", "common", "common"])
    assert index.idf["rare"] > index.idf["common"]


def test_repeating_a_term_increases_the_score_with_diminishing_returns():
    index = BM25Index(["one", "two"], ["term filler filler", "term term term filler filler"])
    scores = dict(index.search("term", k=2))
    assert scores["two"] > scores["one"]
    # saturation: three occurrences score less than three times one occurrence
    assert scores["two"] < 3 * scores["one"]


def test_length_normalisation_prefers_the_shorter_document():
    """Documented behaviour, and the reason whole-table chunks in condition C are penalised."""
    short = "balance of payments"
    long = "balance of payments " + " ".join(f"filler{i}" for i in range(200))
    index = BM25Index(["short", "long"], [short, long])
    scores = dict(index.search("balance of payments", k=2))
    assert scores["short"] > scores["long"]


def test_scoring_matches_the_okapi_formula_by_hand():
    index = BM25Index(["d"], ["alpha beta beta"])
    f, length = 2, 3
    idf = math.log(1 + (1 - 1 + 0.5) / (1 + 0.5))
    expected = idf * (f * (1.5 + 1)) / (f + 1.5 * (1 - 0.75 + 0.75 * length / length))
    assert index.search("beta")[0][1] == pytest.approx(round(expected, 6))


def test_results_are_deterministic_across_identical_runs():
    assert build().search("the value of states") == build().search("the value of states")


def test_ties_break_on_corpus_order_not_at_random():
    index = BM25Index(["first", "second"], ["same text here", "same text here"])
    assert [doc for doc, _ in index.search("same text here", k=2)] == ["first", "second"]


# --- persistence ---

def test_index_round_trips_through_a_file(tmp_path):
    index = build()
    path = tmp_path / "index.json"
    index.save(path)
    restored = BM25Index.load(path)
    assert restored.doc_ids == index.doc_ids
    assert restored.idf == index.idf
    assert restored.search("mortality rates") == index.search("mortality rates")


def test_an_unknown_index_format_is_refused():
    with pytest.raises(ValueError, match="unknown index format"):
        BM25Index.from_dict({"format": "something-else"})
