# Baithak

A rehearsal room for Indian founders. Describe an idea and its price. Baithak lists what customers may object to, the riskiest assumptions with a cheap test for each, and five questions to ask real people.

**It is not a fortune teller.** A language model writes all of it, and nobody real is asked. You get things to check, never a sales prediction.

## Your first report

You need [uv](https://docs.astral.sh/uv/getting-started/installation/) and a [Sarvam API key](https://indus.sarvam.ai/key-management).

```
git clone git@github.com:anugrah55/baithak.git
cd baithak
uv sync
cp .env.example .env      # then open .env and add your key
uv run baithak web        # opens in your browser
```

Describe your idea, check how the AI will hear it, and make the report. That costs about ₹0.14 and takes about ten seconds. The page shows its estimate first. Without a key you can still read the example report.

![Four pages at phone size: the idea form, the start of a report with its red label "Simulated", the list of what may put people off, and the page for asking five real people](docs/web.webp)

A report has:

- the five riskiest assumptions, with a cheap test for each
- everything the model named when it was asked three times for the ten likeliest objections
- five questions about what people really did last time, and whom to ask
- what the report cannot tell you

The last page is for talking to those people. It has the five questions, a sentence that asks for consent, and room for your notes. Print it to take it along.

On every page, a dashed red edge marks what the AI imagines about customers. A solid green edge marks what to do with real people, and what they told you. The tests, the questions and the tip on whom to find come from the AI too.

The pages run on your computer only. There is no login, so they are not made for the internet or for other devices in your network.

This is from a real run on 28 December 2026, shortened:

> **SIMULATED. This is not market research.**
>
> **Five risky assumptions to test first**
>
> 1. **Office-goers living away from family are willing to pay ₹2,600 per month upfront via UPI for a home-cooked lunch tiffin.**
>    - Why it is risky [simulated]: The concerns say the price feels too high compared to local dabba or basic home cooking, and monthly upfront payment blocks cash flow with no easy way to pause or stop.
>    - Cheapest test: Offer the tiffin to a few office-goers today for one week with payment only at the end of the week and see who pays.
>
> **What may put people off [simulated]**
>
> - **C. Price is too high for daily lunch.** Paying ₹2,600 a month feels expensive compared to local dabba services or eating at nearby messes, straining a tight bachelor budget.
> - **D. Price is too high for daily food.** Paying ₹2,600 a month feels like a waste when they could cook a basic dal-roti at home for much less.
>
> **Ask 5 real people**
>
> 1. Last time jab office ke liye lunch ki zaroorat padi, toh aapne kya kiya tha?

## In a terminal

`uv run baithak run ideas/dabba.yaml` makes the same report as a file. Add `--dry-run` to see only the estimate, which needs no key.

For your own idea, copy [`ideas/dabba.yaml`](ideas/dabba.yaml) and change it. If a field is too vague, such as a price without a unit, Baithak asks about it before it spends anything. The pages do the same.

The first run also writes `<card>.prepared.yaml` next to the card. It holds the offer in plain words, as the model hears it. Read it, and change it if it is wrong. The model never sees your `today_they`. Your `want_to_learn` only shapes the interview questions, which are written in the card's `language`.

## Commands

| Command | What it does |
|---|---|
| `baithak web` | Opens Baithak in your browser: the idea, the report and your notes on real people |
| `baithak check` | Three small real calls to test your key and the models, for about ₹0.07 |
| `baithak run <card>` | Finds likely objections and writes a report |
| `baithak people` | Downloads the simulated people, about 0.4 GB. Only `eval` needs them |
| `baithak baseline <card>` | Makes the two lists that `eval` compares the simulated people with |
| `baithak eval eval/<business>/` | Compares simulated people and both lists with what real people objected to |
| `baithak forget eval/<business>/` | Deletes a business and everything Baithak wrote about it |

Start each one with `uv run`. Those that cost money take `--max-cost`, and all of them except `web` take `--dry-run`.

## What it costs

- Every paid command shows an estimate first. It stops before a call that could pass `--max-cost`, which is in rupees and includes GST.
- In the web app the limit is ₹2 for each report, unless you start it with another `--max-cost`. It makes one report at a time.
- Running the same thing again is free, because replies are saved in `runs/saved-replies/`, or in the idea's own folder in the web app. In a terminal, use `--run 2` for new lists.
- Prices are in `config/prices.yaml` with an end date. After that date, paid calls stop until someone checks them. The current ones end on 31 December 2026.
- Each call is logged in `calls.jsonl` with its prompt, reply, time, tokens and cost.

## Does it work?

**One direct question beat the top ten of 60 simulated people, but it still misses things.** Baithak used to ask those people. On 27 December 2026 we compared their ten likeliest objections with what real people said in published studies. One direct question to the same model found more, for ₹0.02 instead of about ₹1.20.

| Real objections among ten guesses, average of three runs | Simulated people | Asking once | 60 answers without personas |
|---|---|---|---|
| Millet flour, East Delhi (of 10) | 3.7 | 7.3 | 4.0 |
| Menstrual cup, Lucknow (of 13) | 5.0 | 5.7 | 5.3 |
| Rooftop solar, East Delhi (of 14, used for tuning) | 4.3 | 5.3 | 3.3 |

Many separate answers repeat the same few reasons, such as the price. One question that asks for ten different reasons covers more. The simulated people also repeated what their description said, so our own assumptions came back as findings.

So a run now asks the direct question three times. Together, the three lists held 9 of the 10 real objections to the flour, 10 of 13 to the cup and 7 of 14 to solar. That is 30 guesses and not ten, so it does not compare with the table.

**The report repeats itself, on purpose.** The three lists overlap, so we let the model group the lines that mean the same. That failed on all three offers and on the tiffin, where it put "Price is too high" under hygiene. So every line stays, and similar ones only stand next to each other.

Claude chose the studies and marked the matches. Nobody independent has checked them, and the model may have read the studies. The rules, the limits and what we changed are in [DECISIONS.md](DECISIONS.md).

### Test it on your own business

`baithak eval` compares three things with what real people said: simulated people, asking once, and the same number of answers without personas. It needs the simulated people, so run `uv run baithak people` first. English cards need `uv run baithak people english`.

1. Make a folder in `eval/` with `idea.yaml`, which must not give away any of the real objections.
2. Before you see any output, list what people objected to in `real_objections.yaml`:

   ```yaml
   consent: yes                 # they agreed to this use, and to an AI service reading it without names
   used_for: tuning             # tuning for the first business, final for those you keep back
   names_to_remove: [ ]         # names of people or shops that appear below
   objections:
     - one line for each separate objection
   ```

   If you did no interviews and use what a study or a public page says, give links instead of `consent`:

   ```yaml
   public_sources: [https://example.org/a-study]
   ```

   Start the folder's name with `public_` then. Git keeps those folders and ignores all others. Write the objections in your own words, without names or handles.

3. Run `uv run baithak eval eval/<business>/` twice. The first time it only makes the pitch and the filters, so that you can check them. The second time it makes the comparison. Both times it shows the cost and asks before it starts.
4. Fill in the sheet it writes, and run the same command again for free. The scores stay hidden until then. One row in five is enough on the business you tune on. On a business you kept back, fill in all 90, because the marks decide there. If somebody else fills it in, they put their name in the last column.

The gate passes only if the simulated people beat both others on every business that was kept back. It needs at least two real businesses.

The marks made by hand decide, and not the judge, which is a model that matches guesses to real objections. On the two kept-back offers it agreed with 85 of 122 matches and saw 10 that were not there.

## Privacy

In the web app:

- **Your idea goes to Sarvam**, the AI service. **Your notes on real people do not.** They stay in `data/ideas/` on your computer, and no AI reads them.
- **Notes need consent.** Baithak saves them only if you tick that the person agreed. It takes out phone numbers, emails, UPI ids and the names you list, and does not keep that list.
- **Deleting:** you can delete the notes on one person, or an idea with its reports, paid replies and notes.

When you test Baithak on your own business with `baithak eval`:

- **Ask first.** Before an interview, tell people what you are testing, that you will note their objections without their name, that an AI service will read those notes, and that they can ask you to delete them.
- **Baithak never opens your interview notes.** It sends only the lines in `real_objections.yaml`. Phone numbers, emails, UPI ids and the names you list are taken out on your computer first.
- **Sarvam keeps what you send** until you change that in your [data policy settings](https://indus.sarvam.ai/settings/workspace/data-policy). Set Model APIs to "No retention" before you evaluate. It does not remove what was stored earlier.
- **Deleting:** `baithak forget` deletes a business from your computer. It cannot delete backups, or copies at Sarvam.
- **Out of git:** `.env`, `data/`, `runs/`, and everything in `eval/` except folders that start with `public_`. Baithak refuses interview material in those. The key is read only from `.env`, never from your shell.

These steps are meant to follow India's Digital Personal Data Protection Act, 2023. They are not legal advice.

## Work on the code

```
uv run pytest                     # runs offline
uv run ruff check .
uv run ruff format --check .
```

- `config/` has the models, limits, prices and word lists. None of these are written in the code.
- `src/baithak/llm/` has everything that talks to a model.
- `src/baithak/objections.py` asks for likely objections and puts them in order. `rehearse.py` runs it all, and `report/` writes it up.
- `src/baithak/spending.py` is the only way to spend money, for the terminal and the web app.
- `src/baithak/web/` has the pages. `app.py` has the routes, `ideas.py` the files, and `desk.py` does the paid work.
- `src/baithak/evals/` has the baselines, the judge and the scoring.
- `src/baithak/personas/` and `simulate/` have the simulated people, whom only an evaluation asks.
- [DECISIONS.md](DECISIONS.md) says what was chosen and why. [CLAUDE.md](CLAUDE.md) has the rules every change must follow.

## Credit

The simulated people in `baithak eval` are based on [Nemotron-Personas-India](https://huggingface.co/datasets/nvidia/Nemotron-Personas-India) by NVIDIA, licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Names and hints of religion or caste were removed, and money details were added. The base spending figures come from MOSPI's [Household Consumption Expenditure Survey 2023-24](https://mospi.gov.in/sites/default/files/publication_reports/Final_Report_HCES_2023-24L.pdf). Everything else about money is assumed.

The web app uses [htmx](https://htmx.org) (Zero-Clause BSD) and the typeface [Anek](https://github.com/EkType/Anek) by Ek Type ([SIL Open Font License 1.1](src/baithak/web/static/fonts/OFL.txt)). Both are in this repository, so no page loads anything from another website.
