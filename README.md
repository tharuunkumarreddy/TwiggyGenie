# Twiggy Genie

Food ordering for any AI assistant over MCP.

## Setup
```bash
python -m venv .venv
.venv/Scripts/activate        # macOS/Linux: source .venv/bin/activate
pip install -r backend/requirements.txt
cp .env.example .env
uvicorn app.main:app --app-dir backend --reload
pytest
```
API docs: http://localhost:8000/docs

## Get a test token
```bash
curl -X POST http://localhost:8000/api/eval/token -H "Content-Type: application/json" \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Pune","budget":500}'
```

## Feature status
| Item | Status |
|---|---|
| Dataset seeding | Done |
| Eval token endpoint | Done |
| M1 Sign up, log in, profile | Done (API) |
| M2 Commerce API | Done |
| M3 MCP server | Not started |
| M4 Genie agent | Not started |
| M5 Guardrails | Done in the service layer |
| M6 Evals | Not started |

## AI usage log
- Claude Code: initial project scaffold (models, seeding, eval token endpoint, smoke test).
- Claude Code: commerce services, guardrails, REST API and their tests.
