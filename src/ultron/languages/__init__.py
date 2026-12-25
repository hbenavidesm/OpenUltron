"""Language packs: the words and voices that differ per language, as data.

One JSON file per language in this folder (see README.md). English always loads
first; the other packs follow in alphabetical order, so the regular expressions built
here put English phrases before the rest.

ULTRON_LANGUAGE picks the language Ultron speaks, hears and shows ("es"; English when
unset). `python -m ultron.languages es` saves it. What Ultron says from its own code is
written in English there; say() turns it into the chosen language on its way out.
"""

from __future__ import annotations

import json
import os
import re
import unicodedata
from functools import lru_cache
from pathlib import Path
from typing import Any

_DIR = Path(__file__).parent


@lru_cache(maxsize=1)
def packs() -> dict[str, dict[str, Any]]:
    """Every pack by language code, English first."""
    found = {}
    for path in sorted(_DIR.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        found[data["code"]] = data
    return {k: found[k] for k in sorted(found, key=lambda c: (c != "en", c))}


def get(code: str) -> dict[str, Any]:
    return packs()[code]


def phrases(kind: str) -> str:
    """The phrases of one kind from every pack, as one regular-expression fragment."""
    return "|".join(p[kind] for p in packs().values() if p.get(kind))


def code_of(text: str) -> str:
    """'es', 'es-CL', 'es_MX.UTF-8', 'Spanish' -> 'es'; '' when there is no pack."""
    word = re.split(r"[-_.\s]", text.strip().lower(), maxsplit=1)[0]
    if word in packs():
        return word
    names = {p["name"].lower(): code for code, p in packs().items()}
    return names.get(word, "")


def current() -> str:
    """The language Ultron uses now."""
    return (
        code_of(os.environ.get("ULTRON_LANGUAGE", ""))
        or code_of(os.environ.get("ULTRON_REPLY_LANGUAGE", ""))
        or "en"
    )


def of_system() -> str:
    """The language this computer's session is set to, or '' when there is no pack."""
    for name in ("LC_ALL", "LC_MESSAGES", "LANG"):
        if value := os.environ.get(name, ""):
            return code_of(value)
    return ""


def fold(text: str) -> str:
    """Latin letters without their accents: 'Ábrelo' -> 'Abrelo'. Other scripts stay."""
    out = []
    for ch in text:
        base = unicodedata.normalize("NFD", ch)[0]
        out.append(base if base.isascii() else ch)
    return "".join(out)


def app_name(name: str, code: str = "es") -> str:
    """'la calculadora' -> 'calculator': apps are found by their English names."""
    key = re.sub(
        r"^(?:el|la|los|las|mi|mis)\s+|^(?:app|aplicacion|programa)\s+(?:de\s+)?",
        "",
        fold(name).lower().strip(),
    )
    return packs()[code].get("apps", {}).get(key, name)


def reply_rule() -> str:
    """For the model's rules: which language to answer in ('' for English)."""
    how = get(current()).get("reply_as", "")
    return (
        f" Always answer in {how}, whatever language the tools, the data or these "
        "rules are in, unless the user asks for another language."
        if how
        else ""
    )


# -- what Ultron says ---------------------------------------------------------------

_HOLE = re.compile(r"\{(\d+)\}")


@lru_cache(maxsize=8)
def _templates(code: str) -> tuple[list[tuple[re.Pattern[str], str]], dict[str, str]]:
    """(patterns with holes, most specific first; whole sentences)."""
    exact: dict[str, str] = {}
    holes = []
    for english, own in get(code).get("says", {}).items():
        if not _HOLE.search(english):
            exact[english] = own  # as written: "[Y/n]" is not "[y/N]"
            exact.setdefault(english.lower(), own)
            continue
        parts = _HOLE.split(english)  # text, number, text, number, text
        pattern = "".join(
            re.escape(p) if i % 2 == 0 else f"(?P<h{p}>.*?)"
            for i, p in enumerate(parts)
        )
        length = sum(len(p) for p in parts[::2])
        holes.append((length, re.compile(pattern, re.S), own))
    holes.sort(key=lambda h: -h[0])
    return [(p, own) for _, p, own in holes], exact


def _whole(text: str, code: str, depth: int = 0) -> str | None:
    """*text* in the language, when all of it is something Ultron's code says."""
    holes, exact = _templates(code)
    if (own := exact.get(text) or exact.get(text.lower())) is not None:
        return own
    if depth > 2:
        return None
    for pattern, own in holes:
        if m := pattern.fullmatch(text):
            return _HOLE.sub(
                lambda h, m=m: _whole(v := m[f"h{h[1]}"], code, depth + 1) or v, own
            )
    return None


def say(text: str, code: str | None = None) -> str:
    """One of Ultron's own fixed sentences in the chosen language; anything that isn't
    one (a model's answer, a file name) comes back as it is. Never fails."""
    code = code or current()
    core = text.strip()
    if not core or not get(code).get("says"):
        return text
    # Several sentences glued together: each on its own when all are known, so that
    # "Closed {0}." doesn't take the next sentence for a name. Else the whole of it.
    parts = re.split(r"(?<=[.!?])(\s+)", core)
    each = [p if i % 2 else _whole(p, code) for i, p in enumerate(parts)]
    own = None if None in each else "".join(each)
    if own is None:
        own = _whole(core, code)
    if own is None:
        own = "".join(e or p for e, p in zip(each, parts, strict=True))
    at = text.index(core)
    return text[:at] + own + text[at + len(core) :]
