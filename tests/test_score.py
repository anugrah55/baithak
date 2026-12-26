from datetime import UTC, datetime, timedelta

import pytest

from baithak.evals.score import RUNS, Evaluation, Guess, Mark, gate, scores, spot_check
from baithak.evals.show import rows, verdict

DAY = datetime(2026, 12, 26, tzinfo=UTC)


def evaluation(name="Real one", used_for="final", real=8, days=0, **found):
    """found: what each system matched in runs 1 to 3, with 0 for a miss."""
    found = {"swarm": [[]] * 3, "just_ask": [[]] * 3, "no_personas": [[]] * 3, **found}
    guesses = [
        Guess(
            system=system,
            run_no=run_no,
            rank=rank,
            as_written="FAKE",
            plain=f"FAKE guess {rank}",
            closest=match or 1,
            difference="FAKE",
            same=match > 0,
        )
        for system, runs in found.items()
        for run_no, matches in enumerate(runs, 1)
        for rank, match in enumerate(matches, 1)
    ]
    return Evaluation(
        business=name,
        used_for=used_for,
        made_at=DAY + timedelta(days=days),
        setup=f"{name}{days}",
        real=tuple(f"FAKE objection {number}" for number in range(1, real + 1)),
        guesses=tuple(guesses),
        unusable=0,
        rupees_with_gst=0,
    )


def agree_with_everything(one):
    return {
        row: Mark(matches=guess.closest if guess.same else 0)
        for row, guess in enumerate(one.guesses, 1)
    }


def test_a_repeated_guess_is_a_miss():
    one = evaluation(swarm=[[1, 1, 1, 2], [1, 2, 3, 0], []])
    swarm, *_ = scores(one, {})
    assert swarm.hits == (2, 3, 0)


def test_recall_is_out_of_the_real_objections_and_precision_always_out_of_ten():
    one = evaluation(real=4, swarm=[[1, 2, 3], [1, 2, 0], [1, 0, 0]])
    heading, swarm, *_ = rows(one, {})
    assert heading[1] == "Found, of 4"
    assert swarm[1:4] == ("3, 2, 1", "50% (25% to 75%)", "20% (10% to 30%)")


def test_the_owners_marks_beat_the_judge():
    one = evaluation(swarm=[[1, 2, 0, 0], [], []])
    marks = {
        1: Mark(matches=0, worth_asking=True),  # the judge was wrong
        3: Mark(matches=5),  # the judge missed one
        4: Mark(matches=0, worth_asking=False),
    }
    swarm, *_ = scores(one, marks)
    assert swarm.found[0] == {2, 5}
    assert (swarm.worth_asking, swarm.worth_asked) == (1, 2)


def test_the_spot_check_needs_the_first_fifth_of_the_rows():
    one = evaluation(swarm=[[1, 2, 3, 4, 5, 6, 7, 8, 0, 0]] * 3)  # 30 rows
    marks = agree_with_everything(one)
    assert spot_check(one, {}).needed == 6
    assert spot_check(one, {row: marks[row] for row in range(1, 7)}).problem is None
    gap = {row: marks[row] for row in (1, 2, 3, 5, 6, 7, 8)}
    assert spot_check(one, gap).first_empty == 4


def test_a_judge_the_owner_disagrees_with_cannot_decide_the_gate():
    one = evaluation(swarm=[[1, 2, 3, 4, 5, 6, 7, 8, 0, 0]] * 3)
    marks = agree_with_everything(one)
    doubtful = {row: marks[row] if row > 2 else Mark(matches=0) for row in range(1, 7)}
    assert "agreed on only 4 of 6" in spot_check(one, doubtful).problem
    every_row = {**marks, **doubtful}
    assert spot_check(one, every_row).problem is None  # the owner has decided every row


TUNED = evaluation("Tuned", "tuning")
WINS = {"swarm": [[1, 2, 3]] * 3, "just_ask": [[1, 2]] * 3, "no_personas": [[1, 2]] * 3}


def judged(*evaluations):
    return gate([([one], agree_with_everything(one)) for one in evaluations])


def test_the_gate_passes_only_if_the_swarm_beats_both_baselines_everywhere():
    first, second = evaluation("One", **WINS), evaluation("Two", **WINS)
    assert judged(TUNED, first, second).state == "PASSED"
    loses = evaluation("Two", **{**WINS, "no_personas": [[1, 2, 3, 4]] * 3})
    outcome = judged(TUNED, first, loses)
    assert outcome.state == "FAILED"
    assert "the swarm found 9, baseline A 6 and baseline B 12" in " ".join(outcome.reasons)
    assert "Do not start M2" in verdict(outcome)


def test_a_tie_is_not_a_pass():
    tie = evaluation(**{**WINS, "just_ask": [[1, 2, 3]] * 3})
    assert judged(TUNED, tie).state == "FAILED"


def test_losing_on_the_business_used_for_tuning_does_not_matter():
    tuned = evaluation("Tuned", "tuning", just_ask=[[1]] * 3)
    assert judged(tuned, evaluation(**WINS)).state == "PASSED"


@pytest.mark.parametrize(
    ("businesses", "reason"),
    [
        ([], "at least two real businesses"),
        ([TUNED], "at least two real businesses"),
        ([evaluation(**WINS)], "at least two real businesses"),
        (
            [evaluation("FAKE_a", "tuning"), evaluation("FAKE_b", **WINS)],
            "FAKE_ data never counts",
        ),
    ],
)
def test_the_gate_is_not_evaluated_without_two_real_businesses(businesses, reason):
    outcome = judged(*businesses)
    assert outcome.state == "NOT EVALUATED"
    assert reason in " ".join(outcome.reasons)


def test_the_gate_waits_for_the_owners_check():
    outcome = gate([([TUNED], {}), ([evaluation("Kept back", **WINS)], {})])
    assert outcome.state == "NOT EVALUATED"
    assert outcome.reasons == ("Kept back: rows 1 to 5 of the sheet are not all filled in yet.",)


def test_a_business_that_was_scored_twice_was_not_kept_back():
    first, again = evaluation("Kept", **WINS), evaluation("Kept", days=1, **WINS)
    outcome = gate([([TUNED], {}), ([again, first], agree_with_everything(again))])
    assert outcome.state == "NOT EVALUATED"
    assert "scored 2 times" in " ".join(outcome.reasons)


def test_three_runs_are_compared():
    assert RUNS == 3
