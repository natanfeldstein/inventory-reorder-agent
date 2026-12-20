"""T10.3: request budget M̄·R against each provider's daily limit (PG §7, session 5 part c)."""

import pytest

from eval.budget import LIMITS, days_needed, mean_requests, plan, split_ids


def test_mean_requests_counts_every_run_including_failed_ones():
    rows = [{"llm_requests": 3}, {"llm_requests": 2}, {"llm_requests": 4, "error": "x"}]
    assert mean_requests(rows) == pytest.approx(3.0)
    with pytest.raises(ValueError):
        mean_requests([])


def test_days_needed_keeps_a_reserve():
    assert days_needed(90, 500) == 1
    assert days_needed(102, 100) == 2  # over the limit: split
    assert days_needed(80, 100) == 1  # exactly 80% of the limit fits
    assert days_needed(81, 100) == 2
    assert days_needed(0, 100) == 0


def test_split_keeps_order_and_covers_every_id_once():
    ids = [f"Q{i:02d}" for i in range(32)]
    parts = split_ids(ids, 3)
    assert [len(p) for p in parts] == [11, 11, 10]
    assert [i for p in parts for i in p] == ids
    assert split_ids(ids, 1) == [ids]


def test_plan_uses_requests_and_tokens():
    p = plan(m_bar=3.2, runs=32, rpd=100, tokens_per_run=4500, tpd=200_000)
    assert p["requests"] == 103  # ceil(3.2 * 32 = 102.4)
    assert p["tokens"] == 144_000
    assert p["days"] == 2  # 103 > 80 requests a day
    p = plan(m_bar=2.8, runs=32, rpd=500)
    assert (p["requests"], p["days"], p["tokens"]) == (90, 1, None)


def test_limits_have_a_source_and_a_date():
    for key, lim in LIMITS.items():
        assert lim["rpd"] > 0 and lim["checked"] and lim["source"], key
