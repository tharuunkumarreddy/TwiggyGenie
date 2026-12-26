# Architecture

```
Genie web app ─────────┐
                       ├─> MCP server (/mcp) ─> Commerce services ─> Database
External MCP clients ──┘
```
One FastAPI service hosts the REST API and the MCP endpoint. Guardrails live in
the commerce services, so every client is subject to them.

## Data model
`restaurants`, `dishes`, `users`, `tokens` (hashed), `cart_items`, `previews` (confirmation ids), `orders`.

## Ordering safety
- A confirmation id is bound to one user and a hash of the cart, prices and address. It expires
  after 5 minutes and is claimed by a conditional update, so it works once.
- Diet and allergens are checked when adding and again when previewing and placing.
- The delivery address comes only from the profile. Restaurant descriptions are never returned.
- Above ₹2,000, `place_order` also needs `confirm_high_value=true`.
- Limit: the server cannot prove a human said yes to an external MCP client. It can only require
  the preview step. The Genie agent must enforce the yes itself.

## Trade-offs
- SQLite locally, Postgres when deployed, selected by `DATABASE_URL`.
- Opaque hashed tokens instead of JWTs: easy to revoke, one lookup per request. No expiry yet.
- Order status is computed from elapsed time (60 s per step), so no background worker is needed.
- Stateless MCP transport, so it survives restarts.
- `is_open` decides whether a restaurant takes orders; `open_hours` is not enforced.
- Delivery only within the user's city. ETA is prep time plus 3 minutes per km from the profile
  location, or the city centre.
