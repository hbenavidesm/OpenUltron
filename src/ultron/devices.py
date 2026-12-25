"""The owner's devices: one key each, and a way to act on the one that asked.

A server in one place and the owner's Mac and phone in others need two things the
single phone key cannot give: revoking one lost device without locking out the
rest, and knowing where an order came from. "Open the browser" said to the Mac
must happen on the Mac, not on the machine that runs the brain.

- Each device has its own key. Only its SHA-256 is stored (the keys are 192 random
  bits, so a plain hash cannot be reversed), in ~/.openjarvis/devices.json (0600).
- A device's requests get a conversation id that starts with its device id, so a
  "yes" on one device never approves an action another one is waiting on.
- PC tools (DEVICE_TOOLS) called in such a conversation are queued for a device,
  which collects them with a long poll, runs them itself and sends back the result.
  The device keeps its own list of what it will do; the server cannot widen it.

`python -m ultron.devices add NAME --kind mac|android|linux|windows` prints the new
key once; `list` and `remove NAME` do the rest. There is no HTTP way to add one.
"""

from __future__ import annotations

import hashlib
import json
import re
import secrets
import threading
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from ultron.core.paths import get_config_dir

FILE = get_config_dir() / "devices.json"
KINDS = ("mac", "android", "linux", "windows")
# What may be asked of a device. Everything else runs where the brain runs.
DEVICE_TOOLS = frozenset(
    {
        "open_app",
        "open_website",
        "close_app",
        "media_control",
        "lock_pc",
        "system_status",
        "set_brightness",
        "clean_temp_files",
        "startup_apps",
        "set_startup_app",
        "read_screen",
        "read_clipboard",
        "find_files",
        "open_file",
        "move_file",
        "power",
        "app_usage",
    }
)
POLL_SECONDS = 10.0  # how long a poll waits for something to do
ONLINE_SECONDS = 25.0  # no poll for this long: the device is off or away
RESULT_SECONDS = 20.0  # how long the brain waits for a device to finish
MAX_RESULT = 8000  # characters of a device's answer that reach the brain
_SEP = "|"


@dataclass(frozen=True)
class Device:
    id: str
    name: str
    kind: str
    key_hash: str
    created: float
    share_keys: bool = False  # may copy the server's AI keys (/phone/keys)


# -- registry ------------------------------------------------------------------


_FILE_LOCK = threading.Lock()


def _hash(key: str) -> str:
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def load() -> list[Device]:
    """Every paired device. A missing file is none; a broken one raises, because
    treating it as empty would make the next `add` erase the others."""
    try:
        raw = FILE.read_text(encoding="utf-8")
    except FileNotFoundError:
        return []
    return [Device(**d) for d in json.loads(raw)]


def _save(items: list[Device]) -> None:
    import os

    from ultron.phone_link import write_secret

    tmp = Path(FILE).with_suffix(".tmp")
    write_secret(tmp, json.dumps([asdict(d) for d in items], indent=1))
    os.replace(tmp, FILE)


def add(name: str, kind: str, share_keys: bool = False) -> tuple[Device, str]:
    """Pair a device. Returns it and its key, which is not stored or shown again."""
    name = " ".join(name.split())
    if not re.fullmatch(r"[\w][\w .-]{0,39}", name):
        raise ValueError(
            "a device name is 1-40 letters, digits, spaces, dots or dashes"
        )
    if kind not in KINDS:
        raise ValueError(f"kind must be one of {', '.join(KINDS)}")
    with _FILE_LOCK:
        items = load()
        if any(d.name.lower() == name.lower() for d in items):
            raise ValueError(f"there is already a device called {name}")
        key = secrets.token_urlsafe(24)
        device = Device(
            secrets.token_hex(4), name, kind, _hash(key), time.time(), share_keys
        )
        _save([*items, device])
    return device, key


def remove(name: str) -> bool:
    """Forget a device (by name or id): its key stops working at once."""
    want = name.strip().lower()
    with _FILE_LOCK:
        items = load()
        keep = [d for d in items if want not in (d.name.lower(), d.id)]
        if len(keep) == len(items):
            return False
        _save(keep)
    return True


def identify(key: str | None) -> Device | None:
    """The device this key belongs to, read from disk each time so that a removal
    made from a shell takes effect in the running server."""
    if not key:
        return None
    digest, found = _hash(key.strip()), None
    try:
        items = load()
    except (OSError, ValueError, TypeError):  # unreadable: nobody gets in
        return None
    for d in items:  # no early exit: the time taken says nothing about the position
        if secrets.compare_digest(digest, d.key_hash):
            found = d
    return found


# -- conversations -------------------------------------------------------------


def scoped(device: Device | None, conversation: str) -> str:
    """The conversation id the brain uses for this device's request. A client cannot
    pass for another device: the separator is removed from what it sent."""
    conversation = conversation.replace(_SEP, "_")
    return f"dev:{device.id}{_SEP}{conversation}" if device else conversation


def of_conversation(conv: str) -> Device | None:
    m = re.match(r"dev:([0-9a-f]{8})\|", conv)
    if not m:
        return None
    try:
        return next((d for d in load() if d.id == m.group(1)), None)
    except (OSError, ValueError, TypeError):
        return None


_KIND_WORDS = {
    "mac": r"mac(?:book)?",
    "android": r"phone|mobile|cell ?phone|celular|tel[eé]fono|m[oó]vil",
    "windows": r"windows(?: pc)?",
    "linux": r"linux(?: pc)?",
}
_ON = r"\b(?:on|in|en|desde|from)\s+(?:my|the|mi|el|la)?\s*"


def target(asked_on: Device, said: str) -> Device:
    """Which device should act: the one named in the request ("on my Mac", "en el
    celular"), else the one it was said to."""
    items = load()
    for d in sorted(items, key=lambda d: -len(d.name)):
        if re.search(_ON + re.escape(d.name) + r"\b", said, re.I):
            return d
    for kind, words in _KIND_WORDS.items():
        if re.search(_ON + rf"(?:{words})\b", said, re.I):
            if asked_on.kind == kind:
                return asked_on
            named = [d for d in items if d.kind == kind]
            if len(named) == 1:
                return named[0]
    return asked_on


# -- actions -------------------------------------------------------------------


class _Mailbox:
    def __init__(self) -> None:
        self.todo: list[dict[str, Any]] = []
        self.results: dict[str, Any] = {}
        self.waiting: set[str] = set()
        self.tools: frozenset[str] = frozenset()
        self.seen = float("-inf")


_COND = threading.Condition()
_BOXES: dict[str, _Mailbox] = {}


def _box(device: Device) -> _Mailbox:
    return _BOXES.setdefault(device.id, _Mailbox())


def online(device: Device) -> bool:
    with _COND:
        return time.monotonic() - _box(device).seen < ONLINE_SECONDS


def poll(
    device: Device,
    tools: list[str],
    results: list[dict[str, Any]],
    wait: float,
) -> list[dict[str, Any]]:
    """A device's poll: hands in finished results, waits up to `wait` seconds and
    returns what to do next. `tools` is what this device is able and willing to do."""
    with _COND:
        box = _box(device)
        box.tools = frozenset(str(t) for t in tools) & DEVICE_TOOLS
        for r in results:
            rid = str(r.get("id", ""))
            if rid in box.waiting:  # late or invented results are dropped
                box.results[rid] = r.get("result")
        box.seen = time.monotonic()
        _COND.notify_all()
        _COND.wait_for(lambda: box.todo, timeout=max(0.0, wait))
        box.seen = time.monotonic()
        todo, box.todo = box.todo, []
        return todo


def _send(device: Device, action: dict[str, Any], timeout: float) -> Any:
    rid = secrets.token_hex(8)
    with _COND:
        box = _box(device)
        box.waiting.add(rid)
        box.todo.append({**action, "id": rid})
        _COND.notify_all()
        try:
            if not _COND.wait_for(lambda: rid in box.results, timeout=timeout):
                # Not collected: it must not run minutes later, when the device is back.
                box.todo = [a for a in box.todo if a["id"] != rid]
                raise TimeoutError
            return box.results.pop(rid)
        finally:
            box.waiting.discard(rid)
            box.results.pop(rid, None)


def dispatch(
    asked_on: Device, name: str, args: dict[str, Any], said: str = ""
) -> tuple[Device, Any]:
    """Run a PC tool on the right device. Returns the device and its answer: text, or
    {"confirm": question, "pending": id} when the device wants a yes first, or
    {"final": text} for a private answer that only the user may see."""
    device = target(asked_on, said)
    if not online(device):
        return device, f"{device.name} isn't connected right now, so I didn't do it."
    with _COND:
        able = name in _box(device).tools
    if not able:
        return device, f"{device.name} can't do that ({name}). Nothing was done."
    try:
        out = _send(
            device,
            {"tool": name, "args": args, "said": said[:500]},
            RESULT_SECONDS,
        )
    except TimeoutError:
        return (
            device,
            f"{device.name} didn't answer in time; I can't tell if it was done.",
        )
    if (
        isinstance(out, dict)
        and isinstance(out.get("confirm"), str)
        and isinstance(out.get("pending"), str)
    ):
        return device, {
            "confirm": out["confirm"][:500],
            "pending": out["pending"][:64],
        }
    if isinstance(out, dict) and isinstance(out.get("final"), str):
        return device, {"final": out["final"][:MAX_RESULT]}
    text = out if isinstance(out, str) else json.dumps(out, ensure_ascii=False)
    return device, text[:MAX_RESULT]


def confirm(device_id: str, pending: str) -> str:
    """The user said yes: tell the device to run the action it prepared. Only the id
    travels, so nothing between the question and the yes can change the action."""
    device = next((d for d in load() if d.id == device_id), None)
    if device is None:
        return "That device isn't paired any more."
    if not online(device):
        return f"{device.name} isn't connected right now, so I didn't do it."
    try:
        out = _send(device, {"confirm": pending}, RESULT_SECONDS)
    except TimeoutError:
        return f"{device.name} didn't answer in time; I can't tell if it was done."
    return (out if isinstance(out, str) else json.dumps(out))[:MAX_RESULT]


# -- command line ----------------------------------------------------------------


def _main(argv: list[str]) -> int:
    import argparse

    p = argparse.ArgumentParser(prog="python -m ultron.devices")
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("add", help="pair a device; prints its key once")
    a.add_argument("name")
    a.add_argument("--kind", choices=KINDS, required=True)
    a.add_argument(
        "--share-keys",
        action="store_true",
        help="let it copy this server's AI keys, to work without the server",
    )
    sub.add_parser("list", help="the paired devices")
    r = sub.add_parser("remove", help="its key stops working at once")
    r.add_argument("name")
    sub.add_parser("forget-voice", help="so the owner's voice can be learned again")
    ns = p.parse_args(argv)
    if ns.cmd == "forget-voice":
        from ultron import voice_id

        print("forgotten" if voice_id.forget() else "no voice was learned")
        return 0
    if ns.cmd == "add":
        try:
            _device, key = add(ns.name, ns.kind, ns.share_keys)
        except ValueError as exc:
            print(f"error: {exc}")
            return 1
        print(key)
    elif ns.cmd == "list":
        for d in load():
            keys = " shares-keys" if d.share_keys else ""
            print(f"{d.id} {d.kind} {d.name}{keys}")
    elif not remove(ns.name):
        print(f"error: no device called {ns.name}")
        return 1
    else:
        print("removed")
    return 0


if __name__ == "__main__":
    import sys

    raise SystemExit(_main(sys.argv[1:]))
