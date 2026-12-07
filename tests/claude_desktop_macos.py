"""Open the signed Mac desktop on a fresh user and identify its extension entry point."""

import argparse
import os
import platform
import plistlib
import subprocess
import time
from pathlib import Path
from tempfile import TemporaryDirectory

import desktop_ui
from editor_install_link import stop_editor


def inspect(bundle, extension):
    if os.environ.get("RUNNER_ENVIRONMENT") != "github-hosted":
        raise RuntimeError(
            "Use a disposable macOS user for the cold installation check"
        )
    info = plistlib.loads((bundle / "Contents/Info.plist").read_bytes())
    print(
        "Claude Desktop",
        info["CFBundleShortVersionString"],
        platform.machine(),
        flush=True,
    )
    process = subprocess.Popen(
        [
            bundle / "Contents/MacOS" / info["CFBundleExecutable"],
            "--force-renderer-accessibility",
            "--disable-gpu",
        ],
        start_new_session=True,
    )
    try:
        with TemporaryDirectory() as temporary:
            control = desktop_ui.command(Path(temporary), process.pid)
            subprocess.run(["open", "-a", bundle, extension], check=True)
            deadline = time.monotonic() + 70
            while time.monotonic() < deadline:
                if process.poll() is not None:
                    raise RuntimeError(
                        f"Claude Desktop exited with {process.returncode}"
                    )
                labels = desktop_ui.labels(control)
                if "openJiuwen Computer Use" in labels:
                    print(
                        "The native extension dialog identified openJiuwen Computer Use."
                    )
                    return
                login = sorted(
                    s
                    for s in labels
                    if any(
                        token in s.casefold()
                        for token in (
                            "sign in",
                            "log in",
                            "continue with",
                            "email address",
                        )
                    )
                )
                if login:
                    print("Personal desktop login screen:", login[:4])
                    return
                time.sleep(0.6)
            for logs in (
                Path.home() / "Library/Logs/Claude",
                Path.home() / "Library/Application Support/Claude/logs",
            ):
                for name in ("main.log", "claude.ai-web.log"):
                    path = logs / name
                    if path.is_file():
                        facts = [
                            s[:300]
                            for s in path.read_text(errors="replace").splitlines()
                            if any(
                                t in s.lower()
                                for t in (
                                    "navigation",
                                    "did-navigate",
                                    "net::err",
                                    "loadurl",
                                )
                            )
                            and not any(
                                t in s.lower() for t in ("token", "cookie", "auth=")
                            )
                        ]
                        print(name, facts[-5:], flush=True)
            raise RuntimeError(
                f"Unrecognized Claude Desktop state: {sorted(labels)[:30]}"
            )
    finally:
        stop_editor(process)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("app", type=Path)
    parser.add_argument("extension", type=Path)
    args = parser.parse_args()
    inspect(args.app, args.extension)
