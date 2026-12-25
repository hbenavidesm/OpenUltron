"""Link this computer to the owner's Ultron server, and keep working without it.

The desktop app and the HUD always talk to the Ultron on this computer. When it is
linked and the server answers, this module relays the conversation to the server
(one memory, one set of accounts); when it does not, the request is answered here,
by this computer's own brain. Nothing else in the app has to know which it was.

A second connection goes the other way round: this computer polls the server for
things to do here ("open the browser" said to this computer) and runs them. It
decides itself what it will run (`local_tools`), the usual gates of those tools
apply, and an action that needs a yes is kept here: the server only gets an id.

`python -m ultron.server_link set https://dev.tail1234.ts.net` asks for the device
key made on the server (`python -m ultron.devices add`); `status` and `clear`.
"""

from __future__ import annotations

import json
import logging
import re
import secrets
import sys
import threading
import time
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit

import httpx

from ultron import languages, phone_link
from ultron.core.paths import get_config_dir

logger = logging.getLogger(__name__)

FILE = get_config_dir() / "server-link.json"
CONNECT_SECONDS = 3.0
MAX_BODY = 25_000_000  # a reply may carry a camera frame
_REPLIES = ("/v1/ultron/reply", "/v1/ultron/reply/stream")
_VOICE = "/v1/ultron/voice"
_VOICE_CHECK = "/v1/ultron/voice/check"
_RELAYED = frozenset({*_REPLIES, _VOICE, _VOICE_CHECK, "/v1/ultron/history"})
# About this computer's own window or voice setup: never the server's business.
_ABOUT_WINDOW = re.compile(
    r"\b(pilot|vision|camera|video|sentinel) mode\b|\bmy voice\b|\bhumanoid\b"
    r"|\bhologram\b|\b(restart|reboot|reload) (yourself|ultron)\b"
    r"|\bmodo (de )?(pilot[oe]|visi[oó]n|c[aá]mara|orbe)\b|\bmi voz\b|\bhumanoide\b"
    r"|\bholograma\b|\brein[ií]ciate\b|\breinicia a? ?ultron\b",
    re.I,
)
_LOST = (
    " I lost the connection to the server while it was working on that,"
    " so I can't tell whether it was done. Check before asking again."
)


@dataclass(frozen=True)
class Link:
    url: str
    key: str

    @property
    def headers(self) -> dict[str, str]:
        return {phone_link.HEADER: self.key}


def check_url(url: str) -> str:
    """The server's base address, or ValueError. HTTPS only: the key and everything
    said travel on it."""
    parts = urlsplit(url.strip())
    if (
        parts.scheme != "https"
        or not parts.hostname
        or parts.username
        or parts.password
        or parts.query
        or parts.fragment
        or parts.path not in ("", "/")
    ):
        raise ValueError("the address must look like https://name.tailnet.ts.net")
    return f"https://{parts.netloc}"


def load() -> Link | None:
    """The saved link. None when there is none, or on the server itself."""
    if phone_link.server_mode():
        return None
    try:
        raw = json.loads(FILE.read_text(encoding="utf-8"))
        return Link(check_url(raw["url"]), str(raw["key"]))
    except FileNotFoundError:
        return None
    except (OSError, ValueError, KeyError, TypeError) as exc:
        logger.warning("Ignoring an unreadable server link: %s", type(exc).__name__)
        return None


def save(url: str, key: str) -> Link:
    link = Link(check_url(url), key.strip())
    if not link.key:
        raise ValueError("the device key is empty")
    phone_link.write_secret(FILE, json.dumps({"url": link.url, "key": link.key}))
    return link


def clear() -> bool:
    try:
        FILE.unlink()
    except FileNotFoundError:
        return False
    return True


def whoami(link: Link) -> dict[str, str]:
    """The device the server knows this key as. Raises when it can't be reached or
    the key is refused."""
    r = httpx.get(f"{link.url}/v1/ultron/device", headers=link.headers, timeout=10)
    r.raise_for_status()
    return r.json()


# -- things to do here ---------------------------------------------------------


def local_tools() -> set[str]:
    """What the server may ask of this computer: only what works on this system,
    minus what the user switched off here."""
    from ultron.server.ultron_brain import _tools_off

    everywhere = {
        "open_app",
        "open_website",
        "close_app",
        "system_status",
        "find_files",
        "open_file",
        "move_file",
    }
    more = {
        "darwin": {"media_control", "lock_pc", "power", "read_clipboard"},
        "win32": {
            "media_control",
            "lock_pc",
            "power",
            "read_clipboard",
            "read_screen",
            "set_brightness",
            "clean_temp_files",
            "startup_apps",
            "set_startup_app",
            "app_usage",
        },
    }
    return (everywhere | more.get(sys.platform, set())) - _tools_off()


class Agent:
    """Polls the server and runs what it asks for, one thing at a time."""

    PENDING_SECONDS = 120

    def __init__(self, link: Link):
        self.link = link
        self.online = False
        self._pending: dict[str, tuple[float, Any, str, dict[str, Any]]] = {}

    def handle(self, action: dict[str, Any]) -> Any:
        """Do one action. Never raises: the server waits for an answer."""
        name = str(action.get("tool") or "confirm")
        try:
            result = (
                self._confirmed(str(action["confirm"]))
                if "confirm" in action
                else self._run(name, action.get("args"), str(action.get("said") or ""))
            )
        except Exception as exc:
            logger.warning("%s from the server failed", name, exc_info=True)
            result = f"That didn't work: {type(exc).__name__}: {exc}"[:300]
        return json.loads(json.dumps(result, default=str))

    def _run(self, name: str, args: Any, said: str) -> Any:
        from ultron.server import app_tracker, assistant_tools, pc_control
        from ultron.server.ultron_brain import log_action

        if name not in local_tools():
            return f"This computer doesn't allow {name}."
        args = args if isinstance(args, dict) else {}
        if name == "app_usage":
            out: Any = app_tracker.usage(args.get("day", "today"))
        else:
            mod = next(m for m in (pc_control, assistant_tools) if name in m.NAMES)
            out = mod.run(name, args, said)
            if isinstance(out, dict) and "confirm" in out:
                pending = secrets.token_hex(8)
                now = time.monotonic()
                self._pending = {
                    k: v
                    for k, v in self._pending.items()
                    if now - v[0] < self.PENDING_SECONDS
                }
                self._pending[pending] = (now, mod, out["action"], out["args"])
                out = {"confirm": out["confirm"], "pending": pending}
            elif isinstance(out, dict) and "untrusted" in out:
                out = out["data"]
        log_action("server", name, args, str(out))
        return out

    def _confirmed(self, pending: str) -> str:
        from ultron.server.ultron_brain import log_action

        at, mod, action, args = self._pending.pop(pending, (0.0, None, "", {}))
        if mod is None or time.monotonic() - at > self.PENDING_SECONDS:
            return "That request expired, so I didn't do it. Ask me again."
        result = mod.execute(action, args)
        log_action("server", f"approved:{action}", args, result)
        return result

    def step(self, client: httpx.Client, results: list[dict]) -> list[dict]:
        """One poll: hand in results, run what comes back, return the new results."""
        r = client.post(
            f"{self.link.url}/v1/ultron/device/poll",
            headers=self.link.headers,
            json={
                "tools": sorted(local_tools()),
                "results": results,
                "wait": self.online,  # the first one only says "I'm here"
            },
        )
        r.raise_for_status()
        data = r.json()
        if not self.online:
            logger.info("Connected to the Ultron server")
        self.online = True
        for ev in data.get("events", []):
            from ultron.server import assistant_tools

            assistant_tools.push_event(str(ev["kind"]), str(ev["text"]))
        return [
            {"id": a.get("id"), "result": self.handle(a)}
            for a in data.get("actions", [])
        ]

    def run(self) -> None:
        results: list[dict] = []
        timeout = httpx.Timeout(20.0, connect=CONNECT_SECONDS)
        with httpx.Client(timeout=timeout) as client:
            while True:
                try:
                    results = self.step(client, results)
                    continue
                except httpx.HTTPStatusError as exc:
                    code = exc.response.status_code
                    why = "refused this key" if code == 403 else f"answered {code}"
                    pause = 60 if code == 403 else 5
                except Exception as exc:
                    why, pause = f"can't be reached ({type(exc).__name__})", 5
                results = []  # too late for them: the server has stopped waiting
                if self.online:
                    logger.warning("The Ultron server %s; answering here", why)
                self.online = False
                time.sleep(pause)


# -- relay -----------------------------------------------------------------------


def _answer_here(path: str, body: bytes) -> bool:
    """Requests that only this computer can answer, even when the server is there."""
    from ultron.server import ultron_brain

    if path not in _REPLIES:
        return False
    try:
        req = json.loads(body)
        conv = str(req.get("conversation_id", "voice"))
        said = next(
            (
                m.get("content")
                for m in reversed(req["messages"])
                if m["role"] == "user"
            ),
            "",
        )
    except (ValueError, KeyError, TypeError, AttributeError):
        return True  # malformed: the local route explains it
    return (
        ultron_brain._confirm_pending(conv)  # asked here, so answered here
        or (conv == "desktop" and ultron_brain.hud_listening())
        or (len(str(said)) < 80 and bool(_ABOUT_WINDOW.search(str(said))))
    )


def relay_middleware(app, agent: Agent):  # noqa: ANN001, ANN201
    """ASGI: sends the conversation to the server while it is online.

    Falls back to this computer only when the server cannot have started on the
    request. After that a second answer could do the same thing twice, so the user is
    told the connection was lost instead."""
    from starlette.requests import Request
    from starlette.responses import JSONResponse

    async def relayed(scope, receive, send):  # noqa: ANN001
        path = scope.get("path", "")
        if scope["type"] != "http" or path not in _RELAYED or not agent.online:
            return await app(scope, receive, send)
        if path == _VOICE and scope["method"] == "GET":
            return await app(scope, receive, send)

        body = bytearray()
        more = True
        while more:
            message = await receive()
            if message["type"] == "http.disconnect":
                return None
            body += message.get("body", b"")
            more = message.get("more_body", False)
            if len(body) > MAX_BODY:
                return await JSONResponse({"detail": "Too large"}, 413)(
                    scope, receive, send
                )
        body = bytes(body)
        given = False

        async def replay():  # noqa: ANN202 -- the body again, for the local route
            nonlocal given
            if given:
                return await receive()
            given = True
            return {"type": "http.request", "body": body, "more_body": False}

        async def here():  # noqa: ANN202
            return await app(scope, replay, send)

        # The same origin and content-type checks as the local route: without them any
        # web page could talk to the server through this computer.
        from fastapi import HTTPException

        from ultron.server.ultron_brain import _check

        request = Request(scope)
        try:
            _check(request, json_body=path in _REPLIES)
        except HTTPException as exc:
            return await JSONResponse({"detail": exc.detail}, exc.status_code)(
                scope, receive, send
            )
        if _answer_here(path, body):
            return await here()

        headers = dict(agent.link.headers)
        if kind := request.headers.get("content-type"):
            headers["content-type"] = kind
        timeout = httpx.Timeout(180.0, connect=CONNECT_SECONDS)
        started = False
        try:
            # A new connection each time: a kept one may be dead after a change of
            # network, and would hang instead of failing at once.
            async with (
                httpx.AsyncClient(timeout=timeout) as client,
                client.stream(
                    scope["method"],
                    f"{agent.link.url}{path}",
                    params=request.query_params,
                    headers=headers,
                    content=body,
                ) as r,
            ):
                if r.status_code in (403, 502, 503, 504) and path != _VOICE:
                    logger.warning("Server answered %d; answering here", r.status_code)
                    return await here()
                if path == _VOICE:  # the voice is learned (or forgotten) on both
                    if r.status_code >= 400:
                        logger.warning("Voice ID not changed there: %d", r.status_code)
                    return await here()
                if path == _VOICE_CHECK:
                    verdict = json.loads(await r.aread()) if r.is_success else {}
                    if verdict.get("owner") is not False and (
                        verdict.get("score") is None
                    ):
                        return await here()  # the server had nothing to judge by
                started = True
                await send(
                    {
                        "type": "http.response.start",
                        "status": r.status_code,
                        "headers": [
                            (
                                b"content-type",
                                r.headers.get("content-type", "text/plain").encode(),
                            ),
                            (b"cache-control", b"no-store"),
                            (b"x-ultron-answered-by", b"server"),
                        ],
                    }
                )
                chunks = _once(r.content) if path == _VOICE_CHECK else r.aiter_bytes()
                async for chunk in chunks:
                    await send(
                        {"type": "http.response.body", "body": chunk, "more_body": True}
                    )
        except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
            agent.online = False
            logger.warning(
                "Server unreachable (%s); answering here", type(exc).__name__
            )
            return await here()
        except httpx.HTTPError as exc:
            logger.warning("Lost the server mid-request: %s", type(exc).__name__)
            if path not in _REPLIES and not started:
                return await here()  # nothing with an effect was asked
            if not started:
                if path == _REPLIES[0]:
                    return await JSONResponse(
                        {"text": languages.say(_LOST.strip()), "draft_pending": False}
                    )(scope, receive, send)
                await send(
                    {
                        "type": "http.response.start",
                        "status": 200,
                        "headers": [(b"content-type", b"text/plain; charset=utf-8")],
                    }
                )
            tail = languages.say(_LOST).encode() if path == _REPLIES[1] else b""
            return await send({"type": "http.response.body", "body": tail})
        return await send({"type": "http.response.body", "body": b""})

    return relayed


async def _once(data: bytes):  # noqa: ANN202
    yield data


def install(app: Any) -> Agent | None:
    """Relay `app`'s conversation to the linked server, if this computer has one."""
    link = load()
    if link is None:
        return None
    agent = Agent(link)
    app.add_middleware(relay_middleware, agent=agent)
    threading.Thread(target=agent.run, daemon=True, name="ultron-server-link").start()
    return agent


# -- command line ------------------------------------------------------------------


def _main(argv: list[str]) -> int:
    cmd = argv[0] if argv else ""
    if cmd == "set" and len(argv) == 2:
        import getpass

        try:
            link = Link(check_url(argv[1]), getpass.getpass("Device key: ").strip())
            device = whoami(link)
            save(link.url, link.key)
        except ValueError as exc:
            print(f"error: {exc}")
            return 1
        except httpx.HTTPStatusError as exc:
            code = exc.response.status_code
            print(f"error: the server refused the key (HTTP {code})")
            return 1
        except httpx.HTTPError as exc:
            print(f"error: can't reach the server ({type(exc).__name__})")
            return 1
        print(f"linked as {device['name']}. Restart Ultron on this computer.")
        return 0
    if cmd == "clear":
        print("unlinked. Restart Ultron." if clear() else "not linked")
        return 0
    if cmd == "status":
        link = load()
        if link is None:
            print("not linked")
            return 0
        try:
            print(f"linked to {link.url} as {whoami(link)['name']}")
        except httpx.HTTPError as exc:
            print(f"linked to {link.url}, but it doesn't answer: {type(exc).__name__}")
            return 1
        return 0
    print("usage: python -m ultron.server_link set https://ADDRESS | status | clear")
    return 2


if __name__ == "__main__":
    raise SystemExit(_main(sys.argv[1:]))
