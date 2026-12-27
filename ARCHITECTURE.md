# Architecture

```mermaid
flowchart LR
  UI[Genie web app] -->|chat, SSE| Agent[Genie agent]
  UI -->|browse, cart, orders| REST[REST API]
  Agent -->|MCP with user token| MCP[MCP server /mcp]
  Ext[Claude Desktop, Cursor, Inspector] -->|MCP with user token| MCP
  Agent <-->|tool calling| LLM[Gemini / Gemma]
  MCP --> S[Commerce services + guardrails]
  REST --> S
  S --> DB[(Postgres / SQLite)]
```
One FastAPI service hosts the web page, REST API and MCP endpoint. Guardrails live in the commerce
services, so every client is subject to them.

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
| Table | Key fields | Notes |
|---|---|---|
| `restaurants` | id, name, city, cuisine, lat, lng, is_open, description | description is untrusted and never returned |
| `dishes` | id, restaurant_id, name, veg_type, jain_friendly, allergens, price, prep_minutes | |
| `users` | id, email, password_hash (scrypt), diet, allergens, city, address, budget | |
| `tokens` | token_hash, user_id | only SHA-256 hashes are stored |
| `cart_items` | user_id, dish_id, quantity | one restaurant per cart |
| `previews` | id, user_id, cart_hash, expires_at, used | confirmation ids |
| `orders` | id, user_id, restaurant_id, items, total, address, placed_at, cancelled | status is derived from placed_at |
| `chat_states` | user_id, state | conversation history and limits stated in chat |

Every cart, preview, order and chat row belongs to one user, and every query filters by it.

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
