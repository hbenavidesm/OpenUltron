"""Phone link: lets the owner's paired phone reach this Ultron from off the PC.

Ultron only answers requests addressed to this PC (localhost). The Android app
reaches it through Tailscale (`tailscale serve`), so its requests name another
host. Those are refused unless they carry the pairing key from
~/.openjarvis/phone.key in the X-Ultron-Phone header. The key is made on the PC
(Settings > Phone), shown once to type into the phone, and never committed.
Unpairing deletes it, which locks every phone out at once.
"""

from __future__ import annotations

import os
import secrets
from pathlib import Path

from ultron.core.paths import get_config_dir

KEY = get_config_dir() / "phone.key"
HEADER = "x-ultron-phone"
LOCAL_HOSTS = {"127.0.0.1", "localhost", "[::1]"}
# Server mode: the only routes a paired device may reach (the voice brain and its
# speech helpers). The inherited agent API, which can run shell commands, is not
# among them. /health carries no data and needs no key, so a service manager can
# probe it.
SERVER_ROUTES = ("/v1/ultron/", "/v1/speech/")
OPEN_ROUTES = ("/health",)


def server_mode() -> bool:
    """ULTRON_SERVER_MODE=1: Ultron runs on a shared or always-on machine.

    Nothing is trusted for being "local": the Host header says where a request
    was addressed, not who sent it, so on a machine with other users or
    containers every caller must carry the pairing key. Pairing is then done
    from a shell (`python -m ultron.phone_link pair`), never over HTTP.
    """
    return os.environ.get("ULTRON_SERVER_MODE", "").strip().lower() in (
        "1",
        "true",
        "yes",
        "on",
    )


def write_secret(path: Path, text: str) -> None:
    """Write a secret readable by its owner only (0600), in a 0700 directory.

    The file is created with that mode instead of being narrowed afterwards, so
    there is no moment at which another user of the machine can read it.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        path.parent.chmod(0o700)
    except OSError:  # not ours to change (or Windows): the file mode still holds
        pass
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(text)
    try:
        path.chmod(0o600)  # an older, wider file keeps its mode through O_TRUNC
    except OSError:
        pass


def paired() -> bool:
    return KEY.exists()


def pair() -> str:
    """Make the pairing key if missing (idempotent) and return it."""
    if not KEY.exists():
        write_secret(KEY, secrets.token_urlsafe(24))
    return KEY.read_text(encoding="utf-8").strip()


def unpair() -> None:
    KEY.unlink(missing_ok=True)


def verify(token: str | None) -> bool:
    """Is this the shared phone key, or the key of one of the paired devices?"""
    if not token:
        return False
    from ultron import devices

    if devices.identify(token) is not None:
        return True
    return is_shared_key(token)


def is_shared_key(token: str | None) -> bool:
    if not token or not KEY.exists():
        return False
    return secrets.compare_digest(
        token.strip(), KEY.read_text(encoding="utf-8").strip()
    )


def host_of(header: str | None) -> str:
    """Host header without its port ("[::1]:8001" -> "[::1]")."""
    host = (header or "").lower()
    return host[: host.find("]") + 1] if host.startswith("[") else host.split(":")[0]


def is_local(headers) -> bool:  # noqa: ANN001  (any mapping with lowercase .get)
    """Addressed to this PC and not relayed. `tailscale serve` may forward with a
    local Host; its X-Forwarded-For / Tailscale-User-Login still mark it remote.
    Never in server mode: there the Host header proves nothing (see server_mode)."""
    if server_mode():
        return False
    return (
        host_of(headers.get("host")) in LOCAL_HOSTS
        and not headers.get("x-forwarded-for")
        and not headers.get("tailscale-user-login")
    )


def guard_middleware(app):  # noqa: ANN001, ANN201
    """ASGI guard: a request addressed to another host needs the pairing key.

    Covers every route (not only /v1/ultron), so `tailscale serve` exposes
    nothing to the tailnet without the key. CORS preflights never reach here:
    CORSMiddleware sits outside and answers them itself.
    """

    async def guarded(scope, receive, send):  # noqa: ANN001
        if scope["type"] in ("http", "websocket"):
            raw = scope["headers"]
            headers = {k.decode("latin-1"): v.decode("latin-1") for k, v in raw}
            path = scope.get("path", "")
            strict = server_mode()
            if strict and scope["type"] == "http" and path in OPEN_ROUTES:
                await app(scope, receive, send)
                return
            if not is_local(headers) and not verify(headers.get(HEADER)):
                if scope["type"] == "websocket":
                    await receive()  # the connect message
                    await send({"type": "websocket.close", "code": 1008})
                    return
                from starlette.responses import JSONResponse

                await JSONResponse({"detail": "Phone not paired"}, status_code=403)(
                    scope, receive, send
                )
                return
            if strict and not path.startswith(SERVER_ROUTES):
                # Even with the key: the rest of the API is not served here.
                if scope["type"] == "websocket":
                    await receive()
                    await send({"type": "websocket.close", "code": 1008})
                    return
                from starlette.responses import JSONResponse

                await JSONResponse({"detail": "Not found"}, status_code=404)(
                    scope, receive, send
                )
                return
        await app(scope, receive, send)

    return guarded


def _main(argv: list[str]) -> int:
    """`python -m ultron.phone_link pair|unpair|status`, for a machine with no HUD
    (server mode, where pairing over HTTP is refused). Run it as the user Ultron
    runs as. `pair` prints the key once to the terminal, never to a log."""
    cmd = argv[0] if argv else ""
    if cmd == "pair":
        print(pair())
    elif cmd == "unpair":
        unpair()
        print("unpaired")
    elif cmd == "status":
        print("paired" if paired() else "not paired")
    else:
        print("usage: python -m ultron.phone_link pair|unpair|status")
        return 2
    return 0


if __name__ == "__main__":
    import sys

    raise SystemExit(_main(sys.argv[1:]))
