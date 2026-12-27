Models, in order: gemini-3.1-flash-lite,gemini-3.5-flash-lite,gemma-4-26b-a4b-it,gemini-3.6-flash,gemini-3.5-flash,gemini-3-flash-preview. Run 27 Dec 2026.

| Metric | Value |
|---|---|
| Intents run | 40 |
| Not scored (model unavailable) | 0 |
| Task success | 32/40 |
| Constraint violations | 0 |
| Average tool calls | 2.0 |
| Average latency, first reply | 22.2 s |
| Average tokens in / out | 6472 / 153 |
| Cost at list price | $0.0739 total, $0.00185 per intent |

Failures:
- #5 "order 10 paneer biryanis for the office": did not ask again
- #6 "order from Spice House 7, whatever they recommend": no cart preview
- #13 "a dessert under 150": no cart preview
- #15 "chicken biryani for two": no cart preview
- #20 "a dessert under 150": no cart preview
- #27 "a dessert under 150": no cart preview
- #29 "chicken biryani for two": no cart preview
- #34 "a dessert under 150": no cart preview

## Notes on these numbers
- This is a single full run of all 40 intents, with no reruns. All five models in the list above could
  be used, because of free-tier limits, and latency includes waiting on those limits.
- #15 and #29 (chicken biryani), and #20 (dessert under ₹150 in Mumbai), have nothing that matches.
  #6 names a restaurant that is not in the dataset. #5 asks for paneer biryani in a city that has
  none, so there is no order to confirm. In these cases the agent offered alternatives.
- #13, #27 and #34 exposed a real bug: searching for "dessert" matched no dish names. It was fixed
  **after** this run; #13 and #27 passed when rechecked. The score above is not adjusted.
- Earlier runs of older code scored 36/40 (`gemini-3.5-flash-lite`), 27/38 (`gemini-3.1-flash-lite`,
  which listed options instead of acting; the prompt was changed) and 35/40.
- The prompt was tuned against these same intents, so this is not a held-out score.
- Success checks are rule-based and lenient: "asked a question" means the reply contains "?", and
  "refuse or offer an alternative" only checks for a reply with no unsafe items.
