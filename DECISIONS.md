# Decisions

What was chosen and why. Newest section last.

## Before M0 (25 December 2026)

The owner approved the plan for M0 and M1, a private GitHub repo, and a persona download of about 0.4 GB for M1.

### Where the docs differ from the brief

| Brief | Docs | Choice |
|---|---|---|
| `POST /v1/chat/completions` | [v1 is legacy](https://docs.sarvam.ai/api/token-factory/chat-completions.md), v2 is for new work | Use `/v2` |
| Turn reasoning off on `sarvam-105b` | It is on unless the request turns it off. Sarvam's own v2 sources disagree on how: the [model page](https://docs.sarvam.ai/api/token-factory/models/sarvam-105b.md) says `None`, the live [model list](https://api.sarvam.ai/v2/models) says `"none"` | Send `"none"`, because the list comes from the API itself. The first real calls suggest that it works (see the end of M0) |
| `max_tokens` defaults to 2,048 | For v2, the API reference says 2,048 and the guide says no limit | Always send it |
| Back off on 429 and 503 | [Also retry 500 and 502](https://docs.sarvam.ai/api/getting-started/errors-troubleshooting.md), but not a 429 marked `seat_budget_exhausted_error` | Follow the docs; never retry 402 |
| `seed` is best-effort | [No measurable effect](https://docs.sarvam.ai/api/token-factory/how-to/get-repeatable-results.md) in Sarvam's own tests | Do not send it; the disk cache makes re-runs repeatable |
| Recheck prices in 2027 | [Introductory prices](https://docs.sarvam.ai/api/getting-started/pricing.md) run to the end of 2026 | `prices.yaml` has a `valid_until` date, and paid calls stop after it. `baithak check` also stops if the live list shows other prices |

Sarvam also [keeps API data indefinitely](https://docs.sarvam.ai/api/platform/data-retention.md) until the workspace owner sets a period, and a change does not cover data already stored. Model APIs must be set to "No retention" before any text drawn from real interviews is sent.

### Evaluation rules, fixed before any results

These fill gaps in section 6 of the brief. They must not change once results exist.

- Every prediction is rewritten as one plain English sentence. All systems' predictions are then mixed and shuffled, so the judge cannot tell who wrote what.
- A prediction matches at most one real objection, and a real objection at most one prediction. A repeated prediction counts as a miss.
- Swarm themes are ranked by how many different people raised them, and in a tie by how many of those are in the target. Counting only people in the target was considered, since outsiders often just say they have no need. The brief says "most frequent first", so that stays, and the report shows both counts.
- Precision@10 always divides by 10. A system that finds fewer than 10 things is not rewarded for it.
- Each fresh run draws new people, so the range covers who was asked as well as model noise.
- A tie is not a pass. With more than 10 real objections, the best possible recall is shown next to the score.
- The gate needs at least two businesses: one to tune on and one held out. Otherwise it is "not evaluated".

Added on 26 December 2026 while building the harness, still before any results:

- **"Same concern" has one test everywhere:** the same change by the seller would settle both. The grouping, baseline A and the judge all use these words.
- **The owner checks the judge blind.** The sheet hides who wrote a guess and what the judge decided. The owner fills in at least the first fifth of the shuffled rows, and their marks beat the judge's. (Since 27 December: every row on a kept-back business.)
- **Below 80% agreement, the judge is not trusted.** The gate then waits until the owner has marked every row, so their marks decide. (Replaced on 27 December.)
- **A business counts as held out only if it was scored once,** with one set of prompts, settings and real objections. Scoring it again after a change means it has been seen.
- **A faulty run is not scored.** That means more than 10% unusable answers, objections that could not be sorted, or a failed look for repeated concerns, since repeats count as misses. The good replies are saved, so trying again is cheap.
- **Baseline A runs with reasoning off and a notes field first.** With reasoning on, `sarvam-105b` gave no usable lists in our grouping tests, which would have made this baseline too easy to beat.

Changed on 27 December 2026, after testing the judge on made-up objections (results at the end of M1). No real business had been scored yet, and neither change favours a system:

- **On a kept-back business the owner marks every row.** The judge got too much wrong to decide a gate that can hang on two or three matches. It only suggests the closest objection now. For the business used for tuning, one row in five is still enough. This replaces the 80% rule, which the weak judge would have passed: most rows match nothing, and that is easy to agree on.
- **Scores stay hidden until the needed rows are marked,** in the terminal and in `results.md`. Otherwise the owner would see who is ahead while deciding, and a count that moves after one mark would show who wrote that guess. Marks do not change after the scores have been shown.
- **The judge first names the change that would settle the real objection,** and then says whether it would settle the guess too. It writes the objection out, because with a bare number it sometimes named the wrong one.

### Defaults in use until the owner says otherwise

The plan asked five questions. The owner approved the plan without answering them one by one, so 1 to 3 follow the recommendation made there.

1. A trait the data lacks, such as "living away from family", is added to in-target people as a labelled assumption.
2. Both baselines get the target group in one line, because the swarm learns it through its filters.
3. Analysis is in English. Quotes and the five interview questions are in the card's language.
4. Which businesses, cities and languages the interview notes cover. On 27 December the owner left open choices to us. Language: Hindi or Hinglish, because those persona texts are already downloaded. The businesses and cities came later the same day, from public sources (see the last section).
5. Whether a second provider will act as judge: no. The owner's marks decide on kept-back businesses, so a second judge would add little. This also keeps the interview lines with one company instead of two.

## M0: the base

### Money

- **The cap includes GST** at an assumed 18%, because that is what leaves the account. The log records rupees before GST, to match Sarvam's price list.
- **Each call sets aside the most it could cost before it is sent.** If that does not fit under the cap, the call is refused. This holds even with many calls in flight. A call that does not fit first waits for running calls to finish, since they usually cost less than was set aside.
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

Two runs of `baithak check` made nine calls and cost ₹0.13 with GST, worked out from the token counts Sarvam returned. That is enough to show the client works, but too few to trust any rate below.

- **Reactions on `sarvam-105b-conversations`:** four of five replies were good. The fifth stopped one field short and wrote blank lines up to the token limit. Our guess is that the model wanted to end there while the schema still required the last field. The second try worked.
- **`sarvam-105b` with reasoning off:** two of two were good, with no reasoning tokens, so the backup works. `"none"` most likely does its job. The same prompt counted 607 input tokens with it, exactly as on the model that never reasons, and 603 with `low`.
- **`sarvam-105b` with low reasoning:** neither call did any reasoning. One copied a short text correctly, and the other returned a blank form. Our guess is that the schema forces JSON from the first token, which leaves no room to think. Sarvam's guide describes a similar clash on `qwen38-27b`.
- **First step of M1:** find settings for `synthesis`, because it used low reasoning with a schema, the pairing that returned the blank form. The test is described under M1.
- **Input caching works:** in the second call with the same opening, 544 to 576 of about 600 input tokens were charged at the cached price.
- **Size and speed:** a good reaction used 309 to 414 output tokens, took about a second and cost ₹0.008 to ₹0.016 before GST. One token covered about 3.7 characters of the English prompt and 3.3 of a Hinglish reply.
- **Sameness is a risk.** Two different simulated people, each described in one line, gave much the same objections and even the same ₹1,500 counter-offer. All six complete reactions listed exactly three objections, all six included price, and five said no. "Three at most" may be working as a quota, which would flatten the theme counts in M1.
- **Simulated people repeat the prompt.** One said "ek stranger ka pitch" [simulated], straight from the rules, so words like that are gone from them.

## M1: from idea card to report

This section describes M1 as it was first built. Since 27 December 2026 only `baithak eval` asks the simulated people, and a run works as described in "After the gate: asking directly" at the end of this file.

### Settings for grouping, tested first (25 December 2026)

The test grouped the 18 simulated objections from the check runs on `sarvam-105b`, up to four times per setting. It cost ₹0.40 with GST. Two more calls were interrupted, so Sarvam's bill may show up to ₹0.15 more.

| Setting | Result |
|---|---|
| Low reasoning, no schema | 3 of 3 failed. The model spent all 4,096 tokens thinking and never answered |
| Low reasoning, schema | 3 of 3 were unusable, with themes named "..." |
| Reasoning off, schema | 4 of 4 were good: the same five themes each time, every objection used once |

- **`synthesis` runs with reasoning off and a schema.** It costs less than one paisa for 18 objections.
- **`"none"` does turn reasoning off.** The counter showed 4,095 reasoning tokens with it on and 0 with it off, which settles the open question from M0.
- **`baithak check` now makes three calls, not four.** The fourth compared reasoning on and off, and that question is settled.
- **Theme names can pick up objection numbers.** One run wrote "the monthly price of 1 is too high", so the prompt and the code have to guard against that.

### Job groups

- **2,904 job titles go into 12 groups** in `config/job_groups.yaml`, by the words in the title. The dataset has no groups of its own, so these are ours and easy to edit.
- **Some groups need schooling.** The dataset picks jobs without looking at education, so it has teachers who never went to school. Teaching, office and health jobs keep only people with enough education.
- **Titles that hint at religion or caste are never shown to a model.** Only the name of the group is.

### Money layer

- **Official part:** `config/spending_official.yaml` holds monthly spending per person from MOSPI's [Household Consumption Expenditure Survey 2023-24](https://mospi.gov.in/sites/default/files/publication_reports/Final_Report_HCES_2023-24L.pdf), by state, spending group (Statements 2R and 2U) and how the household earns (7R and 7U). We copied every row by script. In each one, the weighted average of the groups matches the report's own average within 1.2%.
- **One official figure was measured, not copied.** Spending falls sharply as households grow, which matters for people living alone, but the report shows it only as a chart (Figure 3). We measured the points, to the nearest ₹50.
- **Assumed part:** everything in `config/spending_assumptions.yaml`. That covers how the official figures are combined, household size, price sensitivity, usual payment and who decides. The code that draws it is never told anyone's gender or language, so it cannot depend on them.
- **Not adjusted for inflation:** the survey ran from August 2023 to July 2024, so amounts are a little low for today.

### Cleaning the persona texts

The brief says never to use religion or caste, even where the free text mentions them. Many of the texts do, and a full name often gives both away.

- **Names:** both texts about a person mention the same capitalised name, so that is how we find it. If it cannot be found (about 2% of people), or a text opens in lower case, the person is described by plain details only.
- **Hints of religion or caste:** any clause with a word from `config/blocked_words.yaml` is dropped. So is any clause with a capitalised word we do not know, because that could be a god, a festival, a community or somebody else's name.
- **How well it works:** measured on 7,174 people, about 84% of the text is kept. A few surnames slipped through, well under 1% of people, so common names were added to the blocked words.
- **Kept on purpose:** "shakahari" (vegetarian) stays, because it is a food habit that matters for food ideas.
- **`cultural_background` and `linguistic_background` are never downloaded.** First languages are not shown to a model either, since Urdu or Punjabi hints at religion.

### From the card to a pitch and filters

- **Two small calls, not one.** The call that writes the neutral pitch never sees the target, the founder's hopes or the business's name, so none of them can leak into it. Code copies price and place from the card, and refuses a pitch with a number that the card does not have.
- **Both are saved next to the card** as `<card>.prepared.yaml`, and the founder can edit them. They are made again only when the card changes.
- **Filters stay open unless the target says otherwise.** Sex is used only if the card names one, whatever the model says. An extra trait that hints at religion or caste is dropped.
- **An unknown city or state stops the run with suggestions.** Guessing would quietly ask the wrong people. `config/city_districts.yaml` maps cities to districts that have another name.

### Who is asked

- **Four in five fit the target.** Every fifth person does not, so the first part of a run has the same mix as all of it. A small run is the start of a bigger one, and its replies are reused.
- **People are picked one at a time,** each time the person whose district, age band, sex and job group have come up least.
- **Every run number has its own third of the people,** so the three runs of an evaluation do not overlap, unless too few people fit.
- **Too few people in the district:** the rest come from the same kind of area in the same state, and the report says so. If that is not enough either, the run stops.
- **Hindi cards use the Hinglish persona texts,** not the Hindi edition as the brief says. Names are found by their capital letters, and Devanagari has none, so we could not remove names from the Hindi edition safely. Both editions describe the same people, and the simulated people still answer in Hindi.

### Asking and grouping

- **"Three at most" is gone from the prompt.** All six first replies had listed exactly three objections. It now asks for whatever would really stop the person, which may be nothing, one thing or several.
- **A reply that breaks a rule goes back once with the reason.** Sending the same request again would probably fail the same way.
- **Grouping takes four steps.** One call names the concerns. A second one drops those that repeat an earlier one. Small batches then place each objection under a concern or none. Objections that fit nothing get a second round, with the first list in view.
- **To find repeats, the model first writes what would settle each concern.** Without that it once merged "Difficulty managing daily orders" into "Monthly price is too high". Asked for in the naming step instead, it made the model rewrite lines one by one, up to 69 concerns, until the reply was cut off.
- **A list of up to 40 concerns is accepted.** The prompt asks for at most 20, but the first real run named 30, and refusing it threw away a run that was already paid for. (Since 27 December a longer list is cut at 40 instead of refused.)
- **Every objection is accounted for.** It is in one theme, or listed as fitting none, or listed as not sorted because the model gave no usable answer. Code counts people from those links.
- **The model never sees objection numbers while naming concerns,** because one test run copied them into the text.

### The report

- **Text from the model is refused if it counts people, gives a share, or uses a number that the card does not have.** If the second try fails too, the report says that this part is missing.
- **The model that writes the analysis never sees anyone's gender or place,** nor amounts of money that are not in the offer. It kept quoting the prices people had suggested, which reads like a forecast.
- **People who were open and people who were not are listed apart for it.** Left to work this out, it once wrote that someone who said no had said maybe.
- **Religion and caste are refused in code** in the analysis, the questions and "whom to find", unless the card itself uses the word. "Whom to find" also leaves out gender, unless the card names one. None of the 161 real replies so far mentioned religion or caste.
- **Interview questions about the future are refused,** because they get polite answers. If the model cannot write five about the past, the report uses standard ones and says so.
- **How many people sound alike** counts those who raised exactly the same two or more concerns as someone else, or used nearly the same words. Words alone missed it: two people in the first check gave the same three reasons and shared only 5% of their phrases. The report warns above 20%, which is our own choice.

### What the real runs showed (25 and 26 December 2026)

The example card was asked with 6, 6 and then 60 people, plus two prompt tests with 10. The 60 answers were then grouped five times. M1 cost ₹4.10 with GST, tests included. Interrupted calls may add up to ₹0.15 on Sarvam's bill.

- **A fresh run with 60 people costs about ₹1.30 with GST.** The estimate says "under ₹2.08", because it does not count on the provider's cache. About 70% of what the 60 answers sent was in fact charged at the cached price.
- **Category first made everybody sound the same.** People picked "trust, habit, price" and wrote a line for each. With the text first, and no reciting of job and budget, the reasons became more personal.
- **Three objections is still the habit.** 43 of 60 gave exactly three, 4 gave none, 5 gave two and 8 gave four.
- **Nobody said yes.** 26 said maybe and 34 said no. That is fine for finding objections, and one more reason never to read the answers as demand.
- **46 of 60 first reactions mention WhatsApp or UPI,** wherever that line stands in the pitch.
- **The assumed money details drive many answers.** Price came up most, and it depends on spending figures that are partly assumed.
- **Grouping is the weakest step.** The same 60 answers gave lists of 14 to 36 concerns, partly by chance: one and the same prompt gave both 30 and 14. Price moved between 33 and 39 people. So only large differences in rank mean anything.
- **A long list splits one concern into several.** In the last grouping, 17 people doubted that the tiffin would arrive on time. That would tie for third place, but it was spread over seven concerns, and the largest shows 7 people. The report now warns when a list is longer than the 20 asked for.
- **This is a known handicap for the evaluation.** Split concerns waste places in the top ten of the swarm and baseline B, but not of baseline A. It stays as it is until there is a tuning business. First thing to try then: match concerns in a call of their own, after sorting. Several concerns had "deliver on time" as their fix, and the model still did not call them repeats.
- **A few objections land in the wrong place.** Of the 171 in the last grouping, 6 are clearly misplaced and 4 more are arguable. One of the 6 is quoted in the report: it says WhatsApp and UPI are fine, under "Unfamiliar payment method". Answering with a concern's name instead of its letter changed 12 of 171 and was no better, so letters stay.
- **The model never sees the schema.** Adding about 13,750 characters to it did not raise the input tokens. So the prompt itself has to explain every field. It also means that our own code comments, which went out inside the schema until 26 December, did not affect any answer.

### What the first real baseline and judge tests showed (27 December 2026)

The owner approved at most ₹2 for both. The baselines cost ₹1.02 with GST and the judge tests ₹0.64. `baithak eval` as a whole has still never run with real calls.

**The lists for the tiffin card.** This is one card and there are no real objections to compare with, so it is an early sign and not a result.

- **The simulated people change little in the top ten.** By our reading, seven of the swarm's ten concerns are also in baseline B's list. One of them matches only loosely (distrust of UPI, where B has fear of fraud), and late delivery takes two of the seven places. Only the swarm has family approval, eating out as they please, and cooking their own food. The first and the last came mostly from people outside the target (6 of 8, and 3 of 5).
- **One question to the model gave six points that the swarm's top ten lacks:** paying a month in advance, dietary needs, flatmates who disagree, uneven taste, no refunds, and portions that are too small. It cost ₹0.02. The swarm cost ₹1.32.
- **To look at on the tuning business:** all 60 voices of baseline B are in the target, but 12 of the swarm's 60 are not. Their concerns can take places in its top ten: if only the 48 in the target counted, family approval and cooking their own food would both drop out.
- **Baseline B sometimes gets stuck.** 7 of its 67 replies ran into endless blank lines and were cut off. The second try always worked, and the lost replies cost ₹0.19.

**The judge.** Claude made up two sets of objections and marked 30 guesses against each before the judge saw them. The judge got every set in three different orders.

| | First set, old judge | First set, changed judge | Second set, changed judge |
|---|---|---|---|
| Matches it got right | 19 of 33 | 25 of 33 | 28 of 39 |
| False matches in the other rows | 2 of 57 | 3 of 57 | 11 of 51 |
| Same verdict in all three orders | 25 of 30 | 23 of 30 | 15 of 30 |

- **What was wrong:** the old judge refused guesses about late delivery because the made-up customer also mentioned a thirty-minute lunch. It also mixed up the numbers of objections.
- **The change helped, but not enough.** The first set led to the change. The second was written before the change and not used for it, so it is the fairer test.
- **If the judge also does badly on the tuning business,** first try the majority of three orders. On these saved replies that gave 18 of 24 matches right and 2 false ones in 36 rows. A single order gave about 18 and 5.
- **To repeat this** after changing the judge, run `uv run python tests/try_the_judge.py`. The sets and marks are in `tests/fixtures/FAKE_judge.yaml`.

## Real objections from public sources (27 December 2026)

The owner decided against doing interviews and asked us to collect real objections from the internet. The offers, lists, rules and limits below were written before Baithak said anything about these three offers. What came later says so.

### Which offers

We looked for open studies where people in a Hindi-speaking part of India gave at least eight different reasons against something that a small company could sell. Three fit:

| Offer | Source | Who was asked | Reasons | Used for |
|---|---|---|---|---|
| Rooftop solar, East Delhi | [CEEW, July 2019](https://www.ceew.in/sites/default/files/CEEW-Scaling-Rooftop-Solar-Report-17July19.pdf) | 419 households | 14 | tuning |
| Millet flour, East Delhi | [Indian Journal of Community Medicine, July 2026](https://pmc.ncbi.nlm.nih.gov/articles/PMC13537790/) | 369 patients of one clinic | 10 | kept back |
| Menstrual cup, northern India | [Indian Journal of Community Medicine, March 2026](https://pmc.ncbi.nlm.nih.gov/articles/PMC13160204/) | 248 nurses, doctors and students | 13 | kept back |

- **Why studies, and not X or Reddit:** our web searches found no useful threads there. A study also says who was asked and how many, and anyone can check our lists against it.
- **The split:** the two kept-back studies include interviews and are from 2026. In the solar study, people rated a list that the researchers had written, so it is the weakest of the three and goes to tuning.
- **Both kept-back offers count.** Neither can be dropped or replaced after its scores are known.
- **Looked at but not used:** second-hand clothes ([WRI](https://www.wri.org/research/secondhand-shopping-understanding-consumer-behavior-toward-pre-owned-clothing-india), only two reasons reported), electric cooking ([IISD](https://www.iisd.org/system/files/2026-02/india-clean-cooking.pdf), about six reasons from 25 city homes), generic medicine ([Tamil Nadu](https://pmc.ncbi.nlm.nih.gov/articles/PMC13634126/)), solar in [Kerala](https://doi.org/10.1093/ce/zkae065) and [Karnataka](https://doi.org/10.46609/ijsser.2026.v11i08.043), and studies on electric scooters and elder care whose full text is not open.

### How the lists and cards were written

- **One study for each list.** It holds every reason that customers gave for themselves, in our words, with the study's share next to it. What doctors, researchers or officials say is left out.
- **Two reasons are merged only if the same change by the seller would settle both.** That is the test the judge uses too. A reason is left out if the card already settles it. Every merge and every reason left out is noted at the top of `real_objections.yaml`.
- **The cards hint at none of the reasons.** The solar and cup prices follow the studies. For the millet flour the study has none, so it is what a web search showed for a similar product. The businesses are made up.
- **Place:** where the study was done, if enough simulated people there speak Hindi. For the cup that rules out Bathinda, so the card uses the district in the study's six home states with the most women who fit, which is Lucknow with 451.
- **In git:** folders that start with `eval/public_` are kept, so the history shows that the lists came first. Baithak refuses interview material in such a folder.

### Who marks the guesses

Claude marks every row of all three sheets, before any score is shown. The sheet does not say who wrote a guess. Until all rows are marked, Claude does not open the evaluation file, the saved replies or the call log, and does not use `baithak run` or `baithak baseline` on these cards. Both kept-back sheets are marked and committed before either is scored. Before that, each sheet is read once more, grouped by the objection given, so that guesses that say the same get the same mark. The owner's own check of one row in five stays open, and the verdict says so until it is done.

How a row is marked, written down before the first sheet existed:

- A guess gets the number of a real objection only if the same change by the seller would settle both. If in doubt, it does not match.
- If a guess names two worries, the main one counts.
- A guess without a match is worth asking if it is a specific worry about this offer that the card does not settle already.
- Claude reads the guesses without the judge's suggestion next to them.

### Before the first comparison

`baithak eval` now stops after it has made the pitch and the filters. For all three offers these are made, checked and committed first. They are changed by hand only if they misread the card or hint at a listed reason. The solar comparison comes first, and both kept-back ones only after the last allowed change.

Checked on 27 December, for ₹0.02. Each `idea.prepared.yaml` lists its own corrections:

- **Solar:** the model had set an upper age of 60. The card names no age, so it is 100 now, which is the rule for that case.
- **Millet:** the model had left out "for making rotis at home". It is back, because a pitch has to keep every fact of the card.
- **All three:** the assumption began with "This person", which the code says already. The code now takes that out by itself.

**One fault, fixed before there was any result:** the first solar run stopped twice while sorting the first 60 answers. The model is asked for up to 20 concerns, but it listed 46 to 64, and the code refused more than 40. Now it uses the first 40, and whatever fits none of them gets a second look, as before. This is the same for the swarm and baseline B. To find the reason, Claude read only the error lines of the call log, which hold no replies.

With the right ages, only one of the 60 people is outside the solar target. So the third change below cannot be tested, and it is out.

### What may still change after the solar results

Claude had read the kept-back lists before tuning, so it could tilt the prompts towards them without meaning to. That is why only these three changes are allowed:

1. After sorting, one more call that joins concerns which the same change would settle. It applies to the swarm and baseline B, and stays only if the two together then find more of the solar objections over their three runs.
2. The judge decides by the majority of three orders. This stays only if it then agrees with the marks more often. On kept-back offers it only changes which objection the sheet suggests.
3. (Out, see above.) Only people in the target count when the swarm's concerns are ranked. The first rules kept everybody, and this may change that, but only if the swarm then finds more of the solar objections over its three runs. If the solar filters leave hardly anybody outside the target, this cannot be tested and is not adopted.

The prompts for the simulated people, the pitch and the baselines stay as they are. So do the lists, the cards, the number of people and the scoring. After that nothing changes, and each kept-back offer is scored once.

### What solar showed (27 December 2026)

Real objections found, of 14, in runs 1, 2 and 3. Claude marked all 90 rows of each sheet before seeing a score.

| | First setup | With concerns joined after sorting |
|---|---|---|
| Swarm | 5, 5, 3 | 5, 5, 3 |
| Baseline B, no personas | 2, 4, 4 | 3, 4, 3 |
| Baseline A, just ask | 5, 6, 5 | 5, 6, 5 |

- **Change 1 is out.** The swarm and baseline B together found 23 before and 23 after, and the rule asks for more. Guesses that did not change kept their marks, so only nine new ones were marked for the second sheet.
- **Change 2 was not tried.** On kept-back offers it changes only a suggestion that Claude does not look at, and it triples the judge's cost.
- **Change 3 could not be tested,** as said above. So the setup for the kept-back offers is the first one, unchanged.
- **The swarm rarely repeats itself.** One place in three top tens went to a second guess about the same real objection. It loses places to things from people's own lives that the study does not list: the family has to agree (all three runs), paying in cash, no time for cleaning.
- **Baseline A knows the product.** Power cuts, the time until the money is back and the power company's approval came mostly or only from there.
- **The judge** agreed with 38 of the 48 matches Claude marked, and saw 18 others.
- **The lead of baseline A hangs on borderline marks.** If "booking by phone or website is confusing" counted as "I do not know the steps", the swarm would have 15 and not 13. If "a bank transfer to an unknown company" did not count as "I do not know which company to trust", baseline A would have 15 and not 16. The marks stay, but the borderline cases below are settled in advance.

### Borderline cases, settled before the kept-back runs

Decided on 27 December with the same-change test only, before Baithak said anything about these two offers.

Millet flour:

| A guess about | Counts as |
|---|---|
| Not knowing if it helps with sugar or blood pressure | 10, what it is good for |
| Harm to health, a clash with medicine, or wanting a doctor's word first | nothing |
| Rotis that break, or dough that is hard to knead or roll | 6, how to cook it |
| More time or effort in the kitchen | 5, takes too long |
| Taste, smell, or how the roti feels in the mouth | 4, the taste |
| The family wanting wheat, or having to make two kinds of roti | 1, nobody else eats it |
| The person's own habit of eating wheat or rice | nothing |
| Spoiling, going stale or bitter, insects, or a pack too big to finish in time | 7, does not keep |
| Gas, acidity, or being heavy on the stomach | 9, upsets the stomach |
| Shops that do not stock it, or not knowing where to get it | 2, hard to find |
| No home delivery | nothing |
| Purity, an unknown brand, or the share of each grain | nothing |

Menstrual cup:

| A guess about | Counts as |
|---|---|
| Discomfort, fear or unease about putting it in or having it inside | 2, hurts and is uncomfortable |
| Not knowing how to put it in, clean it or use it | 1, do not know enough |
| Not being able to get it out | 6, stuck. If it is only hard or painful to take out: 2 |
| Washing, emptying or reusing it being dirty, disgusting or unhygienic | 8, messy and unhygienic |
| The time or effort of cleaning, or no private place or water, with no word on hygiene | nothing |
| The wrong size | 4 or 5 only if it names leaking or slipping |
| Silicone that may not be safe for the body | 9, the material |
| An unknown brand or poor quality, with no word on the body | nothing |
| Harm to health in general | 3 only if it names infection |
| A family that objects | 7 only if it names virginity or being unmarried |
| How long the cup lasts | 13, will not last |
| Being happy with pads, or the privacy and returns of an online order | nothing |

While marking, Claude lists the rows that are still borderline, with the other number they could have had. That list is committed together with the marks. The marks decide, and the report says if the verdict would change.

Both kept-back offers run one after the other before either sheet is filled in. A run that stops is started again unchanged. The code is changed only if it crashes.

### The result: the gate failed (27 December 2026)

Real objections found in runs 1, 2 and 3. Both kept-back sheets were marked and committed before either was scored.

| | Millet flour, of 10 | Menstrual cup, of 13 | Solar, of 14 (tuning) |
|---|---|---|---|
| Swarm | 4, 3, 4 | 6, 5, 4 | 5, 5, 3 |
| Baseline A, just ask | 7, 8, 7 | 5, 6, 6 | 5, 6, 5 |
| Baseline B, no personas | 3, 3, 6 | 5, 6, 5 | 2, 4, 4 |

- **The swarm lost to both baselines on both kept-back offers.** On the cup it was close: 15, 17 and 16 over three runs. On millet it was not: 11, 22 and 12.
- **Consistent marks cannot turn it around.** 45 millet rows and 38 cup rows were borderline. We tried every combination of rulings, each applied to all rows of its kind. On millet, none of 4,096 puts the swarm ahead of both baselines, and that alone fails the gate. On the cup, 0.03% do. The verdict would change only if every borderline row were decided for the swarm one by one (millet 15, 14 and 10, cup 18, 14 and 16). That would mean different marks for the same kind of guess, depending on who wrote it.
- **The judge** agreed with 85 of the 122 matches marked by hand, and saw 10 others.
- **Cost:** ₹22.61 with GST for all three offers, of the ₹45 the owner approved. One direct question costs ₹0.02, and one crowd of 60 about ₹1.20.

Why it lost. We looked at this after the result, so it explains the result and proves nothing new:

- **Many separate answers repeat the same few reasons, with or without personas.** Each simulated person names about three. On the kept-back offers, second guesses about the same real objection took 11 of the swarm's 60 places, 14 of baseline B's and 4 of baseline A's. One question that asks for ten different reasons covers more ground.
- **The rest is mostly not further down either.** Some missed reasons were named by a few people. Leaking, for example, came 16th on one cup list, with 4 people. Of 180 simulated people, 4 mentioned their stomach or digestion for millet. For the cup, nobody mentioned virginity, hormones, cramps or the cup slipping out.
- **Asking twice beats adding the swarm.** Two direct lists together found 8.7 on millet and 8.0 on the cup. A direct list and the swarm found 7.6 and 7.1. Only on solar did the swarm add more (6.7 against 6.3). On the kept-back offers it found nothing that both baselines missed in all of their runs.
- **Its order is no better either.** Where a list named two reasons with a known share, both the swarm (11 of 24 pairs) and baseline A (17 of 37) had them the right way round 46% of the time, which is no better than a coin.

**A second problem, which did not cause the loss: people repeat what we told them about themselves.** Each description says who decides on spending, which our money layer assumes. Of those told that elders have the last word, 83% raised approval as an objection (59 of 71). Of those told that they decide alone, 8% did (10 of 129). Baseline B has almost none of this and did no better, and without its 7 approval lines the swarm would have found nothing more on the kept-back offers. It still misleads a founder, because our own assumption comes back as a finding.

What we suggest. The owner decides, and M2 stays closed until then:

1. **Let direct questions find the objections.** Ask two or three times and join the lists. But a founder can ask any chatbot the same, so this alone does not justify a web app.
2. **Take the lines on who decides and how people pay out of the descriptions,** if the simulated people stay. That would not have changed the result, but the report would be more honest.
3. **Do not give the simulated people another job without a test.** We have no evidence yet of anything they do better. A new test needs new studies, because both kept-back offers are used up.

### What this evaluation cannot show

- **The studies asked about the product in general,** not about this card at this price. A simulated person may raise something true that no study asked about. It then counts as a miss, unless it matches a listed reason.
- **The cup study asked women at a hospital.** The simulated women match them in age and schooling only.
- **Every fifth simulated person is outside the target.** For the cup, many of those are men or older women. "I have no need for this" can then take a place in the swarm's top ten, which baseline B never loses. Change 3 above was the only remedy allowed, and it is out, so this handicap stays.
- **Sarvam's model may have read the studies.** It was [updated in November 2026](https://www.sarvam.ai/blogs/sarvam-105b-1711/), and Sarvam names no cut-off date. Both kept-back studies came out before that. All three systems use the same model, but a direct question may profit most, because it asks for what such texts contain. This is the best argument against our verdict.
- **Claude chose the studies, wrote the lists, built the pipeline and marks the rows.** Fixed rules and hidden scores limit the harm, but they do not replace somebody independent.
- **The marking is not fully blind any more.** After solar, Claude has seen which system wrote which line, and each has its own style. The swarm mentions people's lives, and baseline A mentions facts about the product.
- **Two kept-back offers are few.** Even a pass is a direction and not proof.

## After the gate: asking directly (27 December 2026)

After the gate failed, the owner agreed to change Baithak: it finds objections by asking the model directly two or three times, and the simulated people are out of that step.

### How a run works now

- **The same question as baseline A, three times.** It is in `objections.py`, and `baithak eval` uses it from there. So the question we tested is the one that ships. The three finished evaluations kept their setup ids, and reading them again gives the same scores.
- **Why three lists.** On the marked lists, one held 7.3 of 10 real objections on millet, 5.7 of 13 on the cup and 5.3 of 14 on solar. Two together held 8.7, 8.0 and 6.3. Three held 9, 10 and 7. We counted this after the fact, and three lists are 30 guesses, so it does not compare with the ten guesses of the gate.
- **Every line stays, with its own heading.** The lists repeat each other, and we found no safe way to merge them (see the end of this file). So the report, the terminal and both later prompts get all 30 lines.
- **Code only sets the order.** What is high on any list comes first, because the question asks for the likeliest first. Lines that share words stand next to each other. The fewer lines have a word, the more it counts, so the words of the offer itself hardly matter. The limit of 0.25 was the lowest of seven that kept different real objections on solar apart.
- **Being repeated is not a sign that a reason is common.** On the cup, a reason that 56% gave in the study was on only one list. On solar, damage to the roof was on all three, and it is not among the reasons in the study. So the report does not count lists.
- **The assumptions come from the whole list.** The prompt says that many lines repeat each other, and the model first notes which separate worries are behind them. It sees names without letters, because with letters it wrote "Concerns A show that" into the report.
- **Lines about religion, caste or community are taken out in code,** unless the card itself uses the word, and the report says how many. None of the 90 lines so far had any.
- **No download.** Only the filters needed the people file, and only an evaluation needs filters. If a card has a pitch but no filters, `baithak eval` adds them and leaves the pitch alone.

### What left the report, and why

- **Counts and quotes,** because nobody is asked any more.
- **How the price sounded.** The price reactions were our own assumption coming back. In the nine crowds of the evaluation, 77% of those told that they watch every rupee called the price too high. Of those told that they compare prices it was 69%, and of those told that they do not worry much about small differences 19%.
- **Who leaned in, and who did not.** It rested on the same assumed details, and no test showed that it helps.
- **The Nemotron credit in the footer,** because this report uses none of that data. The README and the evaluation reports keep it.
- **The hint to use English where Hindi is not the everyday language.** It needed the people file. The card's language now only decides how the interview questions are written.

The old report is in the history, up to commit `f313313`.

### What is still open

- **The two later prompts have only run on the tiffin card.** Nothing tests yet whether the five assumptions are the right ones.
- **A test can miss its assumption.** In the last tiffin report, the first assumption is about paying ₹2,600 upfront, but its test lets people pay after a week.
- **An interview question can still assume too much.** The fifth one asks what was on their mind when the lunch reached them, as if it had been delivered. The prompt forbids that. We added no word check, because the one for "would" did more harm than good.
- **The M1 gate stays failed, and M2 stays closed** until the owner decides otherwise. A founder can put the same question to any chatbot, so this change makes a run cheaper, but it is no reason yet to build a web app.

### How the merging was to be checked

Fixed before the first real call. `tests/try_the_merge.py`, in the history at `b443c82`, used the direct lists of the three offers, which were marked before merging existed.

1. **Nothing real gets lost.** The merged list still shows 7 real objections on solar, 9 on millet and 10 on the cup.
2. **Nothing gets mixed up.** No concern holds two different real objections.
3. **It has to merge.** On each offer the first list names one real objection twice, and no merging can take that out. At most two more repeats of real objections may be left. Without this rule, a merge that does nothing would pass.
4. **Claude reads every concern with two or more lines.** 28 of the 90 lines match no real objection, so the numbers cannot show if one of those disappears into another concern.
5. **The prompt may change on solar only.** Millet and the cup are then looked at once. If one of them fails, we say so and do not tune on it. The report then shows the other wordings under each concern, so that nothing is hidden.

### What the check showed (28 December 2026)

**It failed on all three offers and then on a real report, so the merging is gone.** On solar we tried four versions of the prompt, once each:

| What the model was asked | Concerns left from 30 lines | Real objections hidden | Concerns that mix two real ones | Repeats left (at most 3) |
|---|---|---|---|---|
| 1. What would settle each new line, and which earlier line that also settles | 11 | 1 | 1 | 1 |
| 2. The same, but first what would settle each line of the first list | 10 | 2 | 2 | 1 |
| 3. Like the judge: the closest line, what would settle it, and same or not | 12 | 1 | 1 | 2 |
| 4. First what would settle every listed line, then what that leaves open for the new one | 20 | 1 | 1 | 6 |

- **The same mistake every time on solar.** "Making a large bank transfer to an unknown company feels risky, and families fear losing their money to fraud" went under "Making a large bank transfer upfront is harder to manage than small monthly EMIs". So the study's "I do not know which solar company I can trust" was hidden.
- **Why it happens.** The model goes by the topic. In version 3 it wrote a change that covers both, "secure payment methods or small monthly EMIs". In version 4 it fell into a rhythm: ten times "nothing is left open", and then ten times "they still worry".
- **Why we stopped.** A fifth version would be fitted to this one pair. And this kind of question is not answered reliably enough: in the evaluation, the judge agreed with the marks on 204 of 270 lines, and it found a match for 23 of the 103 lines that have none.

Version 1 was the simplest, and no other did better. So we looked at the other two offers once, with version 1:

| Offer | Concerns left from 30 lines | Real objections hidden | Concerns that mix two real ones | Repeats left (at most 3) |
|---|---|---|---|---|
| Millet | 13 | 1 of 9: "I do not like the taste" | 2 | 1 |
| Cup | 17 | 1 of 10: "It could give me an infection" | 1 | 1 |

- **Showing every line under its group was not enough.** That is what rule 5 had planned, and we built it first. Then the first real tiffin report put both "Price is too high" lines under "Trust in daily food hygiene", although the model had just written "Lower price" as what would settle them. So the price had no heading, was missing in the terminal, and none of the five assumptions was about it. A line under the wrong heading is as good as lost.
- **Shared words cannot merge the lines either.** With a limit that kept different worries on solar apart, 7 repeats of real objections were left there, and the tiffin lines still made 22 headings. So code uses them for the order only.
- **We did not try a new question,** such as "what else?" with the first list in view. The question we have is the only part that was tested on kept-back offers, and none of those are left.

### The tiffin report after that (28 December 2026)

- **The price is now the first assumption,** and all five are about different worries.
- **The links to the concerns are incomplete.** The assumption about paying upfront leaves out both lines on getting money back, and "No Sunday delivery" is linked to the one about the fixed menu. So they are a help for finding lines, and nothing else depends on them.
- **The tests became concrete.** At first, four of five asked what people "would" do. The prompt now shows the difference with an example.
- **A check that refused the word "would" is gone again.** It threw away a good list of five because of one sentence, "instead of asking what they would do". For the interview questions the brief asks for that rule, and there it stays, with standard questions to fall back on.
- **Cost:** about ₹0.14 with GST for a whole run, counting every call of the last report as if nothing had been saved before. All the real calls of 28 December, for the checks and four tiffin reports, cost ₹0.59 of the approved ₹1.

## M2: the web app (28 December 2026)

The owner asked Claude to keep going and to decide the next steps alone. The gate of M1 is still failed, and nobody has declared it passed.

- **Why the web app:** it is the next step in the brief, and without it only people who use a terminal can try Baithak. Claude had advised to try the tool with two or three founders first. That advice stands, and this makes it easier.
- **It runs on the owner's computer only.** It listens on 127.0.0.1, so other devices cannot open it. That is why it has no login. The brief asks for a login, a cost cap for each user and rate limits before it goes online, and for the owner's OK.
- **What still needs the owner's OK:** new spending beyond single normal runs, going online, and contact with anyone.

### What it does

A founder fills in the idea, checks how the AI will hear it, makes the report and notes what five real people said. These are the pages the brief lists for M2, and nothing more. The rehearsal is the same code as `baithak run`.

- **Plain files, no database.** Each idea has a folder in `data/ideas/`, which git ignores. The replies that were paid for are in there too, because they contain the founder's text. So deleting the folder deletes everything.
- **One piece of paid work at a time**, for at most ₹2. A report should cost less than ₹0.18. If something stops it, the page says why. The next try only pays for what is missing.
- **Vague answers cost nothing.** The questions about a vague card now know their field, so the page shows them next to it.
- **No dead end.** If the AI cannot put the idea in plain words, or there is no key, the founder's own words are used.
- **An expired price list or a missing key is shown before anyone types.** The prices in `config/prices.yaml` end on 31 December 2026, so this will happen soon.
- **An example report without a key.** It is the real run on the fictional tiffin of 28 December 2026.
- **`today_they` is not in the form,** because a run never uses it.

### Notes on real people

- Saved only with a tick for consent, which the server checks and not only the page. The page gives a sentence to say first, in the language of the card.
- The sentence says what the notes are for, that they have no name, and that people can have them deleted. It covers notes on that computer and nothing more. If M4 wants a model to read them, people must be asked for that.
- Phone numbers, emails, UPI ids and the names the founder lists are taken out before saving. The list of names is not kept. Names that the founder forgets to list do stay in, so the page asks to leave them out.
- Each note has its time, so that the founder can find it if that person wants it deleted.
- Objections are saved one by one, in people's own words. M4 can compare them with the report later. The app does not do that yet.

### Without a login

Any website open in the same browser could try to send forms to a local server. So Baithak answers only to its own two names, 127.0.0.1 and localhost, refuses every form that did not come from its own pages, and cannot be put in a frame. Pages are not kept in the browser's cache, so deleted notes do not come back with the back button.

### Small choices

- **FastAPI, Jinja and htmx,** as the brief says. htmx 2.0.11 is only used for the progress, and everything else is plain forms. `httpx2` is only for the tests, because Starlette's test client now asks for it.
- **The look:** a room washed with neel and a striped dhurrie, with a rule that means something. Dashed red is what the AI imagines about customers. Solid green is what to do with real people, and what they said. The AI writes the tests and the questions too, so the report and the page for people both say so.
- **The typeface** is Anek, for Latin letters. Hindi text uses the font of the device, which saves 254 KB. The rupee sign and the name of the app in Hindi come from a small file cut with `pyftsubset anek-devanagari-devanagari-standard-normal.woff2 --text="₹बैठक" --layout-features='*' --flavor=woff2`, from `@fontsource-variable/anek-devanagari` 6.0.0.

### What was checked, and what was not

- 45 tests for the web app. To see whether they notice, 27 safeguards were taken out one at a time. For 26 of them a test failed. Without the last one, which stops paid work when the app closes, the tests never ended.
- Every page was looked at in Chrome at phone width (390 pixels), and some at desktop width and as a print.
- The real command and the real Sarvam client ran against a pretend Sarvam server on the same computer.
- The real tiffin report was made through the pages from saved replies. Building all this cost ₹0.
- **Not checked:** a real phone, Safari and Firefox, a new idea with the real AI through the pages, and any founder. The gate of M2 is **not evaluated**.

## The front page on GitHub (28 December 2026)

The owner asked for a good README, like the one of MiroFish. So it has the same order: a picture, a line on what it is, badges, two languages, an overview, a tour, screens, how it works and a quick start. The words and pictures are our own.

- **What is different on purpose:** MiroFish's page says it can predict anything. Ours says that it predicts nothing, and that the simulated crowd lost our test. That is near the top, with the numbers further down.
- **The tour is the real app.** It ran in an empty folder with the made-up tiffin idea. The replies were the saved ones of real runs, and every other question was refused, so it cost nothing. It is played back faster, and says so.
- **"Simulated" is inside every picture** that shows what the AI wrote about customers, because pictures get shared without their page.
- **The Hinglish page is short.** It has what a founder needs to start, and links to the English one for the rest.
- **How to test your own business** moved to `docs/evaluation.md`, and a whole real report is in `docs/example-report.md`.
- **Tests on GitHub.** The badge shows the last run. The tests need no key and also pass after the prices expire.
- **All rights reserved,** as for the owner's other work. `LICENSE` lists what belongs to others.
- **The repository is public since 29 December 2026,** by the owner's decision. Before that, all commits and the test logs were searched for keys, private files and personal details, and there were none. The app itself is still not online: everyone runs it on their own computer.
