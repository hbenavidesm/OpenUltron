"""Build Ultron.app, a native macOS window for this installation of Ultron.

    .venv/bin/python -m ultron.mac_app

It compiles Ultron.swift with Apple's command line tools and puts the app in
Applications. The app runs Ultron from this folder and its .venv, so it only works on
this Mac and has to be built again if the folder moves. It is signed for this Mac only
(ad hoc), which is enough because it was never downloaded.
"""

from __future__ import annotations

import os
import plistlib
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SOURCE = Path(__file__).with_name("Ultron.swift")
ICON = ROOT / "frontend" / "src-tauri" / "icons" / "icon.icns"
BUNDLE_ID = "io.openultron.mac"


class BuildError(Exception):
    """Something the person has to fix; the text says what."""


def info_plist(python: str, root: str, path: str) -> dict:
    """Info.plist. macOS stops an app that uses the microphone without saying why."""
    return {
        "CFBundleName": "Ultron",
        "CFBundleDisplayName": "Ultron",
        "CFBundleIdentifier": BUNDLE_ID,
        "CFBundleExecutable": "Ultron",
        "CFBundleIconFile": "icon",
        "CFBundlePackageType": "APPL",
        "CFBundleShortVersionString": "1.0",
        "CFBundleVersion": "1",
        "CFBundleDevelopmentRegion": "es",
        "CFBundleLocalizations": ["es", "en"],
        "LSMinimumSystemVersion": "12.0",
        "NSHighResolutionCapable": True,
        "NSMicrophoneUsageDescription": "Ultron te escucha para responder a tu voz.",
        "NSCameraUsageDescription": "Ultron usa la cámara solo en el modo Visión.",
        "NSAppleEventsUsageDescription": "Ultron maneja otras apps si se lo pides.",
        # Plain http to this Mac only; everything else keeps needing https.
        "NSAppTransportSecurity": {"NSAllowsLocalNetworking": True},
        "UltronPython": python,
        "UltronRoot": root,
        "UltronPath": path,
    }


def destination() -> Path:
    """/Applications, or the person's own one when that needs an administrator."""
    shared = Path("/Applications")
    folder = shared if os.access(shared, os.W_OK) else Path.home() / "Applications"
    return folder / "Ultron.app"


def check_replaceable(app: Path) -> None:
    """Refuse to overwrite an Ultron.app that this command didn't make."""
    if not app.exists():
        return
    try:
        info = plistlib.loads((app / "Contents" / "Info.plist").read_bytes())
    except (OSError, plistlib.InvalidFileException):
        info = {}
    if info.get("CFBundleIdentifier") != BUNDLE_ID:
        raise BuildError(f"{app} es otra app. Muévela o bórrala y vuelve a intentarlo.")


def _run(*command: str) -> None:
    done = subprocess.run(command, capture_output=True, text=True)
    if done.returncode:
        raise BuildError(
            f"Falló {Path(command[0]).name}:\n{(done.stderr or done.stdout).strip()}"
        )


def build(app: Path) -> Path:
    """Compile, check and sign the app, and only then put it in place."""
    check_replaceable(app)
    found = subprocess.run(
        ["/usr/bin/xcrun", "--find", "swiftc"], capture_output=True, text=True
    )
    if found.returncode:
        raise BuildError(
            "Faltan las herramientas de Apple. Ejecuta: xcode-select --install\n"
            "Cuando terminen de instalarse, repite este comando."
        )
    app.parent.mkdir(parents=True, exist_ok=True)
    # Next to the final place, so the last step is a rename and never half an app.
    with tempfile.TemporaryDirectory(prefix=".ultron-", dir=app.parent) as tmp:
        new = Path(tmp) / "Ultron.app"
        contents = new / "Contents"
        (contents / "MacOS").mkdir(parents=True)
        (contents / "Resources").mkdir()
        # sys.executable as it is: resolving the link would leave the .venv.
        info = info_plist(sys.executable, str(ROOT), os.environ.get("PATH", ""))
        (contents / "Info.plist").write_bytes(plistlib.dumps(info))
        shutil.copyfile(ICON, contents / "Resources" / "icon.icns")
        program = contents / "MacOS" / "Ultron"
        _run(
            "/usr/bin/xcrun", "swiftc", "-O", "-swift-version", "5",
            "-parse-as-library", "-framework", "Cocoa", "-framework", "WebKit",
            "-o", str(program), str(SOURCE),
        )  # fmt: skip
        _run("/usr/bin/codesign", "--force", "--sign", "-", str(new))
        _run(str(program), "--check")
        if app.exists():
            app.rename(Path(tmp) / "old.app")
        new.rename(app)
    return app


def main() -> int:
    if sys.platform != "darwin":
        print("Esto solo funciona en un Mac.")
        return 1
    try:
        app = build(destination())
    except (BuildError, OSError) as exc:
        print(exc)
        return 1
    print(f"Listo: {app}\nÁbrela desde Aplicaciones o con: open '{app}'")
    return 0
