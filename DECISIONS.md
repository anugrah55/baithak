# Decisions

What was chosen and why. Newest section last.

## Before M0 (25 December 2026)

The owner approved the plan for M0 and M1, a private GitHub repo, and a persona download of about 0.4 GB for M1.

### Where the docs differ from the brief

| Brief | Docs | Choice |
|---|---|---|
| `POST /v1/chat/completions` | [v1 is legacy](https://docs.sarvam.ai/api/token-factory/chat-completions.md), v2 is for new work | Use `/v2` |
| Turn reasoning off on `sarvam-105b` | It is on unless the request turns it off. Sarvam's own v2 sources disagree on how: the [model page](https://docs.sarvam.ai/api/token-factory/models/sarvam-105b.md) says `None`, the live [model list](https://api.sarvam.ai/v2/models) says `"none"` | Send `"none"`, because the list comes from the API itself. Unconfirmed until `baithak check` runs |
| `max_tokens` defaults to 2,048 | For v2, the API reference says 2,048 and the guide says no limit | Always send it |
| Back off on 429 and 503 | [Also retry 500 and 502](https://docs.sarvam.ai/api/getting-started/errors-troubleshooting.md), but not a 429 marked `seat_budget_exhausted_error` | Follow the docs; never retry 402 |
| `seed` is best-effort | [No measurable effect](https://docs.sarvam.ai/api/token-factory/how-to/get-repeatable-results.md) in Sarvam's own tests | Do not send it; the disk cache makes re-runs repeatable |
| Recheck prices in 2027 | [Introductory prices](https://docs.sarvam.ai/api/getting-started/pricing.md) run to the end of 2026 | `prices.yaml` has a `valid_until` date, and paid calls stop after it. `baithak check` also stops if the live list shows other prices |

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

### Money

- **The cap includes GST** at an assumed 18%, because that is what leaves the account. The log records rupees before GST, to match Sarvam's price list.
- **Each call sets aside the most it could cost before it is sent.** If that does not fit under the cap, the call is refused. This holds even with many calls in flight. The price is that a run with a tight cap can stop a little early.
- **When the real cost is unknown, the highest possible cost is counted.** This covers timeouts, interrupted calls and replies without token counts.

### Calls

- **Plain `httpx`, not Sarvam's SDK.** We use one endpoint and need exact control over retries, timeouts and what is sent.
- **Calls start 1.2 seconds apart**, which is 50 a minute. When the service says it is busy, every waiting call holds back, because the limit covers the whole account.
- **An unusable answer gets one more try.** A cut-off answer gets twice the room, up to the plan's 4,096 tokens. After that the client reports the problem and the run goes on. A reply that ends in endless blank lines gets no extra room, because the model is stuck.
- **A form with nothing written in it is not an answer.** It would otherwise count as a person who said no.
- **Saved replies are also keyed by a call number**, which the brief does not mention. Baseline B sends 60 identical prompts, and without the number they would collapse into one saved answer. Bad answers are never saved.
- **`baithak check` never uses saved replies**, since old answers would prove nothing.

### Keys

- The key is read only from `.env` in the project folder. A value such as `${SARVAM_API_KEY}` is refused, because it would pull the key from the shell.
- The key is removed from any error text before it is shown or logged.

### Tests

- Tests use their own fixed settings in `tests/config/`. Updating a price or changing a model in `config/` must not break them.

### What the first real calls showed (25 December 2026)

Two runs of `baithak check` made nine calls and cost ₹0.13 with GST. That is enough to prove the client works, but too few to trust any rate below.

- **Reactions on `sarvam-105b-conversations`:** four of five replies were good. In the fifth, the model tried to stop before the last field, was not allowed to, and wrote blank lines up to the token limit. The second try worked.
- **`sarvam-105b` with reasoning off:** two of two were good, with no reasoning tokens. So the backup works.
- **`sarvam-105b` with low reasoning:** neither call did any reasoning. One copied a short text correctly, and the other returned a blank form. This is the setting planned for grouping and the report, so it has to be tested or changed before M1 relies on it.
- **What `"none"` does is still unproven,** because reasoning did not show up with it switched on either.
- **Input caching works:** in the second call with the same opening, 544 to 576 of about 600 input tokens were charged at the cached price.
- **Size and speed:** a good reaction used 309 to 414 output tokens, took about a second and cost ₹0.008 to ₹0.016 before GST. One token covered about 3.7 characters of the English prompt and 3.3 of a Hinglish reply.
- **Sameness is a risk.** Two different people, each described in one line, gave much the same objections and even the same ₹1,500 counter-offer. M1 has to show that richer people answer differently.
- **People repeat the prompt.** The first replies said "stranger ka pitch", straight from the rules, so those words are gone.
