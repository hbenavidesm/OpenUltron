"""Server mode and secret files: on a shared machine nothing is trusted for being
"local", the agent API is not served, and secrets are the owner's eyes only."""

from __future__ import annotations

import stat
import sys

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from ultron import first_run, owner_lock, phone_link
from ultron.channels.telegram import _chat_allowed

LOCAL = {"origin": "http://localhost:5173", "host": "localhost"}
posix = pytest.mark.skipif(sys.platform == "win32", reason="POSIX file modes")


@pytest.fixture
def client(tmp_path, monkeypatch):
    from ultron.server import ultron_brain

    monkeypatch.setattr(phone_link, "KEY", tmp_path / "phone.key")
    monkeypatch.setattr(owner_lock, "KEY", tmp_path / "owner.key")
    monkeypatch.setenv("OPENJARVIS_HOME", str(tmp_path))
    monkeypatch.setattr(ultron_brain, "_tailnet_address", lambda: None)
    app = FastAPI()
    app.include_router(ultron_brain.ultron_router)

    @app.get("/health")
    def health():
        return {"status": "ok"}

    @app.post("/v1/managed-agents/run")  # stands in for the inherited agent API
    def run_agent():
        return {"ran": True}

    app.add_middleware(phone_link.guard_middleware)
    return TestClient(app)


@pytest.fixture
def strict(monkeypatch):
    monkeypatch.setenv("ULTRON_SERVER_MODE", "1")


@pytest.mark.parametrize("value", ["1", "true", "YES", " on "])
def test_server_mode_values(monkeypatch, value):
    monkeypatch.setenv("ULTRON_SERVER_MODE", value)
    assert phone_link.server_mode()


@pytest.mark.parametrize("value", ["", "0", "no", "off", "2"])
def test_server_mode_is_off_by_default(monkeypatch, value):
    monkeypatch.setenv("ULTRON_SERVER_MODE", value)
    assert not phone_link.server_mode()


def test_localhost_gets_nothing_without_the_key(client, strict):
    # Another user or a container on the same machine: a local Host is not enough.
    assert client.get("/v1/ultron/history", headers=LOCAL).status_code == 403
    assert client.get("/v1/ultron/phone", headers=LOCAL).status_code == 403
    assert client.post("/v1/managed-agents/run", headers=LOCAL).status_code == 403
    # Pairing over HTTP would hand the key to that caller: refused.
    assert client.post("/v1/ultron/phone", headers=LOCAL).status_code == 403
    assert not phone_link.paired()
    # The probe a service manager needs still answers, and says nothing.
    assert client.get("/health", headers=LOCAL).json() == {"status": "ok"}


def test_the_key_opens_the_brain_but_not_the_agent_api(client, strict):
    key = phone_link.pair()
    ok = {**LOCAL, phone_link.HEADER: key}
    assert client.get("/v1/ultron/phone", headers=ok).json() == {"paired": True}
    assert client.get("/v1/ultron/history", headers=ok).status_code == 200
    # The route that can run shell commands is not served at all.
    assert client.post("/v1/managed-agents/run", headers=ok).status_code == 404
    assert client.get("/docs", headers=ok).status_code == 404
    # A wrong key is still refused before anything else.
    bad = {**LOCAL, phone_link.HEADER: key + "x"}
    assert client.post("/v1/managed-agents/run", headers=bad).status_code == 403


def test_the_phone_key_cannot_take_or_remove_the_owner_lock(client, strict):
    key = phone_link.pair()
    owner_lock.enable()
    ok = {**LOCAL, phone_link.HEADER: key}
    assert client.post("/v1/ultron/owner", headers=ok).status_code == 403
    assert client.delete("/v1/ultron/owner", headers=ok).status_code == 403
    assert owner_lock.locked()


def test_owner_lock_stays_local_only_outside_server_mode(client):
    key = phone_link.pair()
    phone = {
        "origin": "http://tauri.localhost",
        "host": "pc.tail1234.ts.net",
        phone_link.HEADER: key,
    }
    assert client.post("/v1/ultron/owner", headers=phone).status_code == 403
    assert not owner_lock.locked()
    # This PC itself still can, as before.
    assert client.post("/v1/ultron/owner", headers=LOCAL).json()["locked"] is True
    assert client.delete("/v1/ultron/owner", headers=phone).status_code == 403
    assert owner_lock.locked()


def test_normal_mode_is_unchanged(client):
    assert client.get("/v1/ultron/history", headers=LOCAL).status_code == 200
    assert client.post("/v1/managed-agents/run", headers=LOCAL).json() == {"ran": True}


def _mode(path) -> int:
    return stat.S_IMODE(path.stat().st_mode)


@posix
def test_secret_files_are_owner_only(tmp_path, monkeypatch):
    monkeypatch.setattr(phone_link, "KEY", tmp_path / "conf" / "phone.key")
    monkeypatch.setattr(owner_lock, "KEY", tmp_path / "conf" / "owner.key")
    phone_link.pair()
    owner_lock.enable()
    keys = first_run.write_keys(
        {"NVIDIA_API_KEY": "nvapi-test"}, tmp_path / "conf" / "k.env"
    )
    assert _mode(phone_link.KEY) == _mode(owner_lock.KEY) == _mode(keys) == 0o600
    assert _mode(tmp_path / "conf") == 0o700
    assert "nvapi-test" in keys.read_text()
    assert not keys.with_suffix(".tmp").exists()


@posix
def test_a_wide_open_secret_is_narrowed_on_rewrite(tmp_path):
    path = tmp_path / "phone.key"
    path.write_text("old")
    path.chmod(0o644)
    phone_link.write_secret(path, "new")
    assert _mode(path) == 0o600 and path.read_text() == "new"


def test_pairing_from_a_shell(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(phone_link, "KEY", tmp_path / "phone.key")
    assert phone_link._main(["status"]) == 0
    assert phone_link._main(["pair"]) == 0
    out = capsys.readouterr().out.split()
    assert out[:2] == ["not", "paired"] and phone_link.verify(out[2])
    assert phone_link._main(["unpair"]) == 0 and not phone_link.paired()
    assert phone_link._main([]) == 2 and phone_link._main(["nope"]) == 2


@pytest.mark.parametrize(
    ("allowed", "chat", "ok"),
    [
        ("", "123", False),  # no list is nobody, not everybody
        (" , ", "123", False),
        (None, "123", False),
        ("123", "123", True),
        (" 123 , 456", "456", True),
        ("1234", "123", False),
        ("123", "", False),
    ],
)
def test_telegram_allowlist_fails_closed(allowed, chat, ok):
    assert _chat_allowed(allowed, chat) is ok


def test_auto_search_can_be_switched_off(monkeypatch):
    from ultron.server import ultron_brain

    calls = []
    monkeypatch.setattr(
        ultron_brain,
        "_run_tool",
        lambda conv, name, args, said: calls.append(name) or "r",
    )
    question = "what is the latest news about the election today"
    monkeypatch.delenv("ULTRON_DISABLE_AUTO_SEARCH", raising=False)
    ultron_brain._prefetch("t", question)
    before = list(calls)
    monkeypatch.setenv("ULTRON_DISABLE_AUTO_SEARCH", "1")
    calls.clear()
    assert ultron_brain._prefetch("t", question) is None
    assert before == ["web_search"] and calls == []


def test_unattended_agents_are_refused_in_server_mode(monkeypatch):
    from ultron.server.agent_manager_routes import _auto_confirm

    monkeypatch.delenv("ULTRON_SERVER_MODE", raising=False)
    assert _auto_confirm("run rm?") is True  # the owner's own PC, as before
    monkeypatch.setenv("ULTRON_SERVER_MODE", "1")
    assert _auto_confirm("run rm?") is False


def test_cloud_voice_can_be_switched_off(monkeypatch):
    from ultron import ultron_voice

    def sent(*_a, **_k):
        raise AssertionError("the reply was sent to Edge TTS")

    monkeypatch.setitem(sys.modules, "edge_tts", type("E", (), {"Communicate": sent}))
    monkeypatch.setenv("ULTRON_DISABLE_CLOUD_VOICE", "1")
    with pytest.raises(RuntimeError, match="switched off"):
        ultron_voice.synth("a private reply")
