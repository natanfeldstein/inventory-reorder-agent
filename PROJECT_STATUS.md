# PROJECT_STATUS

**Project:** Inventory Reorder Agent (Appendix A, idea #6 – inventory management and reorder)
**Current stage:** 4 – Environment and GitHub (in progress)
**Last updated:** 2026-12-07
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
- GitHub: user connected account `natanfeldstein` (Composio); read access verified (owned repos listed, admin permissions). Repo created 2026-12-07: https://github.com/natanfeldstein/inventory-reorder-agent (public; GitHub auto-created one initial README commit on main). Skeleton pushed to `feature/project-skeleton` for PR #1.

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
- 2026-12-07, Python 3.11.18 venv: `pip install -r requirements-dev.txt` OK; `ruff check .` passed; `ruff format --check .` first failed on tests/test_smoke.py (quote style), fixed, then passed; `pytest` 2 passed.

## Decisions
- **GitHub account (standing rule from Natan, 2026-12-07):** all GitHub work for this project (repo owner, commits, PRs, assignee/reviewer on Natan's side) uses the account `natanfeldstein`, unless Natan says otherwise. Other members use their own accounts for their own work.
- `project-guidelines.pdf` wins over transcripts where they conflict (group size, video length, names on landing page, dates).
- English UI (D10) – confirmed by user 2026-12-07.
- D11: synthetic `data/stock_history.csv` (end-of-day on_hand/on_order/received, rebuilt backwards from demand and stock.csv) for the U10 chart only; tools stay at 4. PG §3 allows synthetic data; transcripts say nothing specific.
- Streamlit on Streamlit Community Cloud; manual agent loop with the OpenAI SDK; OpenAI-compatible providers only.
- Planning docs go to `specs/` in the repo; `docs/` is reserved for the GitHub Pages landing page.

## Open questions (for the user)
1. Names / GitHub usernames of the 3 members (for collaborators and A/B/C work division).
2. Confirm when the project is registered in the groups xlsx (Natan will do it).
- Resolved 2026-12-07: group of 3 (matches PG 3–4, contradiction C1 no longer relevant); UI language English; stock-vs-ROP chart uses synthetic `stock_history.csv` (D11).

## Missing source material
- No slides/transcripts for sessions 9–12 (guidelines cite session 10 for prompt injection / key leaks and session 12 for template credit).
- "Transcript 8" is actually the second half of session 7; no transcript for the testing lecture.
- No session-5 notebook (`wilson` function), no groups xlsx.

## ⚠️ Blocking reminder before stage 5
- Before starting stage 5, REMIND the user (Natan asked for this on 2026-12-07): send the names + GitHub usernames of the other 2 members, and make sure both are added as repo collaborators (T4.2). Stage 5 work is split A/B/C per member, so it cannot start without them.

## Next task
- PR #1 (`feature/project-skeleton` → main): review + merge by another member.
- User: T4.0 registration, T4.2 add 2 collaborators, T4.3 branch protection, review/merge PR #1 by another member.
