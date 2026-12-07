"""Exercise the published connector in a fresh signed Mac Claude Desktop gateway session."""

import argparse
import asyncio
import base64
import json
import os
import platform
import plistlib
import subprocess
import time
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

import desktop_ui
from claude_managed_desktop import (
    PROMPT,
    connector_discovered,
    connector_policy,
    local_gateway,
)
from editor_install_link import stop_editor
from field_write import check as check_field_write


@contextmanager
def managed_preferences(root, domain, values):
    location = Path("/Library/Managed Preferences")
    path = location / (domain + ".plist")
    if path.exists() or (location / Path.home().name / path.name).exists():
        raise RuntimeError("An existing Claude policy was found on the runner")
    source = root / "policy.plist"
    source.write_bytes(plistlib.dumps(values))
    subprocess.run(["sudo", "-n", "mkdir", "-p", location], check=True)
    subprocess.run(["sudo", "-n", "install", "-m", "644", source, path], check=True)
    try:
        yield
    finally:
        subprocess.run(["sudo", "-n", "rm", "-f", path], check=True)


def submit(control, process, gateway, logs):
    deadline = time.monotonic() + 100
    submitted = False
    shown = False
    labels = set()
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(f"Claude Desktop exited with {process.returncode}")
        if not shown and any(connector_discovered(log) for log in logs):
            print(
                "PASS: native Mac desktop discovered both released stdio tools.",
                flush=True,
            )
            shown = True
        labels = desktop_ui.labels(control)
        if "Continue" in labels and any(
            "custom inference gateway" in v.lower() for v in labels
        ):
            desktop_ui.action(control, "Continue")
        elif not submitted and "Start task" in labels:
            try:
                desktop_ui.action(control, "input-empty", PROMPT)
            except subprocess.CalledProcessError:
                print("Native composer labels:", sorted(labels)[:80], flush=True)
                raise
            for _ in range(15):
                labels = desktop_ui.labels(control)
                if any(PROMPT in value for value in labels):
                    break
                time.sleep(0.2)
            else:
                raise RuntimeError(
                    f"Native composer after input: {sorted(labels)[:80]}"
                )
            desktop_ui.action(control, "Start task")
            submitted = True
            print("Submitted one task from the native Mac composer.", flush=True)
        if submitted and shown:
            if gateway.last_tools:
                return True
            if any(
                "organization hasn't configured any models"
                in v.casefold().replace("’", "'")
                for v in labels
            ):
                print(
                    "CHAT NOT RUN: native Mac composer reports no available model.",
                    flush=True,
                )
                return False
        time.sleep(0.5)
    print("Fresh Mac desktop labels:", sorted(labels)[:65], flush=True)
    print("Native log files:", [str(log) for log in logs if log.exists()], flush=True)
    raise RuntimeError(
        f"Native Mac session incomplete: discovery={shown}, submitted={submitted}"
    )


async def verify(bundle, config, require_chat):
    if (
        os.environ.get("RUNNER_ENVIRONMENT") != "github-hosted"
        or platform.machine() != "arm64"
    ):
        raise RuntimeError(
            "Use a fresh GitHub-hosted Apple Silicon Mac with the arm64 release"
        )
    library = Path.home() / "Library"
    logs = [
        library / folder / "Claude-3p" / name
        for folder, name in (
            ("Logs", "main.log"),
            ("Application Support", "logs/main.log"),
        )
    ]
    if any(log.exists() for log in logs):
        raise RuntimeError(
            "A previous managed Claude Desktop session exists on the runner"
        )
    info = plistlib.loads((bundle / "Contents/Info.plist").read_bytes())
    gateway = local_gateway()
    try:
        with TemporaryDirectory(prefix="claude-managed-") as directory:
            root = Path(directory)
            policy = connector_policy(json.loads(config.read_bytes()), gateway)
            with managed_preferences(root, info["CFBundleIdentifier"], policy):
                app = await asyncio.to_thread(
                    subprocess.Popen,
                    [
                        bundle / "Contents/MacOS" / info["CFBundleExecutable"],
                        "--force-renderer-accessibility",
                    ],
                    start_new_session=True,
                )
                try:
                    print(
                        "Claude Desktop",
                        info["CFBundleShortVersionString"],
                        platform.machine(),
                        flush=True,
                    )
                    control = desktop_ui.command(root, app.pid)
                    if not await asyncio.to_thread(submit, control, app, gateway, logs):
                        if require_chat:
                            raise RuntimeError(
                                "The native client has no selectable model for the test task"
                            )
                        return
                    assigned, _ = await gateway.execute(
                        "marker=42\nprint('assigned',marker)"
                    )
                    retained, _ = await gateway.execute("print('retained',marker)")
                    assert "assigned 42" in assigned and "retained 42" in retained, (
                        assigned,
                        retained,
                    )
                    _, parts = await gateway.execute(
                        "window = next(w for w in computer.list_windows(app_name='Claude').windows if w.title)\n"
                        "computer.app(window.app_id).read(view='both', window=window.window_ref)"
                    )
                    images = [part for part in parts if part["type"] == "image"]
                    assert len(images) == 1, len(images)
                    pixels = base64.b64decode(images[0]["data"], validate=True)
                    assert pixels.startswith((b"\x89PNG", b"\xff\xd8\xff", b"RIFF"))
                    await check_field_write(gateway)
                    gateway.finish(verified=True)
                    print(
                        f"PASS: native Mac conversation, screenshot and field write, {gateway.count} tool calls."
                    )
                finally:
                    await asyncio.to_thread(stop_editor, app)
    finally:
        gateway.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path)
    parser.add_argument("config", type=Path)
    parser.add_argument("--require-chat", action="store_true")
    args = parser.parse_args()
    asyncio.run(
        asyncio.wait_for(
            verify(args.bundle.resolve(), args.config.resolve(), args.require_chat), 210
        )
    )
