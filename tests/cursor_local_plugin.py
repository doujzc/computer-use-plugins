"""Verify the signed Cursor editor discovers tools directly from the released local plugin."""

import os
import plistlib
import shutil
import subprocess
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory

from editor_install_link import NAME, stop_editor

SERVER = f"plugin-{NAME}-{NAME}"
TOOLS = {"computer_use", "computer_use_reset"}


def check_tools(process, profile, settings, startup):
    deadline = time.monotonic() + 95
    while time.monotonic() < deadline and process.poll() is None:
        for directory in (settings / "projects").glob(f"*/mcps/{SERVER}/tools"):
            if {path.stem for path in directory.glob("*.json")} >= TOOLS:
                print(
                    f"PASS Cursor cached both tool definitions under {SERVER}: {sorted(TOOLS)}",
                    flush=True,
                )
                return
        for log in (profile / "logs").rglob("Mcp FileSystem Writer.log"):
            marker = f'Server "{SERVER}" fingerprint changed: tools=2, status=connected'
            if marker in log.read_text(errors="replace"):
                print(
                    f"PASS Cursor's own tool catalog reported two tools for {SERVER}.",
                    flush=True,
                )
                return
        time.sleep(0.75)
    print(
        "Editor exit:",
        process.poll(),
        startup.read_text(errors="replace")[-600:],
        flush=True,
    )
    for path in (profile / "logs").rglob("*.log"):
        if path.name == f"mcp-server-{SERVER}.log":
            print(path.name, path.read_text(errors="replace")[-4200:], flush=True)
        elif path.name == "Mcp FileSystem Writer.log":
            rows = [
                line
                for line in path.read_text(errors="replace").splitlines()
                if SERVER in line
            ]
            for row in rows[-5:]:
                print(row[:700], flush=True)
    raise RuntimeError(f"The editor did not publish two tools for {SERVER}")


def verify(binary, kit):
    if os.environ.get("RUNNER_ENVIRONMENT") != "github-hosted":
        raise RuntimeError(
            "This test uses a fresh hosted user's local plugin directory."
        )
    settings = Path.home() / ".cursor"
    destination = settings / "plugins/local" / NAME
    if destination.exists() or (settings / "mcp.json").exists():
        raise RuntimeError("The test requires a clean Cursor installation.")
    mac = sys.platform == "darwin"
    if mac:
        info = plistlib.loads((binary / "Contents/Info.plist").read_bytes())
        binary = binary / "Contents/MacOS" / info["CFBundleExecutable"]
    with TemporaryDirectory(
        prefix="cursor-local-", ignore_cleanup_errors=True
    ) as temporary:
        root = Path(temporary)
        workspace = root / "workspace"
        workspace.mkdir()
        profile = root / "profile"
        startup = root / "startup.log"
        shutil.copytree(kit / "marketplace/plugins" / NAME, destination)
        try:
            args = [
                str(binary),
                f"--user-data-dir={profile}",
                f"--extensions-dir={root / 'extensions'}",
                "--force-renderer-accessibility",
                "--new-window",
                str(workspace),
            ]
            with startup.open("wb") as output:
                process = subprocess.Popen(
                    args,
                    cwd=workspace,
                    stdout=output,
                    stderr=output,
                    start_new_session=mac,
                )
            try:
                check_tools(process, profile, settings, startup)
                assert (
                    not (settings / "mcp.json").exists()
                    and not (workspace / ".cursor/mcp.json").exists()
                )
            finally:
                stop_editor(process)
        finally:
            shutil.rmtree(destination)


if __name__ == "__main__":
    verify(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve())
