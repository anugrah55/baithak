# Baithak: rules for every session

Baithak is a rehearsal room for Indian founders. It shows likely objections and questions to test with real people. It never predicts sales. These rules come from sections 0, 6, 8 and 9 of the owner's build brief. `DECISIONS.md` records what was chosen and why.

## How we work

- Plan first, then wait for the owner's OK before writing code.
- One milestone at a time: M0 base, M1 card to report plus evaluation, M2 web app, M3 extra simulations, M4 real interviews. At the end of each, show it running, what it cost and what is uncertain. Do not start the next one without the owner's OK.
- Check current docs before using a library or API. If they disagree with the brief, follow the docs and tell the owner.
- Never invent data: no made-up customers, interview notes, market figures or test results. Ask for anything only the owner can provide.
- Keep it small. Add no framework, database or service the current milestone does not need.

## Evaluation: the gate for M1

The question: does asking many personas find real objections better than just asking the model?

- **Inputs:** `eval/<business>/` holds `idea.yaml` and `real_objections.yaml`. The real objections are written before anyone sees model output, and the card must not contain them. They come from the owner's interviews or, by the owner's decision of 27 December 2026, from public sources. Those are in `eval/public_*/`, which git keeps.
- **Three systems**, each returning a ranked top 10 in the same format:
  - Swarm: the full pipeline.
  - Baseline A, just ask: one strong `sarvam-105b` call for the 10 objections Indian customers are most likely to raise.
  - Baseline B, no personas: the same pipeline, model, number of calls and grouping, with the persona and money layers removed.
- **Judging:** the judge is not told which system wrote what. A match is the same concern, not merely the same topic. Each real objection counts once. On a business that was not tuned on, every row is marked by hand. Claude may do that for public sources, but only from the sheet: until all rows are marked, do not open the evaluation file, saved replies or call log, and do not run the card in any other way. The owner spot-checks at least 20%.
- **Report:** recall@10, precision@10, and unmatched items the owner marks as worth asking anyway.
- **Runs:** three fresh runs per system. Show the mean and the range.
- **Tuning:** tune prompts on business 1 only. Do not touch the others until the final comparison. For the public sources, only the three changes listed in `DECISIONS.md` are allowed.
- **Pass:** the swarm's mean recall@10 beats both baselines on every business not tuned on. This is a direction, not proof.
- **Fail:** stop, say so plainly and suggest changes. Do not start M2, and do not change the scoring to make it pass.
- **Result on 27 December 2026: failed.** The swarm lost to both baselines on both kept-back offers. The reasons and suggestions are in `DECISIONS.md`.
- **Why M2 exists although the gate failed:** on 28 December 2026 the owner asked Claude to keep going and to decide the next steps alone. Claude then chose the web app. The gate is still failed. M2 runs on the owner's computer only. Putting it online needs a login, a cost cap for each user, rate limits and the owner's OK.
- **What changed then, by the owner's decision:** `baithak run` asks the model directly, three times, and shows every line under its own heading. Never let a model merge, group or drop lines: when it did, it hid a real objection on all three offers, and "too expensive" on the tiffin. The simulated people are only in `baithak eval`. Give them no other job without a test on new studies.
- **No notes yet:** use fixtures whose names start with `FAKE_` and report the gate as **not evaluated**.

The scoring details fixed before any results are in `DECISIONS.md`. Before an evaluation, or any other batch of runs, show the total estimate and wait for the owner's OK.

## The web app (M2)

- It listens on 127.0.0.1 only and has no login. Never open it to a network, and never deploy it, without a login, a cost cap for each user, rate limits and the owner's OK.
- It can spend money and delete notes, so it refuses other host names, forms from other websites and frames. Keep the tests for that.
- Notes on real people are in `data/ideas/<idea>/interviews/`. Never open them yourself, and never send them to a model. People agreed to notes on that computer and to nothing more, so M4 needs a new question for consent.
- Everything about an idea stays in its folder, paid replies included. Then deleting the folder deletes all of it.
- A dashed red edge marks what the AI imagines about customers. A solid green edge marks what to do with real people, and what they said. The AI writes some of that too (cheapest tests, whom to find, questions), so the page must say who wrote it. Green never means that something is true.
- The report's label, headings and limits are in `report/words.py`, for the text file and the page alike. The page shows every line, as the file does.
- Pages load nothing from other websites. They work without JavaScript, which only adds the live progress and small helps.
- Its gate, "a founder can use it without my help", is **not evaluated**. No founder has tried it.

## Hard rules

- Simulated quotes are always labelled as simulated, exports included. Build nothing that produces testimonials or reviews, or that removes the label.
- Nothing is ever sent to real people: no WhatsApp, SMS or email integration.
- Interview notes need consent. Strip names, phone numbers and emails locally before any model call, keep notes out of git, provide a delete command, and follow India's Digital Personal Data Protection Act, 2023.
- Do not open interview notes in `eval/` yourself. Reading them in a coding session also sends them to a model. Work with `FAKE_` data, public sources, or results the owner chose to share.
- Credit Nemotron-Personas-India (CC BY 4.0) in the README and in the footer of every report that uses the simulated people. The report of `baithak run` no longer does.
- Keys live in `.env`; commit only `.env.example`. Use only the keys there, never ones from the shell or elsewhere on this machine. Never print a key, open `.env`, or ask for a key in chat.

Two more from the rest of the brief: never use religion or caste to select, describe or predict anyone, and never copy MiroFish code into this repo (it is AGPL-3.0).

## Engineering

- Unit tests cover sampling, the money layer, cost maths, parsing, counting and scoring. Tests use the fake model client and never touch the network.
- With no API key, build against the fake client and say what is needed.
- Small commits with clear messages. Record choices in `DECISIONS.md`.
- The README takes a new person from clone to first report in five minutes. `README.hinglish.md` is the short version, so change both when the start, the price or a limit changes.
- Any picture that shows what the AI wrote about customers has the word "simulated" inside the picture. Take pictures only of the made-up tiffin, never of an idea or a note in `data/`.
- GitHub runs the tests on every push (`.github/workflows/test.yml`), without a key.
- The repository is public, with its whole history. Commit nothing that strangers may not read, and do not quote the owner's messages.

```
uv run pytest                    # offline tests
uv run ruff check . && uv run ruff format --check .
uv run baithak check --dry-run   # what the real check would cost, no key needed
uv run baithak check             # a few small real calls
uv run baithak run ideas/dabba.yaml --dry-run
uv run baithak web               # the web app, on this computer only
uv run python tests/try_the_judge.py   # paid, about ₹0.50, so ask first; for changes to the judge
```
