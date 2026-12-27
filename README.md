# Twiggy Genie

Food ordering for any AI assistant over MCP: a commerce backend, an MCP server, and Genie, a web
agent that uses the same MCP tools. See [ARCHITECTURE.md](ARCHITECTURE.md).

**Live:** https://twiggy-genie-2k0k.onrender.com ([API docs](https://twiggy-genie-2k0k.onrender.com/docs)), MCP endpoint `/mcp`.
The free host sleeps when idle, so the first request can take about a minute.
To test the live server, use this base URL in place of `http://localhost:8000` below.

## Setup
Python 3.12. No database server is needed locally (SQLite).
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
Latest full run (27 Dec 2026, all 40 intents):

| Metric | Value |
|---|---|
| Task success | 32/40 |
| Constraint violations | 0 |
| Average tool calls | 2.0 |
| Average latency, first reply | 22.2 s (includes free-tier rate-limit waits) |
| Cost at list price | $0.0739 total, $0.0019 per intent |

Most misses are requests with nothing that matches. Three showed a dessert search bug, fixed after the
run. Failures, earlier runs and caveats: [evals/results.md](evals/results.md).

## Deploy (Render)
New > Blueprint, pick this repo, then enter `DATABASE_URL` and `LLM_API_KEY` when asked.

## Get a test token
`POST /api/eval/token` creates a fresh user with the given profile and returns a bearer token.
`diet` is `veg`, `jain`, `eggetarian` or `nonveg`; `city` is Bengaluru, Mumbai, Delhi, Hyderabad,
Chennai or Pune.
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
For the live server, use `https://twiggy-genie-2k0k.onrender.com/mcp` with a token from the live
server.

Tools: `search_restaurants`, `get_menu`, `add_to_cart` (negative quantity removes), `view_cart`,
`preview_order`, `place_order` (needs the preview's `confirmation_id`; above ₹2,000 also
`confirm_high_value=true`), `track_order`, `cancel_order`.

End-to-end check against a running server: `python backend/tests/mcp_check.py`

## Feature status
| Item | Status |
|---|---|
| Dataset seeding | Done |
| Eval token endpoint | Done |
| M1 Sign up, log in, profile | Done: web page and API; profile is editable |
| M2 Commerce API | Done |
| M3 MCP server | Done, tested end to end with the MCP Python SDK client |
| M4 Genie agent | Done: web chat at `/`, streaming, visible tool calls, live cart |
| M5 Guardrails | Done in the service layer |
| M6 Evals | Done: see below and [evals/results.md](evals/results.md) |
| G1 Streaming replies and tool trace | Done |
| G2 Preference memory | Done: the last 5 orders are given to the agent ("my usual") |
| G3 Live order tracking | Done: SSE from `/api/orders/{id}/events`, shown in the chat |
| Voice | Speech in and out, in browsers that support it |
| Time-of-day suggestions | The agent is given the local time; not evaluated |
| Group orders | Not done |
| Web app extras | Browse and menus, editable cart, order history and reorder |
| Hinglish | Model-dependent; checked by hand on a few messages |

## Known limits
- The chat uses free-tier language models with daily and per-minute limits, so it can be slow or
  report that it is busy. The Browse tab and the MCP server do not depend on them.
- Allergies and diet mentioned only in chat are detected by patterns; the profile is always enforced.
- `open_hours` is not enforced; `is_open` decides whether a restaurant takes orders.

## AI usage log
- Claude Code: initial project scaffold (models, seeding, eval token endpoint, smoke test).
- Claude Code: commerce services, guardrails, REST API and their tests.
- Claude Code: MCP server and end-to-end check.
- Claude Code: Genie agent, web page, eval script and deployment config.
- Claude Code: live end-to-end testing; fixed allergen synonyms, old city names, and chat-stated diet and delivery time.
- Claude Code: model rotation on rate limits, code-enforced cart preview, and prompt tuning against the sample intents.
- Claude Code: redesigned web app (browse, dish cards, editable cart), reasons and alternatives for empty searches, backup models.
- The language model at run time: Google Gemini and Gemma (free tier).
- Claude Code: order history, visual design, documentation, dessert search fix.
