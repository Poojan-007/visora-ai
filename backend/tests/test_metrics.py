"""Unit tests for the evaluation metrics (Recall@10 is a graded requirement)."""
from app.evaluation.metrics import hit_at_k, mean, recall_at_k, reciprocal_rank


def test_recall_example_from_spec():
    # 5 relevant products, 4 of them in the top 10 -> 80%
    relevant = {1, 2, 3, 4, 5}
    retrieved = [1, 9, 2, 8, 3, 7, 4, 6, 10, 11, 5]  # 5 is at rank 11 -> outside top 10
    assert recall_at_k(retrieved, relevant, 10) == 0.8


def test_recall_only_counts_top_k():
    assert recall_at_k([9, 9, 1], {1}, k=2) == 0.0
    assert recall_at_k([9, 1], {1}, k=2) == 1.0


def test_recall_undefined_without_labels():
    assert recall_at_k([1, 2, 3], set()) is None


def test_hit_and_rr():
    assert hit_at_k([5, 6, 7], {7}) == 1.0
    assert hit_at_k([5, 6, 7], {8}) == 0.0
    assert reciprocal_rank([5, 6, 7], {7}) == 1 / 3
    assert reciprocal_rank([5, 6, 7], {8}) == 0.0


def test_mean_ignores_undefined():
    assert mean([1.0, None, 0.0]) == 0.5
    assert mean([None]) is None
