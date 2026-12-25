import asyncio

import pytest

from baithak.errors import ProviderError
from baithak.llm.fake import fake_reply
from baithak.simulate.react import Voice, ask_everyone
from tests.crowd import crowd
from tests.helpers import CHAT, THINKER, a_client

PITCH = "What it is: FAKE lunch tiffin"
VOICES = [
    Voice(number=number, in_target=number % 5 != 0, described_as=f"FAKE person {number}")
    for number in range(1, 11)
]


def ask(client, voices=VOICES, **options):
    return asyncio.run(ask_everyone(client, PITCH, voices, "hinglish", **options))


def test_each_person_is_asked_alone_and_hears_only_the_pitch(settings):
    client = a_client(settings, crowd)
    answers = ask(client)
    assert [answer.person for answer in answers] == list(range(1, 11))
    for voice, request in zip(VOICES, client.provider.requests, strict=True):
        system, user = (message.content for message in request.messages)
        assert system.endswith(PITCH)
        assert user == f"The person you are playing\n{voice.described_as}"


def test_everybody_shares_the_first_message_so_the_provider_can_reuse_it(settings):
    client = a_client(settings, crowd)
    ask(client)
    assert len({request.messages[0].content for request in client.provider.requests}) == 1


def test_the_second_model_steps_in_when_the_first_gives_nothing_usable(settings):
    client = a_client(
        settings, lambda request: fake_reply("") if request.model == CHAT else crowd(request)
    )
    answers = ask(client, VOICES[:2])
    assert {answer.model for answer in answers} == {THINKER}
    assert all(answer.reaction for answer in answers)


def test_a_person_without_a_usable_answer_is_kept_as_missing(settings):
    def one_is_silent(request):
        silent = request.messages[1].content.endswith("FAKE person 3")
        return fake_reply("") if silent else crowd(request)

    answers = ask(a_client(settings, one_is_silent))
    assert [answer.person for answer in answers if answer.reaction is None] == [3]
    assert answers[2].problem == "empty"


def test_running_out_of_credit_stops_everyone_at_once(settings):
    client = a_client(settings, lambda request: ProviderError("no credit", status=402))
    with pytest.raises(ProviderError, match="no credit"):
        ask(client)
    assert client.meter.held == 0


def test_one_refused_call_does_not_stop_the_others(settings):
    def refuse_one(request):
        if request.messages[1].content.endswith("FAKE person 3"):
            return ProviderError("cannot answer this", status=422)
        return crowd(request)

    answers = ask(a_client(settings, refuse_one))
    assert [answer.person for answer in answers if answer.reaction is None] == [3]
    assert answers[2].problem == "cannot answer this"


def test_identical_voices_each_give_their_own_answer(settings):
    """The version without personas sends the same words every time."""
    same = [Voice(number=n, in_target=True, described_as="FAKE", call_no=n) for n in range(1, 9)]
    answers = ask(a_client(settings, crowd), same)
    assert len({answer.reaction.first_reaction for answer in answers}) == 8
