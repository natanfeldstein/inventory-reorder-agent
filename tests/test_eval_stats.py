"""T10.2: Wilson 95% interval (spec §8, formula sheet; z* = 1.96)."""

import pytest

from eval.stats import overlaps, wilson


def test_spec_examples():
    assert [round(x, 2) for x in wilson(4, 5)] == [0.38, 0.96]
    assert [round(x, 2) for x in wilson(45, 50)] == [0.79, 0.96]


def test_ten_out_of_ten_is_still_wide():
    """Session 5: 10/10 is still consistent with an agent that is often wrong."""
    low, high = wilson(10, 10)
    assert high == pytest.approx(1.0)
    assert low < 0.75


def test_bounds_stay_in_0_1():
    for c, n in [(0, 1), (0, 32), (32, 32), (1, 1)]:
        low, high = wilson(c, n)
        assert 0.0 <= low <= high <= 1.0


def test_zero_runs_or_bad_counts_are_errors():
    for c, n in [(0, 0), (3, 2), (-1, 5)]:
        with pytest.raises(ValueError):
            wilson(c, n)


def test_overlap():
    assert overlaps((0.38, 0.96), (0.79, 0.96))
    assert not overlaps((0.10, 0.40), (0.50, 0.90))
    assert overlaps((0.10, 0.50), (0.50, 0.90))  # touching counts as overlapping
