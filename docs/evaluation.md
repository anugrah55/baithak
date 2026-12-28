# Test Baithak on your own business

`baithak eval` compares three things with what real people said: simulated people, asking once, and the same number of answers without personas. The [README](../README.md#-does-it-work) has the results so far.

It needs the simulated people, so run `uv run baithak people` first. That downloads about 0.4 GB. English cards need `uv run baithak people english`.

## Steps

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

## What counts as a pass

The gate passes only if the simulated people beat both others on every business that was kept back. It needs at least two real businesses.

The marks made by hand decide, and not the judge, which is a model that matches guesses to real objections. On the two kept-back offers it agreed with 85 of 122 matches and saw 10 that were not there.

The rules that were fixed before the first result are in [DECISIONS.md](../DECISIONS.md).

## Privacy

- **Ask first.** Before an interview, tell people what you are testing, that you will note their objections without their name, that an AI service will read those notes, and that they can ask you to delete them.
- **Baithak never opens your interview notes.** It sends only the lines in `real_objections.yaml`. Phone numbers, emails, UPI ids and the names you list are taken out on your computer first.
- **Sarvam keeps what you send** until you change that in your [data policy settings](https://indus.sarvam.ai/settings/workspace/data-policy). Set Model APIs to "No retention" before you evaluate. It does not remove what was stored earlier.
- **Deleting:** `baithak forget` deletes a business from your computer. It cannot delete backups, or copies at Sarvam.
- **Out of git:** everything in `eval/` except folders that start with `public_`. Baithak refuses interview material in those.

These steps are meant to follow India's Digital Personal Data Protection Act, 2023. They are not legal advice.
