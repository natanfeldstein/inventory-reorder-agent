"""T10.3: request budget for the evaluation (PG §7, session 5 part c; spec §8).

Each model needs about M̄·R requests, where M̄ is the mean of `llm_requests` per run
(measured in code) and R is the number of runs. This is checked against the provider's
daily limit N_day. A 20% reserve is kept for retries after 429 and for reruns.

Usage:  python eval/budget.py RESULTS.jsonl [...]   (prints the plan per model)
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from eval.references import load_questions  # noqa: E402

RESERVE = 0.2

# Daily limits of the free tiers. Re-read before every evaluation day.
LIMITS = {
    "gemini-flash-lite": {
        "rpd": 500,
        "tpd": None,
        "checked": "2026-12-16",
        "source": "Google does not publish free-tier numbers (ai.google.dev/gemini-api/docs/"
        "rate-limits points to the AI Studio rate-limit page); 500 RPD from the 2026-12-07 "
        "card (third-party readings). Confirm on aistudio.google.com/rate-limit.",
    },
    "groq-gpt-oss-120b": {
        "rpd": 100,
        "tpd": 200_000,
        "checked": "2026-12-16",
        "source": "console.groq.com/docs/rate-limits lists 10 RPM, 100 RPD, 8K TPM, 200K TPD; "
        "a third-party copy from 2026-11-06 lists 30 RPM, 1K RPD. The lower number is used. "
        "Confirm on console.groq.com/settings/limits.",
    },
}


def mean_requests(rows: list[dict]) -> float:
    """M̄ over every run, failed runs included (they used requests too)."""
    if not rows:
        raise ValueError("no runs")
    return sum(r["llm_requests"] for r in rows) / len(rows)


def days_needed(total: float, per_day: float, reserve: float = RESERVE) -> int:
    """Days needed so that no day uses more than (1 - reserve) of the daily limit."""
    if total <= 0:
        return 0
    return math.ceil(round(total / (per_day * (1 - reserve)), 9))


def split_ids(ids: list[str], parts: int) -> list[list[str]]:
    """Split the question ids into `parts` runs of almost equal size, keeping the order."""
    size, extra = divmod(len(ids), parts)
    out, start = [], 0
    for i in range(parts):
        end = start + size + (1 if i < extra else 0)
        out.append(ids[start:end])
        start = end
    return out


def plan(
    m_bar: float,
    runs: int,
    rpd: int,
    tokens_per_run: float | None = None,
    tpd: int | None = None,
) -> dict:
    """Requests, tokens and days for one model."""
    requests = math.ceil(round(m_bar * runs, 9))
    tokens = None if tokens_per_run is None else math.ceil(tokens_per_run * runs)
    days = days_needed(requests, rpd)
    if tokens is not None and tpd:
        days = max(days, days_needed(tokens, tpd))
    return {"requests": requests, "tokens": tokens, "days": days}


def main(paths: list[str]) -> None:
    rows = [json.loads(line) for p in paths for line in Path(p).read_text().splitlines() if line]
    runs = len(load_questions())
    for key, lim in LIMITS.items():
        mine = [r for r in rows if r.get("model") == key]
        if not mine:
            continue
        p = plan(mean_requests(mine), runs, lim["rpd"])
        print(f"{key}: M̄ = {mean_requests(mine):.2f} from {len(mine)} runs; R = {runs}; ", end="")
        print(f"~{p['requests']} requests vs {lim['rpd']} RPD -> {p['days']} day(s)")


if __name__ == "__main__":
    main(sys.argv[1:])
