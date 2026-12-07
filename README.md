# Inventory Reorder Agent

An LLM agent that helps a small warehouse manager decide **what to reorder today, and how much**.
It answers questions with 4 deterministic tools over synthetic data (safety stock, reorder point, EOQ)
and creates draft purchase requests only after the user clicks **Approve**.

Final project for the course "LLMs and Computer Agents (Vibe Coding)", Ariel University – Appendix A, idea #6.

> Status: under development. See `PROJECT_STATUS.md` and `specs/`.

## Team
- TBD (3 members)

## Install

Requires Python 3.11.

```bash
python3.11 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
cp .env.example .env               # then put your own keys in .env
```

## Run

```bash
streamlit run app.py               # available from stage 8
```

## Test and lint

```bash
ruff check . && ruff format --check . && pytest
```

## Environment variables

Names only – values go in `.env` locally and in Streamlit Secrets when deployed. Never commit keys.

| Variable | Used for |
|---|---|
| `OPENROUTER_API_KEY` | OpenRouter models |
| `GROQ_API_KEY` | Groq models |
| `GOOGLE_API_KEY` | Google AI Studio models |

The final list follows `config/models.json` (stage 6).

## Project layout

See `specs/architecture.md` §3.

## Links
- Live demo: TBD
- Landing page: TBD
- Report (PDF): TBD
