"""Retrieval metrics.

Recall@K = |relevant ∩ top-K retrieved| / |relevant|

Example: 5 relevant products exist, 4 of them appear in the top 10 -> 4/5 = 0.8.
Queries with no relevant products are undefined for recall and are reported
separately instead of being silently counted as 0 or 1.
"""
from collections.abc import Sequence


def recall_at_k(retrieved: Sequence[int], relevant: set[int], k: int = 10) -> float | None:
    if not relevant:
        return None
    hits = len(set(retrieved[:k]) & relevant)
    return hits / len(relevant)


def hit_at_k(retrieved: Sequence[int], relevant: set[int], k: int = 10) -> float | None:
    """1.0 if at least one relevant product is in the top K (useful companion to recall)."""
    if not relevant:
        return None
    return 1.0 if set(retrieved[:k]) & relevant else 0.0


def reciprocal_rank(retrieved: Sequence[int], relevant: set[int]) -> float | None:
    if not relevant:
        return None
    for i, pid in enumerate(retrieved, 1):
        if pid in relevant:
            return 1.0 / i
    return 0.0


def mean(values: Sequence[float | None]) -> float | None:
    vals = [v for v in values if v is not None]
    return sum(vals) / len(vals) if vals else None
