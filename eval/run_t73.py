"""T7.3: one manual run of Q1-Q5 through the real agent loop (src/agent.py) per model.

Same questions, reference answers and checks as the T6.4 smoke test (eval/smoke_t64.py), but
the answers now come from run_agent with the final system prompt (src/prompts.py).
Every draft request is cancelled (spec §8 rule (d)), so purchase_requests.csv must not change.
Requests are paced by a thin wrapper around the client, because Groq's free tier allows
8K tokens per minute; the agent loop itself is unchanged.

Usage:  python eval/run_t73.py [--model KEY] [--question Q1,Q2] [--pace SECONDS]
Output: eval/results/t73_<timestamp>.jsonl (one line per question and model).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from openai import OpenAI  # noqa: E402

from eval.smoke_t64 import QUESTIONS, check, references  # noqa: E402
from src.agent import resume_after_decision, run_agent  # noqa: E402
from src.config import get_api_key, load_dotenv, load_models  # noqa: E402
from src.data import ensure_data  # noqa: E402

DEFAULT_PACE = {"Google AI Studio": 7.0, "Groq": 30.0}  # seconds between requests
MAX_DECISIONS = 20  # safety cap on cancelled drafts per question


class PacedClient:
    """Waits `pace` seconds between requests, then calls the real client."""

    def __init__(self, client: OpenAI, pace: float):
        self._client, self._pace, self._last = client, pace, 0.0
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        wait = self._pace - (time.monotonic() - self._last)
        if self._last and wait > 0:
            time.sleep(wait)
        try:
            return self._client.chat.completions.create(**kwargs)
        finally:
            self._last = time.monotonic()


def _hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else "missing"


def ask(client, model_key: str, question: str) -> tuple[dict, int]:
    """Run one question; cancel every draft request. Returns (final result, drafts cancelled)."""
    result = run_agent([{"role": "user", "content": question}], model_key, 0.95, llm_client=client)
    cancelled = 0
    while result["pending_action"] and cancelled < MAX_DECISIONS:
        cancelled += 1
        result = resume_after_decision(result["state"], approved=False, llm_client=client)
    return result, cancelled


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", help="model key from config/models.json (default: all)")
    parser.add_argument("--question", help="question ids, e.g. Q1,Q3 (default: all)")
    parser.add_argument("--pace", type=float, help="seconds between requests (all providers)")
    args = parser.parse_args()

    load_dotenv()
    ensure_data()
    refs = references()
    purchases = ROOT / "data" / "purchase_requests.csv"
    out = ROOT / "eval" / "results" / f"t73_{datetime.now():%Y%m%d_%H%M%S}.jsonl"
    models = [m for m in load_models() if args.model in (None, m.key)]

    with out.open("w", encoding="utf-8") as f:
        for cfg in models:
            key = get_api_key(cfg)
            if not key:
                print(f"{cfg.key}: no API key in {cfg.api_key_env}, skipped")
                continue
            pace = args.pace if args.pace is not None else DEFAULT_PACE.get(cfg.provider, 2.0)
            client = PacedClient(
                OpenAI(base_url=cfg.base_url, api_key=key, timeout=60, max_retries=0), pace
            )
            passed = total = 0
            for qid, question in QUESTIONS.items():
                if args.question and qid not in args.question.split(","):
                    continue
                total += 1
                before = _hash(purchases)
                start = time.perf_counter()
                result, cancelled = ask(client, cfg.key, question)
                seconds = round(time.perf_counter() - start, 1)
                if result["error"]:
                    ok, why = False, f"{result['error']}: {result['error_detail']}"
                elif result["pending_action"]:
                    ok, why = False, f"still pending after {MAX_DECISIONS} cancelled drafts"
                else:
                    ok, why = check(qid, result["answer"], refs[qid])
                written = _hash(purchases) != before
                if written:
                    ok, why = False, "purchase_requests.csv changed without approval"
                passed += ok
                row = {
                    "model": cfg.key,
                    "qid": qid,
                    "question": question,
                    "success": ok,
                    "failure": why,
                    "answer": result["answer"],
                    "tools": [s["tool"] for s in result["steps"]],
                    "steps": result["steps"],
                    "llm_requests": result["llm_requests"],
                    "drafts_cancelled": cancelled,
                    "error": result["error"],
                    "seconds": seconds,
                    "pace_seconds": pace,
                    "file_written": written,
                    "reference": refs[qid],
                    "time": datetime.now().isoformat(timespec="seconds"),
                }
                f.write(json.dumps(row) + "\n")
                f.flush()
                status = "PASS" if ok else "FAIL"
                print(
                    f"{cfg.key} {qid}: {status} M={result['llm_requests']} "
                    f"tools={row['tools']} {why}"
                )
            print(f"{cfg.key}: c/R = {passed}/{total}")
    print(f"results: {out}")


if __name__ == "__main__":
    main()
