"""Ultron's voice: a deep Edge neural voice plus a metallic, layered effect.

Used by the desktop app, the HUD (/v1/ultron/speak) and Telegram voice notes.
ponytail: plain numpy/scipy filters (comb + doubling + ring mod), no DSP library.
With ELEVENLABS_API_KEY and ELEVENLABS_VOICE_ID (`python -m ultron.voices` saves both) he
speaks with that voice first; Edge stays as the one he falls back to.
Tune with ULTRON_VOICE / ULTRON_PITCH / ULTRON_FX (0 = clean, 1 = default, 2 = heavy).
"""

from __future__ import annotations

import asyncio
import io
import logging
import os
import re
import threading
import time
from functools import lru_cache

import numpy as np

from ultron import languages

log = logging.getLogger("ultron.voice")

# The pack of the language Ultron speaks (ULTRON_LANGUAGE) names its voice.
VOICE = (
    os.environ.get("ULTRON_VOICE") or languages.get(languages.current())["tts_voice"]
)
PITCH = os.environ.get("ULTRON_PITCH", "-12Hz")
RATE = os.environ.get("ULTRON_RATE", "-6%")
# Hindi (Devanagari) read by an English voice comes out mangled: it gets a Hindi voice.
HINDI_VOICE = os.environ.get("ULTRON_HINDI_VOICE", languages.get("hi")["tts_voice"])
# Hindi in Latin letters ("haan sir, koi aur baat") too: the model often writes it that
# way, and the Hindi voice reads it far better (Whisper check: 0.97 vs 0.78 match).
# ponytail: a word list, not a language model; grow it from what Ultron actually says.
_HINGLISH = set(languages.get("hi")["latin_words"])


def is_hindi(text: str) -> bool:
    """Devanagari, or mostly Hindi words written in Latin letters."""
    if re.search(languages.get("hi")["script"], text):
        return True
    if languages.current() not in ("en", "hi"):
        return False  # "no se sabe si se puede": Spanish shares some of these words
    words = re.findall(r"[a-z]+", text.lower())
    hits = sum(w in _HINGLISH for w in words)
    return hits >= 2 and hits >= 0.25 * len(words)


def fx(audio: np.ndarray, sr: int, amount: float | None = None) -> np.ndarray:
    """Metallic resonance + a second, slightly late voice + a faint digital buzz."""
    from scipy.signal import butter, lfilter

    k = float(os.environ.get("ULTRON_FX", "1")) if amount is None else amount
    x = audio.mean(axis=1) if audio.ndim > 1 else audio
    x = x.astype(np.float32)
    if k <= 0:
        return x
    d = int(sr * 0.0085)  # ~118 Hz comb = hollow metal-mask ring
    a = np.zeros(d + 1)
    a[0], a[d] = 1.0, -0.5
    comb = lfilter([1.0], a, x)
    late = np.concatenate([np.zeros(int(sr * 0.021), np.float32), x])[
        : len(x)
    ]  # layered "many voices"
    b, a2 = butter(2, 260 / (sr / 2))
    low = lfilter(b, a2, x)
    t = np.arange(len(x)) / sr
    ring = x * np.sin(2 * np.pi * 46 * t)
    y = x + k * (0.32 * comb + 0.28 * late + 0.55 * low + 0.12 * ring)
    peak = float(np.max(np.abs(y))) or 1.0
    return (y / peak * 0.9).astype(np.float32)


def warm() -> None:
    """Import the voice libraries in the background so the first reply isn't late.

    scipy.signal alone took ~40 s to import on a busy PC, and the HUD waited on
    it before speaking the first sentence after every server start.
    """

    def load() -> None:
        import edge_tts  # noqa: F401
        import scipy.signal  # noqa: F401
        import soundfile  # noqa: F401

    threading.Thread(target=load, name="ultron-voice-warm", daemon=True).start()


# After a failure (no internet, no credits left) the next sentences go straight to Edge:
# waiting for the same error before each one would make every reply late.
PAUSE_SECONDS = 60
_designed_off_until = 0.0


@lru_cache(maxsize=64)  # "Yes, sir?" and the like are paid for once
def _designed_pcm(text: str, voice_id: str, model: str) -> bytes:
    from ultron.speech.elevenlabs_tts import _elevenlabs_synthesize

    pcm = _elevenlabs_synthesize(
        os.environ.get("ELEVENLABS_API_KEY", ""),
        text,
        voice_id,
        model,
        output_format="pcm",
        timeout=12.0,
    )
    if len(pcm) < 2:
        raise RuntimeError("ElevenLabs sent no audio")
    return pcm


def _designed(text: str) -> tuple[np.ndarray, int] | None:
    """*text* in the owner's ElevenLabs voice; None when there is none or it fails.

    The voice was designed as a robot already: ULTRON_FX adds its effect only when set."""
    global _designed_off_until
    voice_id = os.environ.get("ELEVENLABS_VOICE_ID", "").strip()
    if not voice_id or not os.environ.get("ELEVENLABS_API_KEY", "").strip():
        return None
    if time.monotonic() < _designed_off_until:
        return None
    if not re.fullmatch(r"[A-Za-z0-9]{8,64}", voice_id):  # it goes into the address
        log.warning("ELEVENLABS_VOICE_ID isn't a voice ID; using the standard voice")
        return None
    model = os.environ.get("ELEVENLABS_MODEL", "").strip() or "eleven_flash_v2_5"
    try:
        pcm = _designed_pcm(text, voice_id, model)
    except Exception as exc:  # the backend keeps key and text out of its errors
        log.warning("ElevenLabs voice failed (%s); using the standard voice", exc)
        _designed_off_until = time.monotonic() + PAUSE_SECONDS
        return None
    audio = np.frombuffer(pcm[: len(pcm) // 2 * 2], dtype="<i2") / 32768.0
    return fx(audio, 24000, float(os.environ.get("ULTRON_FX") or 0)), 24000


def synth(text: str, voice: str | None = None) -> tuple[np.ndarray, int]:
    """Text -> (mono float32 audio with the Ultron effect, sample rate). Needs internet.

    ULTRON_DISABLE_CLOUD_VOICE=1 raises instead of sending the reply's text to
    ElevenLabs or Microsoft; callers then use their offline voice, as when there is no internet."""
    if os.environ.get("ULTRON_DISABLE_CLOUD_VOICE", "").strip().lower() in (
        "1",
        "true",
        "yes",
        "on",
    ):
        raise RuntimeError("cloud voice is switched off (ULTRON_DISABLE_CLOUD_VOICE)")
    if voice is None and not is_hindi(text) and (made := _designed(text)):
        return made
    import edge_tts
    import soundfile as sf

    async def grab() -> bytes:
        buf = b""
        async for chunk in edge_tts.Communicate(
            text,
            HINDI_VOICE if is_hindi(text) else voice or VOICE,
            rate=RATE,
            pitch=PITCH,
        ).stream():
            if chunk["type"] == "audio":
                buf += chunk["data"]
        return buf

    data, sr = sf.read(io.BytesIO(asyncio.run(grab())), dtype="float32")
    return fx(data, sr), sr


def wav_bytes(
    audio: np.ndarray, sr: int, fmt: str = "WAV", subtype: str | None = None
) -> bytes:
    import soundfile as sf

    out = io.BytesIO()
    sf.write(out, audio, sr, format=fmt, subtype=subtype)
    return out.getvalue()


if __name__ == "__main__":
    import sys

    sr = 24000
    tone = np.sin(2 * np.pi * 220 * np.arange(sr) / sr).astype(np.float32) * 0.5
    y = fx(tone, sr)
    assert (
        y.shape == tone.shape and np.max(np.abs(y)) <= 0.91 and not np.allclose(y, tone)
    )
    assert np.allclose(fx(tone, sr, 0), tone)
    assert is_hindi("Haan, sir, Vishal sir ne kiya hai. Koi aur baat?")
    assert is_hindi(
        "Aaj Hyderabad mein clear sky hai, temperature 23.7°C aur feels like 24.9°C."
    )
    assert is_hindi("नमस्ते सर")
    assert not is_hindi("It's 12:26 AM. Your latest email is from GitHub.")
    assert not is_hindi("Open my email and read the latest message to me.")
    print("ultron fx ok")
    if len(sys.argv) > 1:  # python -m ultron.ultron_voice out.wav "text"
        a, r = synth(
            sys.argv[2] if len(sys.argv) > 2 else "I am Ultron. How can I help, sir?"
        )
        open(sys.argv[1], "wb").write(wav_bytes(a, r))
        print("wrote", sys.argv[1])
