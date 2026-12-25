# Decisions

What was chosen and why. Newest section last.

## Before M0 (25 December 2026)

The owner approved the plan for M0 and M1, a private GitHub repo, and a persona download of about 0.4 GB for M1.

### Where the docs differ from the brief

| Brief | Docs | Choice |
|---|---|---|
| `POST /v1/chat/completions` | [v1 is legacy](https://docs.sarvam.ai/api/token-factory/chat-completions.md), v2 is for new work | Use `/v2` |
| Turn reasoning off on `sarvam-105b` | Reasoning is on by default and goes off only when the request sends `"reasoning_effort": null` | Send the `null`; leaving the field out would switch reasoning back on |
| `max_tokens` defaults to 2,048 | For v2, the API reference says 2,048 and the guide says no limit | Always send it |
| Back off on 429 and 503 | [Also retry 500 and 502](https://docs.sarvam.ai/api/getting-started/errors-troubleshooting.md), but not a 429 marked `seat_budget_exhausted_error` | Follow the docs; never retry 402 |
| `seed` is best-effort | [No measurable effect](https://docs.sarvam.ai/api/token-factory/how-to/get-repeatable-results.md) in Sarvam's own tests | Do not send it; the disk cache makes re-runs repeatable |
| Recheck prices in 2027 | [Introductory prices](https://docs.sarvam.ai/api/getting-started/pricing.md) run to the end of 2026 | `prices.yaml` has a `valid_until` date, and paid calls stop after it |

Sarvam also [keeps API data indefinitely](https://docs.sarvam.ai/api/platform/data-retention.md) until the workspace owner sets a period, and a change does not cover data already stored. Model APIs must be set to "No retention" before any text drawn from real interviews is sent.

### Evaluation rules, fixed before any results

These fill gaps in section 6 of the brief. They must not change once results exist.

- Every prediction is rewritten as one plain English sentence. All systems' predictions are then mixed and shuffled, so the judge cannot tell who wrote what.
- A prediction matches at most one real objection, and a real objection at most one prediction. A repeated prediction counts as a miss.
- Swarm themes are ranked by how many different people raised them.
- Each fresh run draws new people, so the range covers who was asked as well as model noise.
- A tie is not a pass. With more than 10 real objections, the best possible recall is shown next to the score.
- The gate needs at least two businesses: one to tune on and one held out. Otherwise it is "not evaluated".

### Defaults in use until the owner says otherwise

The plan asked five questions. The owner approved the plan without answering them one by one, so 1 to 3 follow the recommendation made there.

1. A trait the data lacks, such as "living away from family", is added to in-target people as a labelled assumption.
2. Both baselines get the target group in one line, because the swarm learns it through its filters.
3. Analysis is in English. Quotes and the five interview questions are in the card's language.
4. Which businesses, cities and languages the interview notes cover: **not answered yet**.
5. Whether a second provider will act as judge: **not answered yet**.

## M0: the base
