"""Run the portable MCP configuration in a Kimi Code Desktop graphical conversation."""

import argparse
import asyncio
import os
import subprocess
import time
from contextlib import nullcontext
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlencode

import desktop_ui
from macos_window import check as macos_window
from model_endpoint import Model
from windows_window import check as windows_window

PROMPT = "Use the installed openJiuwen desktop tool for the local verification."


def send(binary, process, root, workspace, user_dir, env):
    control = desktop_ui.command(root, process.pid)
    link = "kimi-code://open?" + urlencode({"root": str(workspace), "new": "1"})
    deadline = time.monotonic() + 85
    opened = entered = False
    labels = set()
    while time.monotonic() < deadline:
        if process.returncode is not None:
            raise RuntimeError(f"Kimi Code Desktop exited {process.returncode}")
        labels = desktop_ui.labels(control)
        if not opened and len(labels) > 3:
            command = (
                [str(binary), f"--user-data-dir={user_dir}", link]
                if os.name == "nt"
                else ["open", "-g", "-a", str(binary.parents[2]), link]
            )
            subprocess.run(command, check=True, cwd=workspace, env=env, timeout=15)
            opened = True
        elif "Skip" in labels:
            desktop_ui.action(control, "Skip")
        elif workspace.name in labels:
            trust = next((s for s in labels if s.startswith("A. Trust project")), None)
            if trust:
                desktop_ui.action(control, trust)
            elif not entered and "Message input" in labels:
                desktop_ui.action(control, "input", "Message input", PROMPT)
                entered = True
            elif entered and PROMPT in labels:
                submit = next(
                    (s for s in labels if s == "Send" or s.startswith("Send ↵")), None
                )
                if submit:
                    desktop_ui.action(control, submit)
                    return
        time.sleep(0.5)
    raise RuntimeError(
        f"Kimi Code Desktop did not send from the test workspace: {sorted(labels)[:55]}"
    )


async def verify(binary, config, fixture):
    with TemporaryDirectory(prefix="kimi-desktop-") as tmp:
        root = Path(tmp)
        profile, ui, workspace = (
            root / "kimi-home",
            root / "ui",
            root / "Kimi acceptance",
        )
        for folder in (profile, ui, workspace):
            folder.mkdir()
        model = Model()
        (profile / "mcp.json").write_bytes(config.read_bytes())
        (profile / "config.toml").write_text(
            f'''default_model = "acceptance"
telemetry = false
default_permission_mode = "auto"
[providers.fixture]
type = "anthropic"
base_url = "{model.url}"
api_key = "local-fixture"
[models.acceptance]
provider = "fixture"
model = "claude-sonnet-4-6"
max_context_size = 200000
capabilities = ["image_in", "tool_use"]
[mcp]
startup_wait_ms = 60000
''',
            encoding="utf-8",
        )
        env = dict(
            os.environ,
            KIMI_CODE_HOME=str(profile),
            KIMI_CODE_NO_TELEMETRY="1",
            KIMI_DESKTOP_NO_SHELL_ENV="1",
        )
        process = await asyncio.create_subprocess_exec(
            str(binary),
            "--force-renderer-accessibility",
            f"--user-data-dir={ui}",
            "--lang=en-US",
            cwd=workspace,
            env=env,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
        )
        try:
            await asyncio.to_thread(send, binary, process, root, workspace, ui, env)
            first, _ = await model.execute(
                "retained=42\nprint('directory',isinstance(computer.list_apps(),list))"
            )
            assert "directory True" in first, first
            second, _ = await model.execute("print('retained',retained)")
            assert "retained 42" in second, second
            if os.name == "nt":
                await windows_window(lambda: nullcontext(model))
            elif fixture:
                await macos_window(fixture, lambda: nullcontext(model))
            model.finish(verified=True)
            print(
                f"PASS Kimi Code Desktop: {model.count} actual tools in the graphical session"
            )
        finally:
            model.finish()
            if process.returncode is None:
                if os.name == "nt":
                    killer = await asyncio.create_subprocess_exec(
                        "taskkill",
                        "/PID",
                        str(process.pid),
                        "/T",
                        "/F",
                        stdout=asyncio.subprocess.DEVNULL,
                    )
                    await killer.wait()
                else:
                    process.terminate()
                await asyncio.wait_for(process.wait(), 15)
            model.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("config", type=Path)
    parser.add_argument("--macos-fixture", type=Path)
    parser.add_argument("--windows-fixture", action="store_true")
    args = parser.parse_args()
    asyncio.run(
        verify(args.binary.resolve(), args.config.resolve(), args.macos_fixture)
    )
