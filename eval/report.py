"""T10.5: evaluation report from the saved results files (spec §8; PG §7).

Reads every eval/results/<model>_<timestamp>.jsonl of the models in config/models.json
(a split run, such as Groq part 1/2 and 2/2, is joined), and writes:
  - eval/results/report.md: c/R and Wilson 95% per model, overall and per question type,
    the reading of the interval overlap, and the failure analysis;
  - eval/results/comparison.png: P_succ per model with the Wilson interval as error bar.
Nothing is dropped: a failed run counts as a failure, and the same question twice for one
model is an error, because keeping only one of the two would hide a run.

Usage:  python eval/report.py [--results DIR] [--chosen MODEL_KEY]
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from eval.checks import classify_failure, is_correct  # noqa: E402
from eval.references import load_questions  # noqa: E402
from eval.stats import overlaps, wilson  # noqa: E402
from src.config import load_models  # noqa: E402

RESULTS_DIR = ROOT / "eval" / "results"
TYPES = ["regular", "edge", "no_answer"]
# Chosen in stage 6 (specs/model-selection.md §6, weighted table: 4.30 vs 3.90).
CHOSEN = "gemini-flash-lite"
FAILURE_TYPES = ["no_tool_call", "wrong_tool", "wrong_arguments", "fabricated_answer", "run_error"]

# Chart colors: categorical slots 1-2, ink and chrome of the dataviz reference palette.
SERIES = ["#257de0", "#f47230"]
INK, INK_2, GRID, AXIS = "#191919", "#666666", "#e7e7e7", "#c2c2c2"


def find_result_files(results_dir: Path, model_keys: list[str]) -> dict[str, list[Path]]:
    """Eval results files per model key, oldest first. Other files are left out."""
    found = {}
    for key in model_keys:
        pattern = re.compile(rf"^{re.escape(key)}_\d{{8}}_\d{{6}}\.jsonl$")
        paths = sorted(p for p in Path(results_dir).iterdir() if pattern.match(p.name))
        if paths:
            found[key] = paths
    return found


def load_rows(paths: list[Path]) -> list[dict]:
    """All rows of the files, in order. A question twice for one model is an error."""
    rows, seen = [], set()
    for path in paths:
        for line in Path(path).read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            key = (r["model"], r["id"])
            if key in seen:
                raise ValueError(f"{r['model']} {r['id']} appears twice (in {Path(path).name})")
            seen.add(key)
            rows.append(r)
    return rows


def rescore(rows: list[dict]) -> list[dict]:
    """The rows scored again from the saved answers with the current eval/checks.py.

    No model is called and the results files are not changed. Rows saved without a
    reference cannot be scored again and keep their saved result.
    """
    questions, out = {q["id"]: q for q in load_questions()}, []
    for r in rows:
        if "reference" in r:
            ok, why = is_correct(r, r["reference"])
            failure = None if ok else classify_failure(r, questions[r["id"]])
            r = {**r, "success": ok, "reason": why, "failure": failure}
        out.append(r)
    return out


def _count(rows: list[dict]) -> dict:
    c, n = sum(bool(r["success"]) for r in rows), len(rows)
    low, high = wilson(c, n)
    return {"c": c, "R": n, "low": low, "high": high}


def summarize(rows: list[dict], set_size: int) -> dict[str, dict]:
    """Per model: c, R, Wilson interval, complete (R == set size), and the same per type."""
    out = {}
    for model in dict.fromkeys(r["model"] for r in rows):
        mine = [r for r in rows if r["model"] == model]
        s = _count(mine)
        s["complete"] = s["R"] == set_size
        s["by_type"] = {
            t: _count([r for r in mine if r["type"] == t])
            for t in TYPES
            if any(r["type"] == t for r in mine)
        }
        out[model] = s
    return out


def failures(rows: list[dict], model: str) -> dict:
    """Failure types counted, and every failed run of the model with its reason."""
    failed = [r for r in rows if r["model"] == model and not r["success"]]
    counts = Counter(r["failure"] for r in failed)
    return {
        "counts": dict(counts.most_common()),
        "runs": [{"id": r["id"], "failure": r["failure"], "reason": r["reason"]} for r in failed],
    }


def _ci(s: dict) -> str:
    return f"[{s['low']:.2f}, {s['high']:.2f}]"


def interpret(summary: dict[str, dict]) -> str:
    """How to read the Wilson intervals (PG §7). Never says "no difference"."""
    partial = [m for m, s in summary.items() if not s["complete"]]
    if partial:
        return (
            f"Run incomplete for {', '.join(partial)}: the comparison is read only when every "
            "model has answered the whole set."
        )
    (a, sa), (b, sb) = list(summary.items())[:2]
    if overlaps((sa["low"], sa["high"]), (sb["low"], sb["high"])):
        return (
            f"The Wilson intervals overlap ({a} {_ci(sa)}, {b} {_ci(sb)}): with R = {sa['R']} "
            "questions this set cannot show that one model is better. The choice is made by "
            "the other criteria in the selection table."
        )
    best, worst = (a, b) if sa["c"] / sa["R"] > sb["c"] / sb["R"] else (b, a)
    return (
        f"The Wilson intervals do not overlap ({a} {_ci(sa)}, {b} {_ci(sb)}): {best} is "
        f"clearly better than {worst} on this set."
    )


def render_markdown(summary: dict[str, dict], fails: dict[str, dict], chosen: str) -> str:
    lines = ["# Evaluation report", "", "## Comparison (c/R, Wilson 95%, z* = 1.96)", ""]
    lines += ["| Model | c/R | Wilson 95% | complete |", "|---|---|---|---|"]
    for m, s in summary.items():
        done = "yes" if s["complete"] else "no"
        lines.append(f"| {m} | {s['c']}/{s['R']} | {_ci(s)} | {done} |")
    lines += ["", "## By question type", "", "| Model | Type | c/R | Wilson 95% |"]
    lines.append("|---|---|---|---|")
    for m, s in summary.items():
        for t, st in s["by_type"].items():
            lines.append(f"| {m} | {t} | {st['c']}/{st['R']} | {_ci(st)} |")
    lines += ["", "## Reading", "", interpret(summary) if len(summary) > 1 else "", ""]
    lines += ["## Failure analysis", ""]
    for m in sorted(fails, key=lambda k: k != chosen):
        f = fails[m]
        tag = " (chosen model)" if m == chosen else ""
        lines += [f"### {m}{tag}", ""]
        if not f["runs"]:
            lines += ["No failed runs.", ""]
            continue
        counts = ", ".join(f"{k}: {v}" for k, v in f["counts"].items())
        lines += [f"Counts: {counts}", "", "| Question | Failure | Reason |", "|---|---|---|"]
        lines += [f"| {r['id']} | {r['failure']} | {r['reason']} |" for r in f["runs"]]
        lines.append("")
    return "\n".join(lines)


def plot_comparison(summary: dict[str, dict], path: Path) -> None:
    """P_succ per model as a dot, with the Wilson interval as an error bar."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    models = list(summary)
    fig, ax = plt.subplots(figsize=(7, 1.2 + 0.7 * len(models)), dpi=150)
    for i, m in enumerate(models):
        s, y = summary[m], len(models) - 1 - i
        p, color = s["c"] / s["R"], SERIES[i % len(SERIES)]
        ax.plot([s["low"], s["high"]], [y, y], color=color, linewidth=2, solid_capstyle="round")
        for x in (s["low"], s["high"]):
            ax.plot([x, x], [y - 0.12, y + 0.12], color=color, linewidth=2)
        ax.plot(p, y, "o", markersize=8, color=color, markeredgecolor="white", markeredgewidth=2)
        note = "" if s["complete"] else "  (partial)"
        label = f"{s['c']}/{s['R']}  {_ci(s)}{note}"
        ax.annotate(
            label,
            (p, y),
            xytext=(0, 10),
            textcoords="offset points",
            ha="center",
            fontsize=8,
            color=INK,
        )
    ax.set_yticks(range(len(models)), list(reversed(models)), color=INK, fontsize=9)
    ax.set_xlim(0, 1)
    ax.set_ylim(-0.6, len(models) - 0.3)
    ax.set_xlabel("P_succ (c/R) with Wilson 95% interval", color=INK_2, fontsize=9)
    ax.tick_params(axis="x", colors=INK_2, labelsize=8)
    ax.tick_params(axis="y", length=0)
    ax.grid(axis="x", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(AXIS)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--results", default=str(RESULTS_DIR), help="results folder")
    parser.add_argument("--chosen", default=CHOSEN, help="model key for the failure analysis")
    args = parser.parse_args(argv)

    results = Path(args.results)
    files = find_result_files(results, [m.key for m in load_models()])
    rows = rescore(load_rows([p for paths in files.values() for p in paths]))
    summary = summarize(rows, set_size=len(load_questions()))
    fails = {m: failures(rows, m) for m in summary}
    md = render_markdown(summary, fails, args.chosen)
    (results / "report.md").write_text(md, encoding="utf-8")
    plot_comparison(summary, results / "comparison.png")
    for m, s in summary.items():
        note = "" if s["complete"] else " (incomplete)"
        print(f"{m}: c/R = {s['c']}/{s['R']}, Wilson 95% {_ci(s)}{note}")
    print(f"report: {results / 'report.md'}")


if __name__ == "__main__":
    main()
