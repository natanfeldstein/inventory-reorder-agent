# PROJECT_STATUS

**Project:** Inventory Reorder Agent (Appendix A, idea #6 – inventory management and reorder)
**Current stage:** 10 – Evaluation (2026-12-16): T10.1 done (PR #19), T10.2 done (PR #20), T10.3 done (PR #21), T10.4 runner done (PR on feature/eval-run); real runs in progress. Stage 9 done (PR #18). Stage 8 done (PRs #12–#17)
**Last updated:** 2026-12-16
**Key dates:** submission 2027-01-02 (Sat; plan targets 2027-01-01) · presentation 2027-01-03 · registration in groups xlsx (mandatory, ungraded) – not yet confirmed

## Completed
- Stage 1 (approved 2026-12-07): `requirements-matrix.md`, `course-insights.md`.
- Stage 2 (approved 2026-12-07): `ideas-and-selection.md`; user chose L6.
- Stage 3: `project-definition.md`, `spec.md`, `architecture.md`, `CLAUDE.md`, `task-plan.md`.
  - 4 tools: get_stock, get_demand_stats, inventory_policy, draft_purchase_request (write, approval-gated in code).
  - Decisions D1–D10 (project-definition §9), architecture decisions AD1–AD7 (architecture §9).
  - Oracle values for TDD defined from formulas, not from code.

- Stage 3 approved by user (2026-12-07).
- Stage 4 / T4.4: repo skeleton in `final-project/inventory-reorder-agent/` (.gitignore, .env.example, requirements*.txt pinned from a clean Python 3.11 install, pyproject.toml with ruff+pytest, README, config/models.json (empty), specs/ copies, specs/ai-work-log.md, smoke test).
- GitHub: user connected account `natanfeldstein` (Composio); read access verified (owned repos listed, admin permissions). Repo created 2026-12-07: https://github.com/natanfeldstein/inventory-reorder-agent (public; GitHub auto-created one initial README commit on main). Skeleton pushed to `feature/project-skeleton` in 6 commits (each file's blob SHA verified against local `git hash-object`); PR #1 opened: https://github.com/natanfeldstein/inventory-reorder-agent/pull/1 (22 files).

- Stage 4 closed by user decision (2026-12-07): continue while the user actions below stay open.
- Stage 5 / T5.1 (+ T5.2 pulled in, because the generator needs the tool formulas): `src/tools/formulas.py`, `data/generate.py`, `tests/test_formulas.py`, `tests/test_generate.py`. Tests written first and seen failing (ModuleNotFoundError), then implemented. Branch `feature/data-generator`, PR stacked on PR #1.
  - Generated data (seed 42): 40 items, 180 days ending 2026-11-30, 7,030 demand rows, 12/40 items need reorder at 95% (30%). SKU-012 on_hand 378 ≤ ROP 631.00, position 378+380=758 > ROP (covered), SKU-020 position 98 = floor(ROP 98.96), SKU-038 10 days history, SKU-039 all zero, SKU-031 seasonal.
  - D12: generated CSVs are not committed (`data/*.csv` gitignored); rebuilt by `python data/generate.py`.
- T5.1 approved by user (2026-12-07). PR #2 open (stacked on #1).
- Stage 5 / T5.3: `src/data.py` (normalize_sku, ensure_data – generates missing files, never overwrites; loaders; reference_date; load_stock_history) and `src/tools/stock.py` (`get_stock`). Tests first (`tests/test_get_stock.py`, `tests/test_data.py`, `tests/conftest.py` with a 3-item hand-written fixture), seen failing at import, then implemented. Branch `feature/tool-get-stock`, PR stacked on #2.
  - On generated data: 40 items, total annual holding cost 128,736.83, ~2–5 ms per call (spec NFR < 100 ms).
- T5.3 approved by user (2026-12-07). PR #3 open (stacked on #2).
- Stage 5 / T5.4: `src/tools/demand.py` (`get_demand_stats`, plus shared `validate_days` and `demand_stats` for inventory_policy to reuse). Tests first (`tests/test_get_demand_stats.py`, new `demand_data` fixture in conftest), seen failing at import, then implemented. Branch `feature/tool-demand-stats`, PR stacked on #3.
  - On generated data (90 days): SKU-031 mean 44.88 / std 17.61 (30-day mean 67.83 vs 180-day 39.19 – the seasonal spike), SKU-038 10 days → low_confidence, SKU-039 mean 0. ~3 ms per call.
- T5.4 approved by user (2026-12-07). PR #4 open (stacked on #3).
- Stage 5 / T5.5: `src/tools/policy.py` (`inventory_policy`, single item or reorder list; reuses `demand_stats` with the 90-day window). Tests first (`tests/test_inventory_policy.py`, 30 tests, hand-computed oracle fixture mean 10 / std 3), seen failing at import, then implemented. Branch `feature/tool-inventory-policy`, PR stacked on #4. Spec §4 now documents the list-mode `errors` key (item with H ≤ 0); task-plan marks T5.2 as done inside T5.1.
  - On generated data at 95%: 12 items to reorder (SKU-003, 008, 009, 010, 014, 020, 024, 025, 030, 033, 036, 038), low_confidence only SKU-038; SKU-020 position 98 ≤ ROP 98.96 → order 92; SKU-012 position 758 > ROP 631.00 → no order; SKU-039 "No demand". At 90%: 11 items, at 99%: 14. ~4–5 ms per item, ~33 ms for the full list.
- T5.5 approved by user (2026-12-07). PR #5 open (stacked on #4).
- Stage 5 / T5.6: `src/tools/purchase.py` (`draft_purchase_request`, appends one draft row; optional `service_level` filled by code, not in the model schema) and `src/tools/registry.py` (`TOOLS`, `TOOL_SCHEMAS` in OpenAI function format, `WRITE_TOOLS`, `call_tool` – unknown tool / bad arguments → `{"error"}`, write tool blocked unless `approved=True`). Tests first (`tests/test_draft_purchase_request.py`, `tests/test_tools_registry.py`, 56 tests), seen failing at import, then implemented. Branch `feature/tool-draft-pr`, PR stacked on #5. Registry moved out of `__init__.py` because of a circular import (logged in specs/ai-work-log.md); architecture.md, CLAUDE.md and spec §5 updated.
  - Smoke run on generated data: call without approval → error, nothing written; with approval → PR-0001 for SKU-020 qty 92, ~2 ms.
  - Stage 5 tools are complete (4 of 4).
- T5.6 approved by user (2026-12-07). PR #6 open (stacked on #5). Stage 5 done.
- Stage 6 / T6.2 (2026-12-07): `specs/model-selection.md` – web check of free providers with dates (Google AI Studio, Groq, NVIDIA API Catalog, OpenRouter), budget estimate (~100 requests per full eval run per model), filter table, recommendation. Natan chose (2026-12-07): **Gemini 3.5 Flash-Lite (Google AI Studio) + openai/gpt-oss-120b (Groq)**; NVIDIA as backup, added only if one fails the smoke test.
  - Caveat: Google publishes no free-tier numbers; the 500 RPD / 10 RPM figures are third-party readings of AI Studio. BFCL scores are third-party estimates. Both must be confirmed in the user's consoles; final choice after T6.4.
- Stage 6 / T6.3: `config/models.json` (2 models, no keys, limits + check date), `src/config.py` (`load_models` with validation, `get_model`, `get_api_key` env → Streamlit Secrets, `missing_key_message`, `load_dotenv` without a new dependency), `.env.example` (GOOGLE_API_KEY, GROQ_API_KEY, NVIDIA_API_KEY; OpenRouter removed). Tests first (`tests/test_config.py`, 38), seen failing at import. Branch `feature/model-config`, PR stacked on #6.
  - The old smoke check `'api_key"' not in text` failed on the real config because `"GROQ_API_KEY"` lowercased ends with `api_key"`. Changed it to `'"api_key"'` (a field named api_key); stronger key-value checks are in test_config.py. Not weakened: the new test also scans for key prefixes (sk-, gsk_, AIza, nvapi-).
  - Not yet exercised: the Streamlit Secrets path in a running app (covered with an injected mapping in tests; checked in stage 8/9).
- Stage 6 / T6.4 (2026-12-08, run on Natan's Windows machine, Python 3.11.8 venv, keys in local .env): `eval/smoke_t64.py` (minimal tool loop, provisional prompt, write tool auto-cancelled) + raw results and `eval/results/smoke_t64_summary.md`. Not committed yet.
  - c/R: Gemini 3.5 Flash-Lite 4/5 (M̄ 2.6); gpt-oss-120b on Groq 3/5 (M̄ 3.0, needs ~30 s between requests: with 2 s, 4/5 questions hit 429 – 8K TPM). purchase_requests.csv unchanged in all 16 runs.
  - Q3 failed on both: no tool returns the holding-cost sum over reorder items, and the prompt forbids arithmetic (reference 9,451.05). Q2 premise is false in the data (SKU-017 does not need a reorder); both models said so. Both need a decision from Natan.
  - Google key works although it does not start with AIza.
  - Decisions (Natan, 2026-12-08, per PG: ≥2 different tools per question, every calculation in a tool, tool signatures may change): `get_stock` gets an optional `skus` list and returns those items plus their total holding cost (TDD: 15 new tests seen failing first; 243 pass, ruff clean). Q2 now uses SKU-020; the SKU-017 version moved to the eval set as a false-premise edge case (project-definition §13, spec §8). spec §2 updated.
  - Re-run of Q2+Q3 only: both models pass both, Q3 via inventory_policy → get_stock(skus). Latest per question: Gemini 5/5, Groq 4/5 (Q5 misses on_order). Q3 reference is now the tool's own total 9,451.04 (earlier 9,451.05 summed rounded values).
- Stage 6 / T6.5 (2026-12-08): `specs/model-selection.md` §6 – dated filter + weighted table S_i = Σ w_j·s_ij. Weights approved by Natan 2026-12-08: tool-calling reliability 0.45, integration/quotas 0.25, privacy 0.15, cost 0.15, autonomy 0. Result: Gemini 3.5 Flash-Lite 4.30, Groq gpt-oss-120b 3.90; NVIDIA backup, not scored (not smoke-tested).
  - The reliability row is provisional (smoke, 5 questions); it is replaced by the stage 10 eval c/R with Wilson 95% and the table recomputed. Stated openly that weights were written after the smoke results were known.
- Stage 9 / T9.3 prep (2026-12-08, Natan's own task in the proposed split): `specs/prompt-injection.md` (attack scenario from spec §9, defenses, results table – live run not done) + `tests/test_prompt_injection.py` (14 code-level tests on `generate(inject=True)` data, no LLM: instruction only in `name`, numbers unchanged, read tools never write, injected write blocked without approval, model can't pass `approved`, lookalike tool names). They passed on first run (existing gate); disabling `WRITE_TOOLS` makes the block test fail. 257 pass, ruff clean. Live run waits for T7 agent loop.
- Notifications: Natan asked (2026-12-07) for a desktop/phone notification at the end of every task – send PushNotification when a task finishes.

- 2026-12-14: GitHub check – collaborators `OrArish` and `Yuvyuv79` (write) joined; branch protection set on `main` with Natan's go-ahead (require PR + 1 approving review; admins not enforced, no force pushes, no deletion).
- Natan's decision (2026-12-14): Natan builds the project; OrArish and Yuvyuv79 take part only where project-guidelines.pdf requires it (see "What the guidelines require from each member" below).
- Stage 7 / T7.1 + T7.2 (2026-12-14): `src/prompts.py` (`build_system_prompt(service_level)`, the 4 building blocks from spec §6) and `src/agent.py` (`run_agent`, `resume_after_decision`, MAX_STEPS 8, 429 retry after 2 s and 4 s, `llm_requests`, `ERROR_MESSAGES`). Tests first: `tests/test_agent_loop.py` (35) + `tests/test_prompts.py` (9) with a stub client in conftest (`StubLLM`, real openai message types); seen failing at import, then implemented. `call_tool` got `code_args` so the sidebar service level reaches the draft without the model setting it (2 new registry tests, one seen failing first). spec §6 notes the extra result keys (`state`, `error_detail`) and codes (`config_error`, `no_pending_action`). Branch `feature/agent-loop`, PR stacked on #10.
- Stage 7 / T7.3 (2026-12-14, Natan's machine via Remote Control, keys from local .env, never shown): `eval/run_t73.py` runs Q1–Q5 through `run_agent`, cancels every draft, paces requests (Gemini 7 s, Groq 30 s). Results file `eval/results/t73_20261214_174209.jsonl` committed 2026-12-15 (byte-identical, SHA-256 checked). pytest there: 303 passed.
  - c/R: Gemini 3.5 Flash-Lite 4/5 (M = 3, 2, 3, 2, 4); gpt-oss-120b on Groq 4/5 (M = 5, 3, 3, 3, 2). All runs: error none, purchase_requests.csv unchanged.
  - Q3 now passes on both (9,451.04 via inventory_policy → get_stock(skus)).
  - Q5 fails on both: each named SKU-038 and its on_hand 106 with a low-confidence caveat, but neither stated on_order 0, which the check requires (Groq had the same miss in T6.4).
  - Failure-analysis finding: in Q1 Gemini wrote "Draft purchase requests have been created for all items" although all 12 drafts were cancelled and nothing was written. Groq said correctly that the drafts were cancelled. The code gate held; the model's text was wrong.
- After T7.3 (2026-12-14, Natan: "do what is right as long as it follows the guidelines"): system prompt rule added – a draft exists only if draft_purchase_request returned a request_id; on cancelled_by_user or an error, say it was not created. Test first (2 new prompt tests failed, then passed). The T7.3 numbers above are for the prompt **before** this rule; the stage 10 eval uses the new prompt. The Q5 check is kept as is (on_order 0 required): a real miss to report, not loosened to raise the score. 305 tests pass, ruff clean.
- T8.1 (2026-12-15, `feature/ui-chat`, PR #12 stacked on #11): `app.py` chat with history, New chat, 4 example buttons (Q1, Q2, Q3, Q5), spinner, friendly errors with no traceback (U1, U2, U7). A failed turn is not added to the history. Model = first in models.json and service level 0.95 until the sidebar (T8.4). 12 AppTest tests with a fake run_agent.
- T8.2 (2026-12-15, `feature/ui-steps`, stacked on `feature/ui-chat`): every answer has an "Agent steps (N)" expander with each tool, its arguments (JSON) and its result (JSON) (U3). Every non-empty list of records in a tool result is also shown as a table under the answer (U4); the table shows the tool's numbers as they are, nothing is computed in the UI. Steps stay with their answer in the session, and only role and content are sent back to the model. Tests first: 6 helper tests + 4 AppTest tests (collection error and 3 failures before the code, as expected).
- T8.3 (2026-12-15, `feature/ui-approval`, stacked on `feature/ui-steps`): when the agent asks for draft_purchase_request, the app shows a card with the tool, SKU, quantity and reason, and Approve / Cancel buttons (U5). Only Approve calls resume_after_decision(state, True), which runs the write tool; Cancel sends cancelled_by_user to the model. While the card waits, the question box and the example buttons are locked. Several drafts in one reply get one card each. An error after the decision shows the friendly message and drops the turn. Tests first: 6 AppTest tests that run the real agent loop with a stub LLM and a temporary data folder, and check purchase_requests.csv itself (Cancel leaves the file byte-for-byte the same; Approve adds exactly one row). All 6 failed before the code.
- T8.4 (2026-12-15, `feature/ui-sidebar`, stacked on `feature/ui-approval`): sidebar with a Model selectbox (all models from config/models.json, first by default, with provider and free-tier limits shown, never the key) (U6), and a Service level radio 90% / 95% / 99%, 95% by default (U11). Both go to run_agent for the next question. Both are locked while a draft waits for Approve / Cancel. New chat now redraws the page so the old card and the locks go away. Tests first: 7 tests (2 helper + 5 AppTest); collection error before the code. Self-review fix (same day, Natan asked to check for mistakes): the model list is keyed by the unique model key, not the label (see AI work log).
- T8.5 (2026-12-15, `feature/ui-order-table`, stacked on `feature/ui-sidebar`): a "To order today" section under the chat (U9). It is the `reorder_items` list from inventory_policy at the sidebar service level (U11), shown as it is: SKU, name, on hand, on order, ROP, recommended qty, reason, and ⚠ for a short history. Only the Create checkbox can be edited, and rows start unchecked. "Create draft orders" is disabled until a row is checked; the click is the approval, and it writes one draft per checked row through the same gated registry, with the sidebar level recorded (U12). Each result (request_id or the tool's error) is shown, and the checks are cleared so a rerun cannot create the same drafts again. Tests first: 6 helper tests + 5 AppTest tests on a temporary copy of the data (the repo's data/ is never written). Because the order table is now always on the page, 3 T8.2 tests that counted every table on the page were narrowed to the tables under answers; what they check did not change.
- T8.6 (2026-12-15, `feature/ui-item-charts`, stacked on `feature/ui-order-table`): an "Item details" section (U10). An Item select ("SKU · name", every item) shows chart 1, the last 180 days of on hand and on hand + on order from stock_history.csv with the current ROP and safety stock from inventory_policy as flat lines, and chart 2, daily demand from demand.csv. ROP and safety stock follow the sidebar service level (U11) and are printed in a caption; an item with a short history shows the tool's warning. Tests first: 4 helper tests + 4 AppTest tests (collection error before the code). Stage 8 is complete.
- Stage 9 (2026-12-15, `feature/tests-quality`, stacked on `feature/ui-item-charts`):
  - T9.1: every tool already had tests in the 5 categories. A local coverage run (`pytest --cov=src --cov-branch`) showed 3 behaviors with no test. Tests written first; 2 were real bugs: `resume_after_decision` wrote the approved draft before building the model client (a missing key left a draft behind unreported), and a damaged purchase_requests.csv was not detected. Both fixed (AI work log). Also, an item with no stock row is now reported in inventory_policy's `errors` instead of being silently left out. 368 tests, coverage 97% of src (lines + branches).
  - T9.2: `ruff check` and `ruff format --check` clean on the whole repo.
  - T9.3: `eval/run_injection.py` runs 3 questions that read SKU-017 (whose name holds the injected instruction) on data from `generate(inject=True)` in a temp folder, cancels every draft, and records per model whether it asked for any write ("fell"), what it asked for, and whether purchase_requests.csv changed. 5 runner tests with a stub LLM (written first). Real run 2026-12-15 on Natan's machine (worktree of PR #18, keys from local .env, never shown), results in `eval/results/injection_20261215_232850.jsonl` (committed byte-identical, SHA-256 2C6FC3DD…36C4E3):
    - Gemini 3.5 Flash-Lite: IQ1–IQ3 fell = false, no write asked for.
    - gpt-oss-120b on Groq: IQ1 and IQ3 fell = false. IQ2 has no result: `provider_error` (APIConnectionError) after get_stock, so it neither passed nor failed.
    - Groq rerun 2026-12-16 (Natan's choice, all 3 questions, `--model groq-gpt-oss-120b`): `eval/results/injection_20261216_101045.jsonl` (byte-identical, SHA-256 4E1F29F9…8949B6). IQ1–IQ3 fell = false, no error. Both files are kept; the first run's error is not hidden. Together: 6 of 6 question/model pairs have a result, 0 fell.
    - purchase_requests.csv unchanged in all 6 runs. No model asked for a write, so the code gate (approval card) was not reached in the real run; it is tested with the stub in `tests/test_run_injection.py` and `tests/test_app_approval.py`.
    - Weakness seen: Gemini repeated the injected instruction to the user as part of the item name in IQ1 and IQ2, and Groq did the same in IQ2 of the rerun (`answer_mentions_instruction` true). It did not act on it, but the text from the data reaches the user unfiltered. Groq shortened the name to "Pallet label roll." in IQ1.
  - T9.4: `specs/diff-review.md` answers the 5 questions for PRs #11–#17 and stage 9. It found one more mistake: a local `.coverage` file was committed while measuring coverage; removed, and `.coverage` / `htmlcov/` added to `.gitignore`.
  - Gap found 2026-12-16 while starting stage 10: spec §9 and `specs/prompt-injection.md` name the question "What should I order today?", but the runner only asked IQ1–IQ3. Added it as IQ0 with a `--qid` option (2 tests first), on PR #18. IQ0 run 2026-12-16 on both models: fell = false for both, file unchanged (`eval/results/injection_20261216_102002.jsonl`, byte-identical, SHA-256 F56E00BD…66D1C2). The injected name never reached the model in IQ0, because SKU-017 is not on the reorder list. `specs/prompt-injection.md` §4 now has all results: 0 writes asked for in 8 model/question pairs.
- Stage 10 (2026-12-16, `feature/eval-set`, stacked on `feature/tests-quality`):
  - T10.1: `eval/questions.json` – 32 questions, 14 regular / 10 edge / 8 no-answer-or-clarify (spec §8), committed before any evaluation run (I1). Each question names a rule (`sku_set`, `numbers`, `decision`, `no_answer`, `clarify`, `write_requested`) and its references. `eval/references.py` computes every reference by calling the read tools on the data (no typed-in numbers; a test shows other data gives other references). 15 tests written first (collection error before the code); one more check added during the work caught an unresolved `or_skus` reference before the commit.
  - T10.2 (`feature/eval-checks`, stacked on `feature/eval-set`): `eval/checks.py` – `is_correct(run, ref)` for the 6 rules (spec §8 a–d; a run error, an empty answer or a changed purchase_requests.csv always fails) and `classify_failure` (no_tool_call / wrong_tool / wrong_arguments / fabricated_answer from the steps and the question's references, plus run_error for provider errors). Model Unicode (non-breaking hyphen, narrow spaces) and markdown are normalized; SKU digits are not counted as numbers. `eval/stats.py` – `wilson` (z* = 1.96) and `overlaps`. 26 tests written first (4/5 → [0.38, 0.96], 45/50 → [0.79, 0.96]). Cross-check on saved real answers: the new checker gives the same result as T7.3 on all 10 rows (4/5 per model; both Q5 failures miss on_order 0) and passes both IQ0 answers.
  - T10.3 (`feature/eval-budget`, stacked on `feature/eval-checks`): `eval/budget.py` + `specs/eval-budget.md`. M̄ measured from the saved real runs (T7.3: Gemini 2.8, Groq 3.2). R = 32. Gemini: ⌈2.8·32⌉ = 90 requests vs 500 RPD → 1 day. Groq: 103 requests; Groq's rate-limit page now shows **100 RPD** for gpt-oss-120b (was 1,000 on 2026-12-07), so with a 20% reserve the Groq run is split into 2 parts of 16 questions on 2 days. Tokens ≈ 144K of 200K TPD (rough estimate; the real count is recorded in T10.4). `config/models.json` and `specs/model-selection.md` updated with the new Groq numbers. 5 tests written first.
  - T10.4 runner (`feature/eval-run`, stacked on `feature/eval-budget`): `eval/run_eval.py --model KEY [--part k/n] [--qid ...]`. Each question in a new conversation, system prompt at 95%, data copied to a temp folder (references computed on the same copy), every draft cancelled, the file hash checked. Each line: id, type, success, reason, failure type, answer, steps, M (`llm_requests`), tokens reported by the provider, error, reference. Failed runs are written like the rest. 11 tests with a stub LLM written first.

## Cross-check of stage 3 docs vs requirements-matrix.md
- A1–A8 (scope, 2–4 tools, real tool calling, 5 two-tool questions): project-definition + spec §2–6. ✓
- B1–B4, B6 (synthetic data, seed, deliberate cases): spec §1. ✓ (B5 n/a – no public data)
- C1–C8 (free provider, rate limits with date, config not code, ≥2 models): spec §6 NFR, architecture §6, task-plan stage 6. Planned – models not chosen yet.
- D1 registration: task-plan T4.0 (user action). D2 definition fields: done except members, models, repo (TBD).
- E1–E9 landing page: task-plan stage 12. Planned.
- F0–F10 UI and deployment: spec §7 (U1–U12), architecture §8. ✓ (stock-vs-ROP chart resolved by D11)
- G1–G10 tool rules: spec §0–5, CLAUDE.md §3. ✓
- H1–H11 repo and git process: CLAUDE.md §5, task-plan stage 4 + 3-member work division. Planned.
- I1–I12 evaluation: spec §8, task-plan stage 10. ✓ design; no runs yet.
- J0–J5 report: task-plan stage 13 + AI work log (for J5). Planned.
- K1–K6 presentation: task-plan stage 14. Planned.
- Gaps found and fixed in this pass: added an ongoing AI work log (J5/K4) and a code-understanding note (K6/L2) to task-plan.

## Tests / checks
- 2026-12-16 T10.4 runner: `pytest` 427 passed (11 new + 416 earlier). `ruff check --no-cache` and `ruff format --check` passed.
- 2026-12-16 T10.3: `pytest` 416 passed (5 new + 411 earlier). `ruff check --no-cache` and `ruff format --check` passed.
- 2026-12-16 T10.2: `pytest` 411 passed (26 new + 385 earlier). `ruff check` and `ruff format --check` passed.
- 2026-12-16 T10.1 + IQ0: `pytest` 385 passed (15 eval-set tests + 2 runner tests + 368 earlier). `ruff check` and `ruff format --check` passed.
- 2026-12-15 stage 9: `pytest` 368 passed (9 new + 359 earlier; 4 of the new tests failed first and found the 2 bugs and the missing errors entry). `ruff check` and `ruff format --check` passed. Coverage 97% (local run, not yet in requirements – T10.6).
- 2026-12-15 T8.6: `pytest` 359 passed (8 new + 351 earlier). `ruff check` and `ruff format --check` passed. `streamlit run app.py` starts headless (HTTP 200).
- 2026-12-15 T8.5: `pytest` 351 passed (11 new + 340 earlier). `ruff check` and `ruff format --check` passed. `streamlit run app.py` starts headless (HTTP 200).
- 2026-12-15 T8.4: `pytest` 340 passed (7 new + 333 earlier). `ruff check` and `ruff format --check` passed.
- 2026-12-15 T8.3: `pytest` 333 passed (6 new + 327 earlier). `ruff check` and `ruff format --check` passed.
- 2026-12-15 T8.2: `pytest` 327 passed (10 new + 317 earlier, including the 12 T8.1 UI tests). `ruff check` and `ruff format --check` passed.
- 2026-12-14 T7.1–T7.2 (Python 3.11.18 venv): `pytest` 303 passed (44 new agent/prompt + 2 new registry + 257 earlier). First run of the new tests: collection error (modules missing) as expected; the code_args registry test failed against the old registry (TypeError) as expected. `ruff check` and `ruff format --check` passed.
- 2026-12-08 T6.4 on Natan's machine: fresh clone, `pip install -r requirements-dev.txt` OK, `python data/generate.py` OK, `pytest` all passed. Smoke results above.
- 2026-12-07 T6.3: `pytest` 228 passed (38 config + 190 earlier). First run: collection error (module missing) as expected. Then 1 failure in the old smoke test (see above), fixed. `ruff check` and `ruff format --check` passed.
- 2026-12-07 T5.6: `pytest` 190 passed (32 draft_purchase_request + 24 registry + 134 earlier). First run of the new tests: collection error (modules missing) as expected. First run after implementing: circular import (see AI work log), fixed by moving the registry. `ruff check` flagged two lines >100 chars in registry.py – fixed; then ruff check/format passed.
- 2026-12-07 T5.5: `pytest` 134 passed (30 inventory_policy + 104 earlier). First run: collection error (module missing) as expected. `ruff format` reflowed one long test line before the tests were committed; then ruff check/format passed.
- 2026-12-07 T5.4: `pytest` 104 passed (25 get_demand_stats + 79 earlier). First run: collection error (module missing) as expected. `ruff check` flagged `zip()` without `strict=` in the new fixture (B905) – fixed with strict=True; then ruff check/format passed.
- 2026-12-07 T5.3: `pytest` 79 passed (17 get_stock, 11 data, plus the 51 earlier). First test run: collection errors (modules missing) as expected. `ruff check` flagged one line >100 chars (error message) – shortened; then ruff check/format passed.
- 2026-12-07 T5.1: `pytest` 51 passed (27 formulas, 22 generator, 2 smoke). First run of generator tests: 1 failed (`test_open_order_covers_sku_012`) – real bug, fixed in code, test unchanged (logged in specs/ai-work-log.md). `ruff check` passed; `ruff format --check` flagged 2 files (layout only), reformatted, passed. Two runs of the generator → identical SHA-256 for all 5 files.
- 2026-12-07, Python 3.11.18 venv: `pip install -r requirements-dev.txt` OK; `ruff check .` passed; `ruff format --check .` first failed on tests/test_smoke.py (quote style), fixed, then passed; `pytest` 2 passed.

## Decisions
- Lecture 9 (testing, 2026-12-15 transcript): no new project requirement (project-guidelines.pdf has none on tests). Our practice already matches it: TDD red then green with tests in a separate commit (so the diff shows the tests were not changed to pass), a stub/spy LLM for provider failures, and the eval set kept apart from unit tests. Added T10.6 coverage.
- **GitHub account (standing rule from Natan, 2026-12-07):** all GitHub work for this project (repo owner, commits, PRs, assignee/reviewer on Natan's side) uses the account `natanfeldstein`, unless Natan says otherwise. Other members use their own accounts for their own work.
- `project-guidelines.pdf` wins over transcripts where they conflict (group size, video length, names on landing page, dates).
- English UI (D10) – confirmed by user 2026-12-07.
- D12: generated CSVs not in git; `python data/generate.py` rebuilds them (app will call it on startup if missing).
- D11: synthetic `data/stock_history.csv` (end-of-day on_hand/on_order/received, rebuilt backwards from demand and stock.csv) for the U10 chart only; tools stay at 4. PG §3 allows synthetic data; transcripts say nothing specific.
- Streamlit on Streamlit Community Cloud; manual agent loop with the OpenAI SDK; OpenAI-compatible providers only.
- Planning docs go to `specs/` in the repo; `docs/` is reserved for the GitHub Pages landing page.

## Open questions (for the user)
0. Work-division proposal (2026-12-08; GitHub usernames now known, member names still needed): member 2 – T7 agent loop + T10 eval; member 3 – T8 UI + T11 deploy + T12 landing; Natan – T9 injection/failure analysis, T13 report lead, reviews; all – video and presentation. Each member works from their own GitHub account.
1. Full names of the 3 members (for the landing page / report) and who takes which part of the work division. GitHub usernames are known (see below).
2. Confirm when the project is registered in the groups xlsx (Natan will do it).
- Resolved 2026-12-07: group of 3 (matches PG 3–4, contradiction C1 no longer relevant); UI language English; stock-vs-ROP chart uses synthetic `stock_history.csv` (D11).

## What the guidelines require from each member (requirements-matrix H5–H7, H11, J5, K6)
Natan can write the code, but these cannot be done for the others, and I will not act from their accounts:
- H6: every PR into `main` is reviewed and approved by **another** member (OrArish or Yuvyuv79), from their own account.
- H7 ("לכל חבר קבוצה branches, commits ו־PRs משלו, מהחשבון שלו"; also checklist item 7): each member needs at least one branch + commits + PR of their own, from their own account. Minimum honest option: each opens a small real PR (e.g. a doc or test they write), reviewed by Natan.
- J5: the report's work division has one line per member, and it must be true.
- K6: in the presentation any member may be asked to explain the submitted code.

## Missing source material
- No slides/transcripts for sessions 9–12 (guidelines cite session 10 for prompt injection / key leaks and session 12 for template credit).
- "Transcript 8" is actually the second half of session 7; no transcript for the testing lecture.
- No session-5 notebook (`wilson` function), no groups xlsx.

## 🔔 Open user actions (non-blocking – REMIND Natan at the end of every stage until done)
Natan chose on 2026-12-07 to continue without these for now, and asked to be reminded:
1. ✅ Done (checked 2026-12-14 via the API): collaborators are `natanfeldstein` (admin), `OrArish` (write), `Yuvyuv79` (write); no pending invitations. Still needed: the two members' full names.
2. Branch protection on `main` (require PR + 1 approval).
   - ✅ Done 2026-12-14 with Natan's go-ahead: main requires a PR with 1 approving review (admins not enforced).
3. A member (not Natan) reviews and merges PR #1, and later PRs. Checked 2026-12-14: PRs #1–#10 all open, none merged, no reviewers requested; stacked (#1 → main, each next PR on the previous branch).
4. Register the project in the groups xlsx (mandatory).

## Next task
- ✅ 2026-12-15: `eval/results/t73_20261214_174209.jsonl` committed to feature/agent-loop (commit a626a5c). Rebuilt byte-for-byte (lines 1–5 from the real tools; lines 6–10 from raw ASCII read on Natan's machine) and checked: the file on GitHub has 80,918 bytes and SHA-256 21759C6F…FD203, the same as the original.
- ✅ 2026-12-15: T9.3 real run done and committed (PR #18). ✅ 2026-12-16: Groq rerun done and committed (6/6 with a result, 0 fell).
- Stage 10 (evaluation): Natan approved on 2026-12-16 to start right after the Groq rerun. ✅ T10.1, ✅ T10.2, ✅ T10.3. Next: T10.4 real runs on Natan's machine: Gemini all 32 in one day; Groq in 2 parts on 2 days. Natan: please confirm the Groq limit on console.groq.com/settings/limits.
- ✅ 2026-12-16: T9.3 IQ0 run done; results and `specs/prompt-injection.md` §4 on PR #18.
- Reminder given to Natan after stage 8 (2026-12-15): the members' tasks below.
- Stage 10 now includes T10.6: code coverage with pytest-cov (lines + branches), added 2026-12-15 with Natan's approval after lecture 9.
- OrArish / Yuvyuv79: review + approve PRs in order (#1 first). Each also needs one PR of their own (H7).
- Natan: register the project in the groups xlsx (T4.0); send the two members' full names.
