"""The sheet for marking the guesses. It does not say who wrote a guess, or what the judge decided,
so neither can sway whoever fills it in."""

import csv
from pathlib import Path

from baithak.errors import BaithakError
from baithak.evals.score import Evaluation, Mark, Marks

COLUMNS = (
    "row",
    "guess",
    "closest real objection",
    "same concern? y, n, or the number of a better match",
    "if n: worth asking real people anyway? y or n",
    "who marked this row? leave empty if you are the owner",
)
YES = {"y", "yes", "haan", "ha"}
NO = {"n", "no", "nahi", "nahin"}


def write_sheet(path: Path, evaluation: Evaluation) -> None:
    """Never touches a sheet that is already there, because it may hold marks."""
    if path.exists():
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    # Excel needs the mark that utf-8-sig adds, or it garbles ₹ and Hindi.
    with path.open("w", encoding="utf-8-sig", newline="") as file:
        sheet = csv.writer(file)
        sheet.writerow(COLUMNS)
        for row, guess in enumerate(evaluation.guesses, 1):
            real = f"{guess.closest}. {evaluation.real[guess.closest - 1]}"
            sheet.writerow([row, _as_text(guess.plain), real, "", "", ""])


def read_sheet(path: Path, evaluation: Evaluation) -> Marks:
    if not path.exists():
        return {}
    # Only the numbers and marks are read, so text that a program saved badly does no harm.
    with path.open(encoding="utf-8-sig", errors="replace", newline="") as file:
        rows = [cells for cells in csv.reader(file) if any(cell.strip() for cell in cells)]
    marks: dict[int, Mark] = {}
    problems = []
    for cells in rows[1:]:
        number, _, _, same, worth, by = [*(cell.strip() for cell in cells), *[""] * 6][:6]
        same, worth = same.lower(), worth.lower()
        if not number.isdecimal() or not 1 <= int(number) <= len(evaluation.guesses):
            raise BaithakError(f"{path} has a row numbered {number!r}. Was it saved as CSV?")
        guess = evaluation.guesses[int(number) - 1]
        if same in YES:
            matches = guess.closest
        elif same in NO:
            matches = 0
        elif same.isdecimal() and 1 <= int(same) <= len(evaluation.real):
            matches = int(same)
        else:
            matches = None
            if same:
                problems.append(
                    f"row {number}: {same!r} is not y, n or a number up to {len(evaluation.real)}"
                )
        if worth and worth not in YES | NO:
            problems.append(f"row {number}: {worth!r} is not y or n")
        marks[int(number)] = Mark(
            matches=matches, worth_asking=worth in YES if worth else None, by=by
        )
    if problems:
        raise BaithakError(f"{path} has marks that cannot be read. {'; '.join(problems)}.")
    return marks


def _as_text(cell: str) -> str:
    """A spreadsheet would run a cell that starts with one of these as a formula."""
    return cell.lstrip("=+-@ \t")
