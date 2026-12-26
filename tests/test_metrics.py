import pytest

from src.metrics import evaluate, ranked_pages, recall_at_k, reciprocal_rank


# --- collapsing chunks to pages ---

def test_a_page_takes_the_rank_of_its_best_chunk():
    results = [("c1", 9.0), ("c2", 8.0), ("c3", 7.0)]
    page_of = {"c1": "doc:p5", "c2": "doc:p5", "c3": "doc:p9"}
    assert ranked_pages(results, page_of) == ["doc:p5", "doc:p9"]


def test_each_page_appears_once_however_many_chunks_it_contributed():
    results = [(f"c{i}", 10 - i) for i in range(5)]
    page_of = {f"c{i}": "doc:p1" for i in range(5)}
    assert ranked_pages(results, page_of) == ["doc:p1"]


def test_page_order_follows_chunk_order():
    results = [("c3", 9.0), ("c1", 5.0)]
    page_of = {"c1": "doc:p1", "c3": "doc:p3"}
    assert ranked_pages(results, page_of) == ["doc:p3", "doc:p1"]


def test_no_results_collapse_to_no_pages():
    assert ranked_pages([], {}) == []


# --- recall@k ---

@pytest.mark.parametrize("k, expected", [(1, 0.0), (2, 1.0), (3, 1.0), (10, 1.0)])
def test_recall_with_one_relevant_page_is_a_hit_rate(k, expected):
    assert recall_at_k(["doc:p1", "doc:p2"], ["doc:p2"], k) == expected


def test_recall_with_several_relevant_pages_is_a_proportion():
    retrieved = ["doc:p1", "doc:p2", "doc:p3"]
    assert recall_at_k(retrieved, ["doc:p2", "doc:p9"], 3) == 0.5
    assert recall_at_k(retrieved, ["doc:p1", "doc:p3"], 3) == 1.0


def test_finding_one_of_two_relevant_pages_is_not_counted_as_solved():
    assert recall_at_k(["doc:p1"], ["doc:p1", "doc:p2"], 1) == 0.5


def test_recall_ignores_anything_past_k():
    assert recall_at_k(["a", "b", "c", "gold"], ["gold"], 3) == 0.0


def test_recall_of_an_empty_result_list_is_zero():
    assert recall_at_k([], ["gold"], 5) == 0.0


def test_recall_rejects_a_bad_k_or_an_unjudged_query():
    with pytest.raises(ValueError, match="k must be >= 1"):
        recall_at_k(["a"], ["a"], 0)
    with pytest.raises(ValueError, match="at least one relevant page"):
        recall_at_k(["a"], [], 1)


# --- reciprocal rank ---

@pytest.mark.parametrize("retrieved, expected", [
    (["gold"], 1.0),
    (["x", "gold"], 0.5),
    (["x", "y", "gold"], 1 / 3),
    (["x", "y", "z"], 0.0),
    ([], 0.0),
])
def test_reciprocal_rank_uses_the_first_relevant_position(retrieved, expected):
    assert reciprocal_rank(retrieved, ["gold"]) == pytest.approx(expected)


def test_reciprocal_rank_takes_the_earliest_of_several_relevant_pages():
    assert reciprocal_rank(["x", "g2", "g1"], ["g1", "g2"]) == pytest.approx(0.5)


def test_reciprocal_rank_rejects_an_unjudged_query():
    with pytest.raises(ValueError, match="at least one relevant page"):
        reciprocal_rank(["a"], [])


# --- aggregation ---

def queries():
    return [
        {"query_id": "q1", "relevant_pages": ["p1"], "retrieved_pages": ["p1", "p2"]},
        {"query_id": "q2", "relevant_pages": ["p9"], "retrieved_pages": ["p1", "p2", "p9"]},
        {"query_id": "q3", "relevant_pages": ["p7"], "retrieved_pages": []},
    ]


def test_summary_averages_over_queries():
    summary = evaluate(queries(), ks=(1, 3))["summary"]
    assert summary["queries"] == 3
    assert summary["MRR"] == pytest.approx((1.0 + 1 / 3 + 0.0) / 3)
    assert summary["Recall@1"] == pytest.approx(1 / 3)
    assert summary["Recall@3"] == pytest.approx(2 / 3)


def test_every_aggregate_can_be_traced_to_its_queries():
    result = evaluate(queries(), ks=(1,))
    assert [r["query_id"] for r in result["per_query"]] == ["q1", "q2", "q3"]
    assert result["summary"]["MRR"] == pytest.approx(
        sum(r["reciprocal_rank"] for r in result["per_query"]) / 3)


def test_first_relevant_rank_is_reported_and_is_none_when_nothing_was_found():
    rows = {r["query_id"]: r for r in evaluate(queries())["per_query"]}
    assert rows["q1"]["first_relevant_rank"] == 1
    assert rows["q2"]["first_relevant_rank"] == 3
    assert rows["q3"]["first_relevant_rank"] is None


def test_evaluate_rejects_an_empty_query_set():
    with pytest.raises(ValueError, match="no queries"):
        evaluate([])


def test_a_perfect_run_scores_one_everywhere():
    perfect = [{"query_id": "q", "relevant_pages": ["p"], "retrieved_pages": ["p"]}]
    summary = evaluate(perfect, ks=(1, 5))["summary"]
    assert summary["MRR"] == 1.0 and summary["Recall@1"] == 1.0 and summary["Recall@5"] == 1.0
