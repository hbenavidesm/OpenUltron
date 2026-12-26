"""macOS paths of the desktop app: login item, offline voice, HUD browser, tools
outside PATH, notifications, and running without a menu bar icon.

They run on any OS: the platform is switched with IS_MAC, and nothing here
opens a window, a microphone or a real macOS program.
"""

from __future__ import annotations

import plistlib
import sys
import types
from pathlib import Path

import pytest

ultron_desktop = pytest.importorskip("ultron.ultron_desktop")
pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="POSIX-only paths")


@pytest.fixture
def mac(monkeypatch):
    monkeypatch.setattr(ultron_desktop, "IS_MAC", True)
    monkeypatch.setattr(ultron_desktop, "IS_WIN", False)


def test_autostart_writes_and_removes_the_launch_agent(mac, monkeypatch, tmp_path):
    agent = tmp_path / "LaunchAgents" / "io.openultron.desktop.plist"
    xdg = tmp_path / "autostart" / "ultron.desktop"
    monkeypatch.setattr(ultron_desktop, "LAUNCH_AGENT", agent)
    monkeypatch.setattr(ultron_desktop, "AUTOSTART", xdg)
    monkeypatch.setenv("PATH", "/opt/homebrew/bin:/usr/bin")
    assert not ultron_desktop.autostart_on()
    ultron_desktop.set_autostart(True)
    assert ultron_desktop.autostart_on()
    entry = plistlib.loads(agent.read_bytes())
    assert entry["Label"] == "io.openultron.desktop"
    assert entry["ProgramArguments"] == [sys.executable, "-m", "ultron.ultron_desktop"]
    assert entry["RunAtLoad"] is True
    # launchd starts it with a bare PATH: Homebrew's tools must still be found.
    assert entry["EnvironmentVariables"] == {"PATH": "/opt/homebrew/bin:/usr/bin"}
    assert not xdg.exists()  # never the Linux entry on a Mac
    ultron_desktop.set_autostart(False)
    assert not ultron_desktop.autostart_on()
    ultron_desktop.set_autostart(False)  # already off: no error


def test_offline_voice_is_say_with_the_text_on_stdin(mac, monkeypatch, tmp_path):
    out = tmp_path / "said.txt"
    say = tmp_path / "say"
    say.write_text(f"#!/bin/sh\n/bin/cat > {out}\n")
    say.chmod(0o755)
    monkeypatch.setattr(ultron_desktop, "_MAC_SAY", say)
    monkeypatch.setenv("PATH", str(tmp_path / "empty"))  # no espeak anywhere
    mouth = ultron_desktop.Mouth.__new__(ultron_desktop.Mouth)
    mouth.gen = 0
    mouth._local("-v evil, hello", 0)
    assert out.read_text() == "-v evil, hello"  # stdin, so never read as a flag


def test_offline_voice_without_say_falls_back_and_never_raises(
    mac, monkeypatch, tmp_path
):
    monkeypatch.setattr(ultron_desktop, "_MAC_SAY", tmp_path / "missing")
    monkeypatch.setenv("PATH", str(tmp_path))
    mouth = ultron_desktop.Mouth.__new__(ultron_desktop.Mouth)
    mouth.gen = 0
    mouth._local("hello", 0)  # logs a warning, says nothing


def _bundle(root: Path, app: str, name: str) -> Path:
    exe = root / "Applications" / app / "Contents" / "MacOS" / name
    exe.parent.mkdir(parents=True)
    exe.write_text("#!/bin/sh\n")
    exe.chmod(0o755)
    return exe


def test_finds_a_chromium_browser_in_the_users_applications(mac, monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("PATH", str(tmp_path / "empty"))
    for var in ("ProgramFiles", "ProgramFiles(x86)"):
        monkeypatch.delenv(var, raising=False)
    _bundle(tmp_path, "Brave Browser.app", "Brave Browser")
    chrome = _bundle(tmp_path, "Google Chrome.app", "Google Chrome")
    if Path("/Applications").is_dir():  # a real Mac: its own browsers come first
        assert ultron_desktop._find_browser() is not None
    else:
        assert ultron_desktop._find_browser() == chrome  # Chrome is tried before Brave


def test_no_app_bundle_lookup_off_macos(monkeypatch, tmp_path):
    monkeypatch.setattr(ultron_desktop, "IS_MAC", False)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("PATH", str(tmp_path / "empty"))
    for var in ("ProgramFiles", "ProgramFiles(x86)"):
        monkeypatch.delenv(var, raising=False)
    _bundle(tmp_path, "Google Chrome.app", "Google Chrome")
    assert ultron_desktop._find_browser() is None


def test_tools_outside_path_are_found_in_homebrew_folders(mac, monkeypatch, tmp_path):
    brew = tmp_path / "homebrew" / "bin"
    brew.mkdir(parents=True)
    for name in ("ollama", "omniroute"):
        exe = brew / name
        exe.write_text("#!/bin/sh\n")
        exe.chmod(0o755)
    (brew / "notrunnable").write_text("")
    monkeypatch.setattr(
        ultron_desktop, "_MAC_BIN_DIRS", (str(tmp_path / "none"), str(brew))
    )
    monkeypatch.setenv("PATH", str(tmp_path / "empty"))
    for var in ("APPDATA", "LOCALAPPDATA"):
        monkeypatch.delenv(var, raising=False)
    assert ultron_desktop._ollama_cmd() == str(brew / "ollama")
    assert ultron_desktop._omniroute_cmd() == str(brew / "omniroute")
    assert ultron_desktop._mac_tool("notrunnable") is None
    assert ultron_desktop._mac_tool("missing") is None
    monkeypatch.setattr(ultron_desktop, "IS_MAC", False)
    assert ultron_desktop._ollama_cmd() is None  # Linux and Windows are unchanged


def test_notification_text_is_an_argument_not_script(mac, monkeypatch):
    calls = []
    monkeypatch.setattr(
        ultron_desktop.subprocess, "run", lambda cmd, **kw: calls.append((cmd, kw))
    )
    evil = 'x" & (do shell script "touch /tmp/pwned") & "' + "y" * 400
    app = object.__new__(ultron_desktop.UltronApp)
    app.icon = ultron_desktop._NoTray()
    app.notify(evil)
    ((cmd, kw),) = calls
    assert cmd[0] == "/usr/bin/osascript" and kw["check"] is False and kw["timeout"]
    assert cmd[-2] == "--" and cmd[-1] == evil[:250]
    assert not any("pwned" in part for part in cmd[:-1])  # the script itself is fixed


def test_notification_failure_is_swallowed(mac, monkeypatch):
    def boom(*_a, **_k):
        raise OSError("no osascript")

    monkeypatch.setattr(ultron_desktop.subprocess, "run", boom)
    app = object.__new__(ultron_desktop.UltronApp)
    app.icon = ultron_desktop._NoTray()
    app.notify("hello")


def _app_without_tray(monkeypatch, icon_error):
    """UltronApp.run() with a tray that cannot start, a fake orb and no threads."""
    events = []

    class _Icon:
        def __init__(self, *_a, **_k):
            if icon_error == "create":
                raise RuntimeError("no menu bar")

        def run_detached(self):
            if icon_error == "run":
                raise RuntimeError("no run loop")

    class _Thread:
        def __init__(self, *_a, **_k):
            pass

        def start(self):
            events.append("boot")

    class _Widget:
        def __init__(self, app):
            self.app = app

        def run(self):
            events.append(type(self.app.icon).__name__)

    monkeypatch.setitem(sys.modules, "pystray", types.SimpleNamespace(Icon=_Icon))
    monkeypatch.setattr(ultron_desktop.threading, "Thread", _Thread)
    monkeypatch.setattr(ultron_desktop, "Widget", _Widget)
    monkeypatch.setattr(ultron_desktop, "report_state", lambda _s: None)
    app = object.__new__(ultron_desktop.UltronApp)
    app.done = False
    app.state = ""
    app.mode = ""
    app._image = lambda _color: None
    app.menu = lambda: None
    return app, events


@pytest.mark.parametrize("icon_error", ["create", "run"])
def test_runs_with_the_orb_only_when_the_menu_bar_icon_fails(
    mac, monkeypatch, icon_error
):
    app, events = _app_without_tray(monkeypatch, icon_error)
    app.run()
    assert events == ["boot", "_NoTray"]
    # The voice states still reach the orb and the HUD without a tray icon.
    app.set_state("hearing")
    assert app.state == "hearing"
    # Quit from the orb's own menu ends the app.
    app.mouth = types.SimpleNamespace(stop=lambda: events.append("mouth"))
    monkeypatch.setattr(
        ultron_desktop, "stop_services", lambda: events.append("services")
    )
    app.quit(app.icon, None)
    assert app.done and events[-2:] == ["mouth", "services"]


def test_a_tray_failure_is_still_an_error_off_macos(monkeypatch):
    monkeypatch.setattr(ultron_desktop, "IS_MAC", False)
    monkeypatch.setattr(ultron_desktop, "IS_WIN", False)
    app, _ = _app_without_tray(monkeypatch, "create")
    with pytest.raises(RuntimeError, match="no menu bar"):
        app.run()


def test_label_font_is_a_macos_font(mac):
    family, size, weight = ultron_desktop.widget_label_font(96)
    assert family == "Helvetica Neue" and size < 0 and weight == "bold"


@pytest.fixture
def mac_app(mac, monkeypatch, tmp_path):
    app = tmp_path / "Ultron.app"
    app.mkdir()
    monkeypatch.setenv("ULTRON_MAC_APP", str(app))
    return str(app)


def test_the_app_shows_its_own_window_instead_of_a_browser(mac_app, monkeypatch):
    ran = []
    monkeypatch.setattr(
        ultron_desktop.subprocess, "Popen", lambda a, **_: ran.append(a)
    )
    ultron_desktop.open_hud()
    assert ran == [["/usr/bin/open", "-a", mac_app]]


def test_login_item_opens_the_app(mac_app, monkeypatch, tmp_path):
    agent = tmp_path / "LaunchAgents" / "io.openultron.desktop.plist"
    monkeypatch.setattr(ultron_desktop, "LAUNCH_AGENT", agent)
    ultron_desktop.set_autostart(True)
    entry = plistlib.loads(agent.read_bytes())
    assert entry["ProgramArguments"] == ["/usr/bin/open", "-a", mac_app]


def test_a_missing_app_is_ignored(mac, monkeypatch, tmp_path):
    monkeypatch.setenv("ULTRON_MAC_APP", str(tmp_path / "Gone.app"))
    assert ultron_desktop._mac_app() == ""


def test_quitting_the_app_stops_the_services(monkeypatch):
    done = []
    monkeypatch.setattr(
        ultron_desktop, "stop_services", lambda: done.append("services")
    )
    monkeypatch.setattr(ultron_desktop.logging, "shutdown", lambda: None)
    monkeypatch.setattr(ultron_desktop.os, "_exit", lambda code: done.append(code))
    app = object.__new__(ultron_desktop.UltronApp)
    app.mouth = types.SimpleNamespace(stop=lambda: done.append("voice"))
    app._terminated(15, None)
    assert done == ["voice", "services", 0]


def test_a_second_copy_tells_the_app_ultron_is_already_running(
    mac_app, monkeypatch, tmp_path
):
    monkeypatch.setattr(ultron_desktop, "HOME_DIR", tmp_path)
    monkeypatch.setattr(ultron_desktop, "already_running", lambda: True)
    monkeypatch.setattr(sys, "argv", ["ultron_desktop", "--child"])
    with pytest.raises(SystemExit) as stopped:
        ultron_desktop.main()
    assert stopped.value.code == 75
