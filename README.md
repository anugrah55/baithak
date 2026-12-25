# Baithak

A rehearsal room for Indian founders. Describe an idea, a price or a message, and a simulated Indian crowd tells you what it doubts. Then you check those doubts with real people.

**It is not a fortune teller.** Everything the crowd says is simulated. The output is objections and questions to test, never a sales prediction.

## Where it stands

| Step | What it adds | State |
|---|---|---|
| M0 | Model client, cost meter and tests | Built, waiting for its first real call |
| M1 | An idea card goes in and a report comes out | Not started |

There is no report yet. For now you can set it up and test your key.

## Set it up

You need [uv](https://docs.astral.sh/uv/getting-started/installation/) and a [Sarvam API key](https://indus.sarvam.ai/key-management).

```
git clone git@github.com:anugrah55/baithak.git
cd baithak
uv sync
uv run baithak check --dry-run    # shows the likely cost, needs no key
cp .env.example .env              # then open .env and add your key
uv run baithak check              # four small real calls
```

`baithak check` tells you whether the key works, whether each model answers in the right format, and what each call cost. The estimate is about ₹0.08, and it cannot pass ₹1 unless you raise `--max-cost`.

## What it costs

- Every paid command shows an estimate first. It stops before a call that could pass `--max-cost`, which is in rupees and includes GST.
- Prices live in `config/prices.yaml` with an end date. After that date, paid calls stop until someone checks the prices again.
- Each call is logged in `runs/<id>/calls.jsonl` with its prompt, reply, time, tokens and cost.

## Your key and your data

- Baithak reads the key only from `.env` in this folder, never from your shell.
- `.env`, `data/`, `eval/` and `runs/` stay out of git.
- Sarvam keeps what you send until you change that in your [data policy settings](https://indus.sarvam.ai/settings/workspace/data-policy). Before you send anything based on real interviews, set Model APIs to "No retention". It does not remove what was stored earlier.

## Work on the code

```
uv run pytest                     # runs offline, in a few seconds
uv run ruff check .
uv run ruff format --check .
```

- `config/` has the models, limits and prices. None of these are written in the code.
- `src/baithak/llm/` has everything that talks to a model.
- `src/baithak/simulate/` has the prompt and the answer format for one simulated person.
- [DECISIONS.md](DECISIONS.md) says what was chosen and why. [CLAUDE.md](CLAUDE.md) has the rules every change must follow.

## Credit

From M1 on, the simulated people will come from [Nemotron-Personas-India](https://huggingface.co/datasets/nvidia/Nemotron-Personas-India) by NVIDIA, licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
