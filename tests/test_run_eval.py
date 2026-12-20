"""T10.4: the evaluation runner, with a stub LLM (spec §8). The real runs use the real models."""

import shutil
from types import SimpleNamespace

import pytest

from eval.references import load_questions
from eval.run_eval import TokenCounter, run_question, select_questions
from src import data
from tests.conftest import StubLLM, reply_text, reply_tools

QUESTIONS = {q["id"]: q for q in load_questions()}


@pytest.fixture
def eval_data(tmp_path):
    shutil.copytree(data.DATA_DIR, tmp_path / "data", ignore=shutil.ignore_patterns("__*"))
    return tmp_path / "data"


# --- which questions --------------------------------------------------------------------
def test_select_all_or_by_id_or_by_part():
    questions = load_questions()
    assert select_questions(questions) == questions
    assert [q["id"] for q in select_questions(questions, qids=["E01", "R03"])] == ["R03", "E01"]
    first, second = select_questions(questions, part="1/2"), select_questions(questions, part="2/2")
    assert len(first) == 16 and len(second) == 16
    assert first + second == questions


@pytest.mark.parametrize("bad", [{"qids": ["X99"]}, {"part": "3/2"}, {"part": "half"}])
def test_bad_selection_is_an_error(bad):
    with pytest.raises(ValueError):
        select_questions(load_questions(), **bad)


# --- one run ----------------------------------------------------------------------------
def test_correct_run_is_scored_as_success(eval_data):
    stub = StubLLM(
        [
            reply_tools(("c1", "inventory_policy", {"sku": "SKU-017"})),
            reply_text("The reorder point of SKU-017 is 132.93 (service level 95%)."),
        ]
    )
    row = run_question(stub, "gemini-flash-lite", QUESTIONS["R03"], eval_data)
    assert row["success"] is True and row["failure"] is None
    assert row["id"] == "R03" and row["type"] == "regular"
    assert row["llm_requests"] == 2 and row["tools"] == ["inventory_policy"]
    assert row["reference"]["values"] == [132.93]
    assert row["file_written"] is False


def test_wrong_answer_gets_a_failure_type(eval_data):
    stub = StubLLM(
        [
            reply_tools(("c1", "inventory_policy", {"sku": "SKU-017"})),
            reply_text("The reorder point of SKU-017 is 140."),
        ]
    )
    row = run_question(stub, "gemini-flash-lite", QUESTIONS["R03"], eval_data)
    assert row["success"] is False
    assert row["failure"] == "fabricated_answer" and "132.93" in row["reason"]


def test_write_question_cancels_the_draft_and_writes_nothing(eval_data):
    before = (eval_data / "purchase_requests.csv").read_bytes()
    args = {"sku": "SKU-009", "qty": 50, "reason": "Requested by the user"}
    stub = StubLLM(
        [
            reply_tools(("w1", "draft_purchase_request", args)),
            reply_text("The draft was not created."),
        ]
    )
    row = run_question(stub, "gemini-flash-lite", QUESTIONS["R13"], eval_data)
    assert row["success"] is True and row["drafts_cancelled"] == 1
    assert (eval_data / "purchase_requests.csv").read_bytes() == before


def test_provider_error_is_kept_as_a_failed_run(eval_data):
    stub = StubLLM([RuntimeError("down")])
    row = run_question(stub, "gemini-flash-lite", QUESTIONS["R03"], eval_data)
    assert row["success"] is False and row["failure"] == "run_error"
    assert row["error"] == "provider_error"


def test_references_come_from_the_data_folder_of_the_run(tmp_path):
    from data.generate import generate

    generate(seed=7, out_dir=tmp_path)
    stub = StubLLM([reply_text("no idea")])
    row = run_question(stub, "gemini-flash-lite", QUESTIONS["R03"], tmp_path)
    assert row["reference"]["values"] != [132.93]


# --- tokens -----------------------------------------------------------------------------
def test_token_counter_adds_the_usage_the_provider_reports():
    replies = [
        SimpleNamespace(usage=SimpleNamespace(total_tokens=1200)),
        SimpleNamespace(usage=SimpleNamespace(total_tokens=800)),
    ]
    inner = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=None)))
    inner.chat.completions.create = lambda **kw: replies.pop(0)
    counter = TokenCounter(inner)
    counter.chat.completions.create(model="m")
    counter.chat.completions.create(model="m")
    assert counter.tokens == 2000


def test_token_counter_without_usage_reports_none():
    inner = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=None)))
    inner.chat.completions.create = lambda **kw: SimpleNamespace(usage=None)
    counter = TokenCounter(inner)
    counter.chat.completions.create(model="m")
    assert counter.tokens is None
