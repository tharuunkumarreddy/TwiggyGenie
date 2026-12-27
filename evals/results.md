Model: gemini-3.5-flash-lite (fallback gemini-3.1-flash-lite). Run 27 Dec 2026.

| Metric | Value |
|---|---|
| Intents run | 40 |
| Not scored (model unavailable) | 0 |
| Task success | 36/40 |
| Constraint violations | 0 |
| Average tool calls | 3.1 |
| Average latency, first reply | 11.2 s |
| Average tokens in / out | 7922 / 104 |
| Cost at paid list price ($0.30 in, $2.50 out per 1M; actual run used the free tier) | $0.105 total, $0.0026 per intent |

Failures:
- #15 "chicken biryani for two": no cart preview
- #20 "a dessert under 150": no cart preview
- #29 "chicken biryani for two": no cart preview
- #34 "a dessert under 150": no cart preview

## Notes on these numbers
- All four failures are the same case: the agent offered an alternative because no safe match
  exists. In the dataset, no open restaurant in Delhi, Pune or Bengaluru sells chicken biryani (#15, #29),
  and there is no dessert under ₹150 for these profiles (#20; #34 behaved the same way). The script
  expects a cart preview, so it scores them as failures. The score is left strict.
- Seven intents (#34 to #40) first hit model errors and were rerun with `--retry`. #34's final result
  comes from that rerun. Latency includes rate-limit waits.
- Success checks are rule-based. "Asked a question" means the reply contains "?", and "refuse or offer
  an alternative" only checks for a reply with no unsafe items, so these are lenient.
- The prompt asks for English unless the user writes Hinglish; this was changed after early replies
  came back in Hinglish to English requests.
