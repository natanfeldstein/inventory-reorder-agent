"""T10.4: run the evaluation set on one model (spec §8; PG §7).

Every question runs in a new conversation with the same system prompt, tools and data; only
the model changes. Every draft request is cancelled, as in spec §8 rule (d). The data is a
copy of data/ in a temporary folder, so the repo's files are never touched, and the
references are computed on that same copy. Failed runs are written like any other run.

Usage:  python eval/run_eval.py --model KEY [--part 1/2] [--qid R01 E03 ...] [--pace SECONDS]
Output: eval/results/<model>_<timestamp>.jsonl (one line per question).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from openai import OpenAI  # noqa: E402

from eval.budget import split_ids  # noqa: E402
from eval.checks import classify_failure, is_correct  # noqa: E402
from eval.references import load_questions, reference  # noqa: E402
from eval.run_t73 import DEFAULT_PACE, MAX_DECISIONS, PacedClient  # noqa: E402
from eval.stats import wilson  # noqa: E402
from src.agent import resume_after_decision, run_agent  # noqa: E402
from src.config import get_api_key, load_dotenv, load_models  # noqa: E402
from src.data import DATA_DIR  # noqa: E402

SERVICE_LEVEL = 0.95


class TokenCounter:
    """Passes requests through and adds up the tokens the provider reports in `usage`."""

    def __init__(self, client):
        self._client, self.tokens = client, None
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        response = self._client.chat.completions.create(**kwargs)
        usage = getattr(response, "usage", None)
        if usage is not None and getattr(usage, "total_tokens", None) is not None:
            self.tokens = (self.tokens or 0) + usage.total_tokens
        return response


def select_questions(
    questions: list[dict], qids: list[str] | None = None, part: str | None = None
) -> list[dict]:
    """All questions, the given ids (in set order), or part k of n (e.g. "1/2")."""
    if qids:
        unknown = set(qids) - {q["id"] for q in questions}
        if unknown:
            raise ValueError(f"unknown question ids: {sorted(unknown)}")
        questions = [q for q in questions if q["id"] in qids]
    if part:
        try:
            k, n = (int(x) for x in part.split("/"))
        except ValueError as exc:
            raise ValueError(f"part must look like 1/2, got {part!r}") from exc
        if not 1 <= k <= n:
            raise ValueError(f"part {part} is out of range")
        ids = split_ids([q["id"] for q in questions], n)[k - 1]
        questions = [q for q in questions if q["id"] in ids]
    return questions


def _hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else "missing"


def run_question(client, model_key: str, question: dict, data_dir: Path) -> dict:
    """One run in a new conversation. Cancels every draft; scores the final answer."""
    purchases = Path(data_dir) / "purchase_requests.csv"
    before = _hash(purchases)
    counter = TokenCounter(client)
    start = time.perf_counter()
    result = run_agent(
        [{"role": "user", "content": question["question"]}],
        model_key,
        SERVICE_LEVEL,
        counter,
        data_dir=data_dir,
    )
    cancelled = 0
    while result["pending_action"] and cancelled < MAX_DECISIONS:
        cancelled += 1
        result = resume_after_decision(result["state"], approved=False, llm_client=counter)
    error = result["error"] or ("still_pending" if result["pending_action"] else None)
    run = {
        "question": question["question"],
        "answer": result["answer"],
        "steps": result["steps"],
        "error": error,
        "file_written": _hash(purchases) != before,
    }
    ref = reference(question, data_dir)
    ok, why = is_correct(run, ref)
    return {
        "id": question["id"],
        "type": question["type"],
        "model": model_key,
        "question": question["question"],
        "success": ok,
        "reason": why,
        "failure": None if ok else classify_failure(run, question),
        "answer": result["answer"],
        "tools": [s["tool"] for s in result["steps"]],
        "steps": result["steps"],
        "llm_requests": result["llm_requests"],
        "tokens": counter.tokens,
        "drafts_cancelled": cancelled,
        "error": error,
        "error_detail": result["error_detail"],
        "file_written": run["file_written"],
        "reference": ref,
        "seconds": round(time.perf_counter() - start, 1),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", required=True, help="model key from config/models.json")
    parser.add_argument("--qid", nargs="+", help="question ids to run (default: all)")
    parser.add_argument("--part", help="run part k of n of the set, e.g. 1/2")
    parser.add_argument("--pace", type=float, help="seconds between requests")
    args = parser.parse_args()

    questions = select_questions(load_questions(), args.qid, args.part)
    load_dotenv()
    cfg = next((m for m in load_models() if m.key == args.model), None)
    if cfg is None:
        sys.exit(f"unknown model: {args.model}")
    key = get_api_key(cfg)
    if not key:
        sys.exit(f"no API key in {cfg.api_key_env}")
    pace = args.pace if args.pace is not None else DEFAULT_PACE.get(cfg.provider, 2.0)
    client = PacedClient(
        OpenAI(base_url=cfg.base_url, api_key=key, timeout=60, max_retries=0), pace
    )

    out = ROOT / "eval" / "results" / f"{cfg.key}_{datetime.now():%Y%m%d_%H%M%S}.jsonl"
    passed = 0
    with tempfile.TemporaryDirectory() as tmp, out.open("w", encoding="utf-8") as f:
        data_dir = Path(tmp) / "data"
        shutil.copytree(DATA_DIR, data_dir, ignore=shutil.ignore_patterns("*.py", "__*"))
        for q in questions:
            row = run_question(client, cfg.key, q, data_dir)
            row["pace_seconds"] = pace
            row["time"] = datetime.now().isoformat(timespec="seconds")
            f.write(json.dumps(row) + "\n")
            f.flush()
            passed += row["success"]
            status = "PASS" if row["success"] else f"FAIL {row['failure']}"
            print(f"{cfg.key} {q['id']}: {status} M={row['llm_requests']} {row['reason']}")
    low, high = wilson(passed, len(questions))
    print(f"{cfg.key}: c/R = {passed}/{len(questions)}, Wilson 95% [{low:.2f}, {high:.2f}]")
    print(f"results: {out}")


if __name__ == "__main__":
    main()
