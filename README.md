# Twiggy Genie

Food ordering for any AI assistant over MCP.

**Live:** https://twiggy-genie-2k0k.onrender.com ([API docs](https://twiggy-genie-2k0k.onrender.com/docs)), MCP endpoint `/mcp`.
The free host sleeps when idle, so the first request can take about a minute.
To test the live server, use this base URL in place of `http://localhost:8000` below.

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

## Test login
`demo@twiggy.test` / `twiggy-demo-2026` (vegetarian, peanut allergy, Bengaluru, ₹500). Or create an account on the page.

## Evals
`python evals/run_evals.py` (needs `LLM_API_KEY` in `.env`; uses a throwaway database).
Latest run: 35/40 task success, 0 constraint violations. Details in [evals/results.md](evals/results.md).

## Deploy (Render)
New > Blueprint, pick this repo, then enter `DATABASE_URL` and `LLM_API_KEY` when asked.

## Get a test token
```bash
curl -X POST http://localhost:8000/api/eval/token -H "Content-Type: application/json" \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Pune","budget":500}'
```

## Connect an MCP client
Endpoint: `http://localhost:8000/mcp` (Streamable HTTP), header `Authorization: Bearer <token>`.

With MCP Inspector: `npx @modelcontextprotocol/inspector`, choose Streamable HTTP, enter the URL and token.
In Cursor, add to `mcp.json`:
```json
{"mcpServers": {"twiggy": {"url": "http://localhost:8000/mcp", "headers": {"Authorization": "Bearer <token>"}}}}
```
End-to-end check against a running server: `python backend/tests/mcp_check.py`

## Feature status
| Item | Status |
|---|---|
| Dataset seeding | Done |
| Eval token endpoint | Done |
| M1 Sign up, log in, profile | Done (API) |
| M2 Commerce API | Done |
| M3 MCP server | Done, tested with the MCP Python SDK client |
| M4 Genie agent | Done: web chat at `/`, streaming, visible tool calls, live cart |
| M5 Guardrails | Done in the service layer |
| M6 Evals | Done: see below and [evals/results.md](evals/results.md) |
| G1 Streaming replies and tool trace | Done |
| G2 Preference memory | Done: the last 5 orders are given to the agent ("my usual") |
| G3 Live order tracking | Done: SSE from `/api/orders/{id}/events`, shown in the chat |
| Voice | Speech in and out, in browsers that support it |
| Time-of-day suggestions | The agent is given the local time; not evaluated |
| Group orders | Not done |
| Hinglish | Model-dependent; checked by hand on a few messages |

## AI usage log
- Claude Code: initial project scaffold (models, seeding, eval token endpoint, smoke test).
- Claude Code: commerce services, guardrails, REST API and their tests.
- Claude Code: MCP server and end-to-end check.
- Claude Code: Genie agent, web page, eval script and deployment config.
- Claude Code: live end-to-end testing; fixed allergen synonyms, old city names, and chat-stated diet and delivery time.
- Claude Code: model rotation on rate limits, code-enforced cart preview, and prompt tuning against the sample intents.
- Claude Code: redesigned web app (browse, dish cards, editable cart), reasons and alternatives for empty searches, backup models.
