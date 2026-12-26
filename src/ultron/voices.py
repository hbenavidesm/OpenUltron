"""`python -m ultron.voices`: choose which ElevenLabs voice Ultron speaks with.

Asks for the API key once (hidden, kept only in cloud-keys.env), lists the voices saved
in that account, and saves the chosen one. Run it again to change voices, or with
`off` to go back to the standard voice.
"""

from __future__ import annotations

import getpass
import sys
from typing import Callable

from ultron import first_run, languages
from ultron.speech import elevenlabs_tts as eleven

KEY, VOICE = "ELEVENLABS_API_KEY", "ELEVENLABS_VOICE_ID"


def _named(response) -> list[tuple[str, str, str]]:  # noqa: ANN001
    """(id, name, category) of each voice: yours first, then ElevenLabs' stock ones."""
    ids = set(eleven._voice_ids(response))
    voices = [
        (v["voice_id"], str(v.get("name") or v["voice_id"]), str(v.get("category", "")))
        for v in response.json()["voices"]
        if v["voice_id"] in ids
    ]
    return sorted(voices, key=lambda v: (v[2] == "premade", v[1].lower()))


def account_voices(key: str) -> list[tuple[str, str, str]]:
    import httpx

    return eleven._request(httpx.get, "/voices", key, _named, timeout=30.0)


def choose(
    argv: list[str],
    ask: Callable[[str], str] = input,
    secret: Callable[[str], str] = getpass.getpass,
    say: Callable[[str], None] = print,
) -> int:
    values = first_run.read_keys()
    es = (values.get("ULTRON_LANGUAGE") or languages.current()) == "es"
    tell = lambda english, spanish: say(spanish if es else english)  # noqa: E731
    if argv == ["off"]:
        values.pop(VOICE, None)
        first_run.write_keys(values)
        tell("Standard voice again. Restart Ultron.", "Voz estándar. Reinicia Ultron.")
        return 0
    if argv:
        say("usage: python -m ultron.voices [off]")
        return 2
    key = (values.get(KEY) or "").strip()
    if not key:
        key = secret(
            "Clave de ElevenLabs (no se ve al pegarla): "
            if es
            else "ElevenLabs API key (hidden while you paste it): "
        ).strip()
    if not key:
        tell("No key: nothing changed.", "Sin clave: no cambié nada.")
        return 1
    try:
        voices = account_voices(key)
    except (RuntimeError, ValueError) as exc:
        tell(
            f"{exc}. Check the key and that it may read voices. Nothing changed.",
            f"{exc}. Revisa la clave y su permiso para leer voces. No cambié nada.",
        )
        return 1
    if not voices:
        tell(
            "That account has no saved voices. Save yours there first.",
            "Esa cuenta no tiene voces guardadas. Guarda primero la tuya ahí.",
        )
        return 1
    for n, (voice_id, name, kind) in enumerate(voices, 1):
        now = " *" if voice_id == values.get(VOICE) else ""
        say(f"{n:3}. {name}" + (f" ({kind})" if kind else "") + now)
    answer = ask("Número de la voz: " if es else "Number of the voice: ").strip()
    if not answer.isdecimal() or not 1 <= int(answer) <= len(voices):
        tell(
            "Not in the list: nothing changed.", "No está en la lista: no cambié nada."
        )
        return 1
    voice_id, name, _ = voices[int(answer) - 1]
    path = first_run.write_keys({**values, KEY: key, VOICE: voice_id})
    tell(
        f"Ultron will speak with {name}. Saved in {path}. Restart Ultron.",
        f"Ultron hablará con {name}. Guardado en {path}. Reinicia Ultron.",
    )
    return 0


if __name__ == "__main__":
    sys.exit(choose(sys.argv[1:]))
