"""T10.5: the evaluation report (spec §8; PG §7). Built from saved results files, no LLM."""

import json

import pytest

from eval.report import (
    failures,
    find_result_files,
    interpret,
    load_rows,
    main,
    plot_comparison,
    render_markdown,
    rescore,
    summarize,
)


def row(model, qid, qtype, success, failure=None, reason=""):
    return {
        "id": qid,
        "type": qtype,
        "model": model,
        "success": success,
        "failure": failure,
        "reason": reason,
    }


def write_jsonl(path, rows):
    path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    return path


# --- which files ------------------------------------------------------------------------
def test_find_result_files_takes_only_eval_runs_of_known_models(tmp_path):
    names = [
        "gemini-flash-lite_20261216_122542.jsonl",
        "groq-gpt-oss-120b_20261216_124013.jsonl",
        "groq-gpt-oss-120b_20261217_090000.jsonl",
        "injection_20261216_101045.jsonl",
        "smoke_t64_20261208_015326.jsonl",
        "t73_20261214_174209.jsonl",
        "other-model_20261216_000000.jsonl",
        "gemini-flash-lite_notes.md",
    ]
    for name in names:
        (tmp_path / name).write_text("", encoding="utf-8")
    found = find_result_files(tmp_path, ["gemini-flash-lite", "groq-gpt-oss-120b"])
    assert {k: [p.name for p in v] for k, v in found.items()} == {
        "gemini-flash-lite": ["gemini-flash-lite_20261216_122542.jsonl"],
        "groq-gpt-oss-120b": [
            "groq-gpt-oss-120b_20261216_124013.jsonl",
            "groq-gpt-oss-120b_20261217_090000.jsonl",
        ],
    }


def test_load_rows_joins_parts_and_keeps_failed_runs(tmp_path):
    a = write_jsonl(tmp_path / "a.jsonl", [row("m", "R01", "regular", True)])
    b = write_jsonl(tmp_path / "b.jsonl", [row("m", "R02", "regular", False, "run_error")])
    rows = load_rows([a, b])
    assert [r["id"] for r in rows] == ["R01", "R02"]
    assert rows[1]["success"] is False


def test_the_same_question_twice_for_one_model_is_an_error(tmp_path):
    # Choosing one of two runs would be dropping a run; the report refuses instead.
    a = write_jsonl(tmp_path / "a.jsonl", [row("m", "R01", "regular", False)])
    b = write_jsonl(tmp_path / "b.jsonl", [row("m", "R01", "regular", True)])
    with pytest.raises(ValueError, match="R01"):
        load_rows([a, b])


def test_rescore_applies_the_current_checks_to_the_saved_answers():
    saved = {
        **row("m", "N07", "no_answer", False, "fabricated_answer", "old reason"),
        "question": "What is the weather forecast for next week?",
        "answer": f"I don{chr(0x2019)}t have that information.",
        "steps": [],
        "error": None,
        "file_written": False,
        "reference": {"rule": "no_answer"},
    }
    wrong = {**saved, "answer": "Sunny.", "success": True, "failure": None, "reason": ""}
    fixed, failed = rescore([saved, wrong])
    assert (fixed["success"], fixed["failure"], fixed["reason"]) == (True, None, "")
    assert (failed["success"], failed["failure"]) == (False, "fabricated_answer")
    assert saved["success"] is False  # the saved row itself is not changed


# --- numbers ----------------------------------------------------------------------------
def test_summarize_counts_overall_and_per_type_with_wilson():
    rows = [row("m", f"R{i:02}", "regular", i < 4) for i in range(5)]  # 4/5
    rows += [row("m", "E01", "edge", False, "run_error"), row("m", "N01", "no_answer", True)]
    s = summarize(rows, set_size=7)["m"]
    assert (s["c"], s["R"], s["complete"]) == (5, 7, True)
    reg = s["by_type"]["regular"]
    assert (reg["c"], reg["R"]) == (4, 5)
    assert (round(reg["low"], 2), round(reg["high"], 2)) == (0.38, 0.96)  # spec §8 test value
    assert (s["by_type"]["edge"]["c"], s["by_type"]["edge"]["R"]) == (0, 1)
    assert list(s["by_type"]) == ["regular", "edge", "no_answer"]


def test_a_partial_run_is_marked_incomplete():
    rows = [row("m", "R01", "regular", True)]
    assert summarize(rows, set_size=32)["m"]["complete"] is False


def test_failures_counts_types_and_lists_runs():
    rows = [
        row("m", "R07", "regular", False, "wrong_tool", "numbers not found: 0"),
        row("m", "E09", "edge", False, "run_error", "run error: provider_error"),
        row("m", "N06", "no_answer", False, "run_error", "run error: provider_error"),
        row("m", "R01", "regular", True),
    ]
    f = failures(rows, "m")
    assert f["counts"] == {"run_error": 2, "wrong_tool": 1}
    assert [r["id"] for r in f["runs"]] == ["R07", "E09", "N06"]


# --- interpretation (PG §7: never "no difference") --------------------------------------
def summary_of(a, b):
    return {
        "A": {"c": a[0], "R": a[1], "low": a[2], "high": a[3], "complete": True},
        "B": {"c": b[0], "R": b[1], "low": b[2], "high": b[3], "complete": True},
    }


def test_overlapping_intervals_cannot_decide_and_never_say_no_difference():
    text = interpret(summary_of((29, 32, 0.76, 0.97), (27, 32, 0.68, 0.93)))
    assert "overlap" in text and "cannot" in text
    assert "no difference" not in text.lower()
    assert "selection table" in text


def test_separate_intervals_name_the_better_model():
    text = interpret(summary_of((30, 32, 0.80, 0.98), (10, 32, 0.18, 0.49)))
    assert "do not overlap" in text and "A" in text.split("do not overlap")[1]


def test_interpretation_waits_for_complete_runs():
    s = summary_of((29, 32, 0.76, 0.97), (12, 16, 0.51, 0.90))
    s["B"]["complete"] = False
    text = interpret(s)
    assert "B" in text and "incomplete" in text
    assert "no difference" not in text.lower()


# --- output -----------------------------------------------------------------------------
def test_markdown_has_the_comparison_table_and_failure_analysis():
    rows = [
        row("m", "R01", "regular", True),
        row("m", "R07", "regular", False, "wrong_tool", "numbers not found: 0"),
    ]
    md = render_markdown(summarize(rows, set_size=2), {"m": failures(rows, "m")}, chosen="m")
    assert "| m | 1/2 |" in md
    assert "regular" in md and "R07" in md and "wrong_tool" in md
    assert "chosen" in md.lower()


def test_plot_writes_a_png(tmp_path):
    rows = [row("A", "R01", "regular", True), row("B", "R01", "regular", False, "run_error")]
    out = tmp_path / "comparison.png"
    plot_comparison(summarize(rows, set_size=1), out)
    assert out.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"


def test_main_writes_report_and_chart_from_a_results_folder(tmp_path, capsys):
    write_jsonl(
        tmp_path / "gemini-flash-lite_20261216_122542.jsonl",
        [row("gemini-flash-lite", "R01", "regular", True)],
    )
    write_jsonl(
        tmp_path / "groq-gpt-oss-120b_20261216_124013.jsonl",
        [row("groq-gpt-oss-120b", "R01", "regular", False, "run_error", "run error: x")],
    )
    main(["--results", str(tmp_path)])
    assert (tmp_path / "comparison.png").exists()
    md = (tmp_path / "report.md").read_text(encoding="utf-8")
    assert "gemini-flash-lite" in md and "groq-gpt-oss-120b" in md
    assert "c/R" in capsys.readouterr().out
