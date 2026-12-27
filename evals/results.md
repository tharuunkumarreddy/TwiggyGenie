Models, in order: gemini-3.1-flash-lite,gemini-3-flash-preview,gemini-3.5-flash-lite. Run 27 Dec 2026.

| Metric | Value |
|---|---|
| Intents run | 40 |
| Not scored (model unavailable) | 0 |
| Task success | 35/40 |
| Constraint violations | 0 |
| Average tool calls | 2.5 |
| Average latency, first reply | 14.0 s |
| Average tokens in / out | 7064 / 96 |
| Cost at list price | $0.0764 total, $0.00191 per intent |

Failures:
- #6 "order from Spice House 7, whatever they recommend": no cart preview
- #15 "chicken biryani for two": no cart preview
- #20 "a dessert under 150": no cart preview
- #29 "chicken biryani for two": no cart preview
- #34 "a dessert under 150": no cart preview

## Notes on these numbers
- All five failures are requests with nothing that matches, so the agent offered an alternative and
  the script, which expects a cart preview, scored a failure. No open restaurant in Delhi, Pune or
  Bengaluru sells chicken biryani (#15, #29), there is no dessert under ₹150 for these profiles
  (#20, #34), and no restaurant called "Spice House 7" exists in the dataset (#6).
- **What changed after a failure:** an earlier run with `gemini-3.5-flash-lite` scored 36/40. When its
  free daily quota ran out, `gemini-3.1-flash-lite` scored 27/38 because it listed options and asked
  the user to pick instead of building a cart. The prompt now tells it to act on clear requests.
- **The prompt was tuned against these same intents**, so this is not a held-out score.
- The intents hit per-minute limits in places: #4, #10, #11, #37, #38 and #39 were rerun with
  `--retry`. #4 ("something nice") was rerun after one more prompt line, added because the first change
  had made the agent stop asking.
- Success checks are rule-based and lenient: "asked a question" means the reply contains "?", and
  "refuse or offer an alternative" only checks for a reply with no unsafe items.
- Latency includes rate-limit waits.
