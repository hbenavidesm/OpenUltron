"""Building Ultron.app. Apple's tools are faked, so this runs on any OS; compiling
Ultron.swift itself needs a Mac."""

from __future__ import annotations

import plistlib
import subprocess
from pathlib import Path

import pytest

from ultron import mac_app


@pytest.fixture
def tools(monkeypatch):
    """Apple's tools: `fail` names the one that breaks."""
    state = {"fail": "", "ran": []}

    def run(command, **_):
        name = "find" if "--find" in command else Path(command[0]).name
        name = "swiftc" if "swiftc" in command and name != "find" else name
        state["ran"].append(name)
        if name == "swiftc":
            Path(command[command.index("-o") + 1]).write_text("program")
        bad = name == state["fail"]
        return subprocess.CompletedProcess(command, int(bad), "", "boom" if bad else "")

    monkeypatch.setattr(mac_app.subprocess, "run", run)
    return state


def test_builds_checks_and_installs(tools, tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", "/opt/homebrew/bin:/usr/bin")
    app = mac_app.build(tmp_path / "Applications" / "Ultron.app")
    info = plistlib.loads((app / "Contents" / "Info.plist").read_bytes())
    assert info["UltronPython"] == mac_app.sys.executable
    assert info["UltronRoot"] == str(mac_app.ROOT)
    assert info["UltronPath"] == "/opt/homebrew/bin:/usr/bin"
    assert info["NSMicrophoneUsageDescription"]
    assert (app / "Contents" / "Resources" / "icon.icns").stat().st_size > 0
    assert tools["ran"] == ["find", "swiftc", "codesign", "Ultron"]
    assert [p.name for p in app.parent.iterdir()] == ["Ultron.app"]  # nothing left over
    mac_app.build(app)  # again, over its own app


@pytest.mark.parametrize("step", ["find", "swiftc", "codesign", "Ultron"])
def test_a_failed_build_keeps_the_app_that_works(tools, tmp_path, step):
    app = mac_app.build(tmp_path / "Ultron.app")
    (app / "mark").write_text("old")
    tools["fail"] = step
    with pytest.raises(mac_app.BuildError):
        mac_app.build(app)
    assert (app / "mark").read_text() == "old"


def test_never_replaces_somebody_elses_app(tools, tmp_path):
    app = tmp_path / "Ultron.app"
    app.mkdir()
    with pytest.raises(mac_app.BuildError, match="otra app"):
        mac_app.build(app)
    assert app.is_dir() and not tools["ran"]
