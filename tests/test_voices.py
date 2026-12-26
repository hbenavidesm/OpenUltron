"""The ElevenLabs voice: chosen once, used first, and never in the way when it fails."""

from __future__ import annotations

import httpx
import numpy as np
import pytest

from ultron import first_run, ultron_voice, voices
from ultron.speech import elevenlabs_tts as eleven

KEY = "sk_test_not_real"
ID = "abcDEF1234567890wxyz"


@pytest.fixture(autouse=True)
def clean(monkeypatch, tmp_path):
    monkeypatch.setattr(first_run, "keys_file", lambda: tmp_path / "cloud-keys.env")
    monkeypatch.setattr(ultron_voice, "_designed_off_until", 0.0)
    ultron_voice._designed_pcm.cache_clear()
    for name in ("ULTRON_FX", "ELEVENLABS_MODEL", "ULTRON_DISABLE_CLOUD_VOICE"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("ELEVENLABS_API_KEY", KEY)
    monkeypatch.setenv("ELEVENLABS_VOICE_ID", ID)


@pytest.fixture
def api(monkeypatch):
    calls = []

    def post(url, **kw):
        calls.append((url, kw))
        pcm = (np.ones(2400) * 8192).astype("<i2").tobytes()
        return httpx.Response(200, content=pcm, request=httpx.Request("POST", url))

    monkeypatch.setattr(eleven.httpx, "post", post)
    return calls


def test_speaks_with_the_designed_voice_without_extra_effect(api):
    audio, sr = ultron_voice.synth("Buenas noches, señor.")
    assert sr == 24000 and audio.dtype == np.float32 and np.allclose(audio, 0.25)
    assert api[0][0].endswith("/" + ID) and api[0][1]["timeout"] < 30


def test_the_same_phrase_is_paid_once(api):
    ultron_voice.synth("¿Sí, señor?")
    ultron_voice.synth("¿Sí, señor?")
    assert len(api) == 1


def test_a_failure_uses_the_standard_voice_and_waits_before_trying_again(monkeypatch):
    calls = []

    def post(url, **kw):
        calls.append(url)
        return httpx.Response(401, request=httpx.Request("POST", url))

    monkeypatch.setattr(eleven.httpx, "post", post)
    assert ultron_voice._designed("uno") is None
    assert ultron_voice._designed("dos") is None
    assert len(calls) == 1


def test_private_voice_sends_nothing(api, monkeypatch):
    monkeypatch.setenv("ULTRON_DISABLE_CLOUD_VOICE", "1")
    with pytest.raises(RuntimeError):
        ultron_voice.synth("El cliente debe 500.")
    assert api == []


@pytest.mark.parametrize("bad", ["", "../../v1/user", "abc?x=1"])
def test_only_a_voice_id_goes_into_the_address(api, monkeypatch, bad):
    monkeypatch.setenv("ELEVENLABS_VOICE_ID", bad)
    assert ultron_voice._designed("hola") is None
    assert api == []


def _account(monkeypatch, status=200):
    listed = {
        "voices": [
            {"voice_id": "stock00000", "name": "Adam", "category": "premade"},
            {"voice_id": ID, "name": "Villano robótico", "category": "generated"},
        ]
    }
    monkeypatch.setattr(
        httpx,
        "get",
        lambda url, **kw: httpx.Response(
            status, json=listed, request=httpx.Request("GET", url)
        ),
    )


def test_choosing_saves_key_and_voice_and_keeps_the_rest(monkeypatch):
    _account(monkeypatch)
    first_run.write_keys({"ULTRON_LANGUAGE": "es", "GROQ_API_KEY": "other"})
    said: list[str] = []
    assert voices.choose([], lambda _: "1", lambda _: KEY, said.append) == 0
    saved = first_run.read_keys()
    assert (saved[voices.KEY], saved[voices.VOICE]) == (KEY, ID)
    assert saved["GROQ_API_KEY"] == "other" and saved["ULTRON_LANGUAGE"] == "es"
    assert "Villano robótico" in said[0] and KEY not in "".join(said)
    assert voices.choose(["off"], say=said.append) == 0
    assert not first_run.read_keys().get(voices.VOICE)


@pytest.mark.parametrize(("status", "answer"), [(401, "1"), (200, "9"), (200, "")])
def test_a_wrong_key_or_number_changes_nothing(monkeypatch, status, answer):
    _account(monkeypatch, status)
    said: list[str] = []
    assert voices.choose([], lambda _: answer, lambda _: KEY, said.append) == 1
    assert not first_run.read_keys().get(voices.KEY) and KEY not in "".join(said)
