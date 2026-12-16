# Diff review with the 5 questions (T9.4)

CLAUDE.md asks for a self-review of every diff written with AI, with 5 questions:

1. Which files changed, and were they requested?
2. Did existing behavior change?
3. Was any test removed, skipped or weakened?
4. Were constants or secrets added?
5. Are edge cases handled?

This file records the answers for the PRs from stage 7 to stage 9 (2026-12-14 to 2026-12-15).
Each review compared the branch with the branch below it in the stack. The real mistakes
found are in `specs/ai-work-log.md`. They are the material for report part 5.

| PR | 1. Files changed (requested?) | 2. Behavior change | 3. Tests removed / skipped / weakened | 4. Constants / secrets | 5. Edge cases |
|---|---|---|---|---|---|
| #11 agent loop (T7.1–T7.3) | `src/agent.py`, `src/prompts.py`, `eval/run_t73.py`, `tests/conftest.py`, agent/prompt/registry tests, spec §6 note, status. All in T7. `src/tools/registry.py` also changed (`code_args`), which T7 did not name, but the sidebar level (U11) needs it. | Registry: new optional `code_args`; old calls work the same (the existing registry tests were not changed and still pass). | None removed or skipped. | `MAX_STEPS = 8`, `RETRY_WAITS = (2, 4)`, `TIMEOUT_SECONDS = 60` from spec §6. No keys: keys come from `.env` / Secrets only, and `test_no_secret_values_in_committed_config` still passes. | 429 twice, provider error, timeout, broken JSON arguments, unknown tool, step limit, resume without a pending action. **Missed:** the write ran before the client check on resume (found in T9.1, see below). |
| #12 chat (T8.1) | `app.py`, `src/ui.py`, `tests/test_app_chat.py`. All in T8.1. | New file only. | None. | `EXAMPLE_QUESTIONS`, `UNEXPECTED_ERROR`, default level 0.95 (spec §2). | Error codes, unexpected exception, a failed turn kept out of the history, missing key shows the variable name. |
| #13 steps (T8.2) | `app.py`, `src/ui.py`, new tests, status. Requested. | The history sent to the model now drops the UI-only `steps` key (test added). | None. | None. | Empty list, error result, no steps. |
| #14 approval card (T8.3) | `app.py`, new test file, status, task plan (T10.6, approved by Natan). Requested. | The temporary T8.1 info note was replaced by the card. | None. | None. | Cancel writes nothing (file compared byte for byte), two drafts in one reply, an error after the decision. |
| #15 sidebar (T8.4) | `app.py`, `src/ui.py`, new tests, status, AI work log. Requested. | "New chat" now reruns the page. | None removed. The sidebar tests were changed in the self-review to expect the model key instead of the label. That is stricter, not weaker. | `DEFAULT_SERVICE_LEVEL` moved from `app.py` to `src/ui.py`. | **Found in review:** models with the same label would hide each other. Fixed (work log). |
| #16 order table (T8.5) | `app.py`, `src/ui.py`, new tests, status. `tests/test_app_chat.py` changed. | The order table is always on the page. | 3 T8.2 assertions changed from "every table on the page" to "tables under answers" (`_step_tables`), because the new order table is also a table. Same checks, narrower scope; stated in the PR. | `ORDER_COLUMNS`. | Nothing checked, a bad row among good ones, no second write on rerun, the repo's `data/` never written in tests. |
| #17 charts (T8.6) | `app.py`, `src/ui.py`, new tests, status. Requested. | New section only. | None. | `CHART_DAYS = 180` (spec U10). | Item with only 10 days of history, a 200-day history cut to 180. |
| stage 9 (T9.1–T9.4) | `src/agent.py`, `src/tools/purchase.py`, `src/tools/policy.py` (bug fixes), new tests, `eval/run_injection.py`, `eval/__init__.py`, `.gitignore`, this file, work log, status. | 3 fixes: (a) resume builds the client before the write; (b) a damaged `purchase_requests.csv` returns an error and nothing is written; (c) in list mode, an item without a stock row is reported in `errors` instead of being skipped. | None. | None. | **Found in this review:** a local `.coverage` file was committed by mistake while checking coverage. Removed, and `.coverage` / `htmlcov/` added to `.gitignore`. |

## How the T9.1 gaps were found
`pytest --cov=src --cov-branch` (run locally; T10.6 adds it to the project) showed lines that no
test ran. Most were already tested in another way. Three were real behavior with no test, and
writing the tests showed that two of them were bugs (the tests failed first):

- `src/agent.py`: building the client after an approved write (work log, 2026-12-15).
- `src/tools/purchase.py`: a damaged requests file was not detected (work log, 2026-12-15).
- `src/tools/policy.py`: an item without a stock row was silently left out of the reorder
  list. Not wrong by the spec, which says nothing about it, but hiding an item from "what to
  order" is risky, so it is now reported.

Coverage after stage 9: 97% of `src/` (lines + branches), 368 tests.
