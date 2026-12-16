"""T10.2: Wilson 95% interval for P_succ (spec §8, formula sheet; session 5 part e)."""

from __future__ import annotations

from math import sqrt

Z = 1.96  # 95%


def wilson(c: int, n: int, z: float = Z) -> tuple[float, float]:
    """Wilson score interval for c successes out of n runs."""
    if n <= 0 or c < 0 or c > n:
        raise ValueError(f"need 0 <= c <= n and n > 0, got c={c}, n={n}")
    p = c / n
    denom = 1 + z**2 / n
    center = (p + z**2 / (2 * n)) / denom
    half = z * sqrt(p * (1 - p) / n + z**2 / (4 * n**2)) / denom
    return max(0.0, center - half), min(1.0, center + half)


def overlaps(a: tuple[float, float], b: tuple[float, float]) -> bool:
    """True if two intervals share any point. Then this set cannot tell which model is better."""
    return a[0] <= b[1] and b[0] <= a[1]
