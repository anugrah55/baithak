# Baithak

A rehearsal room for Indian founders. Describe an idea, a price or a message, and about 60 simulated Indian people tell you what they doubt. Then you check those doubts with real people.

**It is not a fortune teller.** Everything the crowd says is simulated. You get objections and questions to test, never a sales prediction.

## Your first report

You need [uv](https://docs.astral.sh/uv/getting-started/installation/) and a [Sarvam API key](https://indus.sarvam.ai/key-management). With a key in hand, this takes about five minutes.

```
git clone git@github.com:anugrah55/baithak.git
cd baithak
uv sync
cp .env.example .env                    # then open .env and add your key
uv run baithak people                   # downloads the simulated people once, about 0.4 GB
uv run baithak run ideas/dabba.yaml     # asks 60 of them, for about ₹1.30
```

The last command shows its estimate and who is being asked, and then writes a report. Its summary looks like this, from a real run on the fictional tiffin card:

```
What put them off [simulated]
  A. Price is too high: 39 of 60 simulated people (29 of 48 in the target)
  B. Lack of menu variety: 20 of 60 simulated people (18 of 48 in the target)
  C. Unfamiliar payment method: 17 of 60 simulated people (13 of 48 in the target)
```

`report.md` also has the five riskiest assumptions with a cheap test for each, labelled quotes, and five questions to ask real people. Treat the counts as rough: sorting the same answers again can move them by several people.

To look around first, add `--dry-run`. That needs no key and no download, and makes no calls.

## Your own idea

Copy [`ideas/dabba.yaml`](ideas/dabba.yaml) and change it. If a field is too vague, such as a price without a unit, Baithak asks about it before it spends anything.

The first run also writes `<card>.prepared.yaml` next to the card. It holds the neutral pitch that people hear, and the filters that decide who is in your target. Read it, and change it if it is wrong. Your hopes, your `today_they` and your `want_to_learn` never reach the simulated people.

If you ask for Hindi or Hinglish where it is not the everyday language, Baithak suggests English. English cards need `uv run baithak people english` first.

## Commands

| Command | What it does |
|---|---|
| `baithak check` | Three small real calls to test your key and the models, for about ₹0.07 |
| `baithak people` | Downloads the simulated people |
| `baithak run <card>` | Asks people and writes a report |
| `baithak baseline <card>` | Looks for objections without simulated people, to see what the people add |
| `baithak eval eval/<business>/` | Compares all three with what real people objected to |
| `baithak forget eval/<business>/` | Deletes a business and everything Baithak wrote about it |

Start each one with `uv run`. Those that cost money take `--dry-run` and `--max-cost`.

## What it costs

- Every paid command shows an estimate first. It stops before a call that could pass `--max-cost`, which is in rupees and includes GST.
- Running the same thing again is free, because replies are saved in `runs/saved-replies/`. Use `--run 2` for new people.
- Prices are in `config/prices.yaml` with an end date. After that date, paid calls stop until someone checks them. The current ones end on 31 December 2026.
- Each call is logged in `calls.jsonl` with its prompt, reply, time, tokens and cost.

## Does it work?

**Not better than simply asking.** On 27 December 2026 we compared it with objections that real people gave in published studies. One direct question to the same model found more of them, for ₹0.02 instead of about ₹1.20.

| Real objections found, average of three runs | Simulated people | Asking once | 60 answers without personas |
|---|---|---|---|
| Millet flour, East Delhi (of 10) | 3.7 | 7.3 | 4.0 |
| Menstrual cup, Lucknow (of 13) | 5.0 | 5.7 | 5.3 |
| Rooftop solar, East Delhi (of 14, used for tuning) | 4.3 | 5.3 | 3.3 |

Many separate answers repeat the same few reasons, such as the price. One question that asks for ten different reasons covers more. The simulated people also repeat what their description says: most of those told that elders decide on spending gave that as an objection. So use a report as a list of questions, and ask a model directly as well.

Claude chose the studies and marked the matches. Nobody independent has checked them yet. The rules, limits and next steps are in [DECISIONS.md](DECISIONS.md).

### Test it on your own business

`baithak eval` compares three things with what real people said: the simulated people, asking once, and the same number of answers without personas.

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
- `src/baithak/personas/` picks people, cleans their texts and adds the assumed money details.
- `src/baithak/simulate/` asks them and groups what they say. `report/` writes it up.
- `src/baithak/evals/` has the baselines, the judge and the scoring.
- [DECISIONS.md](DECISIONS.md) says what was chosen and why. [CLAUDE.md](CLAUDE.md) has the rules every change must follow.

## Credit

The simulated people are based on [Nemotron-Personas-India](https://huggingface.co/datasets/nvidia/Nemotron-Personas-India) by NVIDIA, licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Names and hints of religion or caste were removed, and money details were added. The base spending figures come from MOSPI's [Household Consumption Expenditure Survey 2023-24](https://mospi.gov.in/sites/default/files/publication_reports/Final_Report_HCES_2023-24L.pdf). Everything else about money is assumed.
