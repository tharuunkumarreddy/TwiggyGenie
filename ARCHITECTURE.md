# Architecture

```
Genie web app ─────────┐
                       ├─> MCP server (/mcp) ─> Commerce services ─> Database
External MCP clients ──┘
```
One FastAPI service hosts the REST API and the MCP endpoint. Guardrails live in
the commerce services, so every client is subject to them.

## Genie agent
A plain tool-calling loop over Gemini (no framework). It connects to the same `/mcp` server as
outside clients, in process, using the user's bearer token.

- The model is not given `place_order`. It can only preview. Code places the order when the next
  message is an explicit yes; "yes but make it two" is treated as a change. Above ₹2,000 it takes two.
- An order over the profile budget, or over a limit stated in chat, also needs a second yes.
- Past orders (last 5) go into the prompt for "my usual"; guardrails still apply on reorder.
- Asking versus acting is decided by the model from the system prompt: ask one question if the
  request is ambiguous, otherwise build a cart and preview it.
- Allergies, diet, spending limit and delivery time stated in chat are parsed in code and enforced
  on `add_to_cart` (diet and allergies again on preview). Chat can only tighten the profile.
  The parser is pattern-based, so unusual phrasing can be missed, and it errs towards blocking:
  "a veg dish for my friend" also restricts the rest of that chat until "New chat".

## Data model
`restaurants`, `dishes`, `users`, `tokens` (hashed), `cart_items`, `previews` (confirmation ids), `orders`, `chat_states`.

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
