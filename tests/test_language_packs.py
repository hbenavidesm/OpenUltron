"""Language packs hold the words and voices: moving them out changed no behaviour."""

import re

import pytest

from ultron import languages, ultron_voice
from ultron.server import assistant_tools, ultron_brain


def test_english_loads_first_and_the_rest_after_it():
    assert list(languages.packs()) == ["en", "es", "hi"]
    assert all(p["checked_by"] for p in languages.packs().values())


def test_the_confirmation_pattern_is_exactly_what_the_packs_say():
    old = (
        r"^\s*(yes|yeah|yep|yup|ok(ay)?|sure|send( it| now)?|go ahead|"
        r"confirm(ed)?|do it|"
        r"s[ií]|sip|claro( que s[ií])?|dale|correcto|confirmo|confirmado|adelante|"
        r"hazlo|env[ií]al[oa]|m[aá]ndal[oa]|de acuerdo|por supuesto|"
        r"haan?|ha|ji|bhej( do|o)?|haan bhej( do)?)\b[\s.!,]*"
        r"((please|sir|ultron|por favor|gracias|señor)[\s.!,]*){0,2}$"
    )
    assert ultron_brain._YES.pattern == old
    assert (
        ultron_brain._NO.pattern == r"^\s*(no|nope|nah|cancel|stop|don'?t|"
        r"cancela(r|lo|la)?|canc[eé]lal[oa]|detente|mejor no|d[eé]jalo|olv[ií]dalo|"
        r"no lo hagas|mat|nahi|rehne do)\b"
    )
    assert (
        ultron_brain._YES_AND.pattern == r"^\s*(yes|yeah|yep|ok(ay)?|sure|go ahead|"
        r"s[ií]|dale|claro|adelante|confirmo|haan?)\b[\s,.!]*(.*)$"
    )


@pytest.mark.parametrize(
    "said", ["yes", "Yes, please, Ultron", "haan bhej do", "ji", "go ahead sir"]
)
def test_yes_phrases_still_approve(said):
    assert ultron_brain._YES.match(said)


@pytest.mark.parametrize("said", ["ok what will that do", "open notepad", "nahi"])
def test_other_phrases_do_not_approve(said):
    assert not ultron_brain._YES.match(said)


def test_remember_forget_remind_words_are_unchanged():
    for kind, said in [
        ("remember", "please remember my plate"),
        ("remember", "yaad rakh lo"),
        ("forget", "forget the code"),
        ("forget", "bhool jao"),
        ("remind", "remind me at five"),
        ("remind", "yaad dila dena"),
    ]:
        assert re.search(rf"\b({languages.phrases(kind)})\b", said, re.I), said
    assert not re.search(rf"\b({languages.phrases('forget')})\b", "open my mail")
    assert assistant_tools.languages is languages


def test_the_hindi_voice_and_detection_come_from_the_pack():
    assert ultron_voice.HINDI_VOICE == "hi-IN-MadhurNeural"
    assert ultron_voice.is_hindi("नमस्ते सर")
    assert ultron_voice.is_hindi("Haan, sir, Vishal sir ne kiya hai. Koi aur baat?")
    assert not ultron_voice.is_hindi("Open my email and read the latest message.")


@pytest.mark.parametrize(
    "tool, args, refusal",
    [
        ("forget", {"fact": "x"}, "Only forget things when the user asks."),
        ("set_reminder", {"text": "x"}, "Only set reminders the user asked for."),
    ],
)
def test_the_tools_check_the_words_from_the_packs(tool, args, refusal):
    assert assistant_tools.run(tool, args, said="open my mail") == refusal
