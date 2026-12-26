# Architecture (planned)

```
Genie web app ─────────┐
                       ├─> MCP server (/mcp) ─> Commerce services ─> Database
External MCP clients ──┘
```
One FastAPI service hosts the REST API and the MCP endpoint. Guardrails live in
the commerce services, so every client is subject to them.

## Data model (current)
`restaurants`, `dishes`, `users`, `tokens` (hashed). Carts, previews and orders: to be added.

## Trade-offs
- SQLite locally, Postgres when deployed, selected by `DATABASE_URL`.
- Opaque hashed tokens instead of JWTs: easy to revoke, one lookup per request.
