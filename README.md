<div align="center">

<p><img src="docs/banner.webp" width="100%" alt="Baithak, a rehearsal room for Indian founders. A steel tiffin box with the word idea stands on a low table. Around it, dashed red bubbles ask questions. Five glasses of chai wait on a striped rug, one for each real person to ask."></p>

**Practise the hard questions here, before a real customer asks them.**

<em>Pehle baithak, phir bazaar.</em>

<a href="https://github.com/anugrah55/baithak/actions/workflows/test.yml"><img src="https://github.com/anugrah55/baithak/actions/workflows/test.yml/badge.svg" alt="tests"></a>
<img src="https://img.shields.io/badge/python-3.11%2B-24408e?logo=python&logoColor=white" alt="Python 3.11 or newer">
<img src="https://img.shields.io/badge/one_report-about_%E2%82%B90.14-17684a" alt="One report costs about ₹0.14">
<img src="https://img.shields.io/badge/runs_on-your_own_computer-4a5872" alt="Runs on your own computer">
<img src="https://img.shields.io/badge/sales_predictions-none-b3261e" alt="It makes no sales predictions">

**English** · [Hinglish](README.hinglish.md)

[Quick start](#-quick-start) · [Example report](docs/example-report.md) · [Does it work?](#-does-it-work) · [Why it is built this way](DECISIONS.md)

</div>

## ⚡ Overview

A *baithak* is a room where people sit down together and talk. This one is for first-time founders in India. Describe an idea and its price, and find out what to check with real people.

> **You give:** what you sell, the price, the city and who needs it.
>
> **You get:** five risky assumptions with a cheap test for each, up to 30 possible objections, and five questions to ask real people in Hinglish, Hindi or English.

**It is not a fortune teller.** A language model writes all of it, and nobody real is asked. You never get a sales forecast or a line like "70% will buy". What the AI imagines about customers is always marked as simulated.

**We tested a simulated crowd, and it lost.** Sixty simulated customers found fewer real objections than one direct question to the same model. So Baithak asks the direct question. [See the numbers](#-does-it-work).

## 🎬 Tour

<div align="center">

<p><img src="docs/tour.webp" width="100%" alt="A tour in five steps: write down the idea, check the wording, make the report, see what may put people off (marked as simulated), then ask five real people."></p>

<sub>The real app with a made-up tiffin business. The replies are the model's own, saved from a real run and played back faster.</sub>

</div>

## 📸 Screens

<table>
<tr>
<td width="25%"><img src="docs/screen-idea.webp" alt="The form for the idea: its name, what a customer gets, the price and who needs it"></td>
<td width="25%"><img src="docs/screen-report.webp" alt="The start of a report with its red label: Simulated. This is not market research."></td>
<td width="25%"><img src="docs/screen-objections.webp" alt="The list of what may put people off, marked as simulated, with a dashed red edge"></td>
<td width="25%"><img src="docs/screen-people.webp" alt="The page for asking five real people: whom to find, how to ask and what to say first"></td>
</tr>
<tr>
<td align="center"><b>Your idea</b></td>
<td align="center"><b>The report</b></td>
<td align="center"><b>Likely objections</b></td>
<td align="center"><b>Five real people</b></td>
</tr>
</table>

On every page, a dashed red edge marks what the AI imagines about customers. A solid green edge marks what to do with real people, and what they told you. The tests, the questions and the tip on whom to find come from the AI too.

Read the whole [example report](docs/example-report.md).

## 🔄 How it works

1. **You write down the idea.** If something is vague, such as a price without a unit, Baithak asks about it before it spends anything.
2. **The AI puts it in plain words.** Praise such as "best" or "tasty" goes out. You check the wording and can change all of it.
3. **It asks for objections, three times.** Each time it wants the ten likeliest, without seeing its earlier lists. Baithak does not merge the lists, because the model hid real objections when it was allowed to. It leaves out only lines about religion, caste or community, and says how many.
4. **It picks what to test first.** Five things that have to be true, why each is risky, and a cheap test for this week.
5. **You ask five real people.** You get a tip on whom to find, a sentence that asks for consent, and five questions about what they really did last time. Your notes stay on your computer, and no AI reads them.

## 🚀 Quick start

| You need | What for |
|---|---|
| [uv](https://docs.astral.sh/uv/getting-started/installation/) | It installs Python and everything else |
| A [Sarvam API key](https://indus.sarvam.ai/key-management) | The AI model. You can read the example report without a key |

```bash
git clone https://github.com/anugrah55/baithak.git
cd baithak
uv sync
cp .env.example .env      # then open .env and add your key
uv run baithak web        # opens in your browser
```

A new report takes about ten seconds and costs about ₹0.14. The page shows its estimate first.

> [!IMPORTANT]
> The prices in `config/prices.yaml` are valid until 31 December 2026. After that, Baithak makes no paid calls until someone checks Sarvam's price list and updates that file.

The pages run on your computer only. There is no login, so they are not made for the internet or for other devices in your network.

## 🧪 Does it work?

**One direct question beat the top ten of 60 simulated people, but it still misses things.** Baithak used to ask those people. On 27 December 2026 we compared their ten likeliest objections with what real people said in published studies. One direct question to the same model found more, for ₹0.02 instead of about ₹1.20.

| Real objections among ten guesses, average of three runs | Simulated people | Asking once | 60 answers without personas |
|---|---|---|---|
| Millet flour, East Delhi (of 10) | 3.7 | **7.3** | 4.0 |
| Menstrual cup, Lucknow (of 13) | 5.0 | **5.7** | 5.3 |
| Rooftop solar, East Delhi (of 14, used for tuning) | 4.3 | **5.3** | 3.3 |

Many separate answers repeat the same few reasons, such as the price. One question that asks for ten different reasons covers more. The simulated people also repeated what their description said, so our own assumptions came back as findings.

So a run now asks the direct question three times. Together, the three lists held 9 of the 10 real objections to the flour, 10 of 13 to the cup and 7 of 14 to solar. That is 30 guesses and not ten, so it does not compare with the table.

**What we do not know yet**

- Claude chose the studies and marked the matches. Nobody independent has checked them, and the model may have read the studies.
- No founder has tried the app yet.
- Reports repeat themselves, on purpose. The three lists overlap, and Baithak does not merge them.

The rules, the limits and what we changed are in [DECISIONS.md](DECISIONS.md). You can also [test it on your own business](docs/evaluation.md).

## 💸 What it costs

- Every paid step shows an estimate first. It stops before a call that could pass its limit, which is in rupees and includes GST: ₹2 for each report in the web app and ₹20 for a run in a terminal, or what you set with `--max-cost`.
- Replies you paid for are saved, so running the same thing again is free. In a terminal, use `--run 2` for new lists.
- Each call is logged in `calls.jsonl` with its prompt, reply, time, tokens and cost.

## 🔒 Privacy

- **Your idea goes to Sarvam**, the AI service. Sarvam keeps what you send until you set Model APIs to "No retention" in your [data policy settings](https://indus.sarvam.ai/settings/workspace/data-policy). That does not remove what was stored earlier.
- **Your notes on real people do not go anywhere.** They stay in `data/ideas/` on your computer, and no AI reads them.
- **Notes need consent.** Baithak saves them only if you tick that the person agreed. It takes out phone numbers, emails, UPI ids and the names you list, and does not keep that list.
- **You can delete** the notes on one person, or an idea with its reports, paid replies and notes.
- **Your key** is read only from `.env`, never from your shell. Git ignores `.env`, `data/` and `runs/`.

These steps are meant to follow India's Digital Personal Data Protection Act, 2023. They are not legal advice.

## ⌨ In a terminal

`uv run baithak run ideas/dabba.yaml` makes the same report as a file. Add `--dry-run` to see only the estimate, which needs no key.

For your own idea, copy [`ideas/dabba.yaml`](ideas/dabba.yaml) and change it. The first run also writes `<card>.prepared.yaml` next to the card. It holds the offer in plain words, as the model hears it. Read it, and change it if it is wrong. The model never sees your `today_they`. Your `want_to_learn` only shapes the interview questions, which are written in the card's `language`.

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

## 🧰 Work on the code

```bash
uv run pytest                     # runs offline, needs no key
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

## 📄 Credits and rights

- The idea of asking a simulated crowd comes from [MiroFish](https://github.com/666ghj/MiroFish). Baithak uses none of its code, and the two projects are not connected.
- The simulated people in `baithak eval` are based on [Nemotron-Personas-India](https://huggingface.co/datasets/nvidia/Nemotron-Personas-India) by NVIDIA, licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Names and hints of religion or caste were removed, and money details were added.
- The base spending figures come from MOSPI's [Household Consumption Expenditure Survey 2023-24](https://mospi.gov.in/sites/default/files/publication_reports/Final_Report_HCES_2023-24L.pdf). Everything else about money is assumed.
- The web app uses [htmx](https://htmx.org) (Zero-Clause BSD) and the typeface [Anek](https://github.com/EkType/Anek) by Ek Type ([SIL Open Font License 1.1](src/baithak/web/static/fonts/OFL.txt)). Both are in this repository, so no page loads anything from another website.
- AI coding tools were used to help build this project.

Copyright © 2026 Anugrah. All rights reserved. See [LICENSE](LICENSE).
