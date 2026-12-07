"""Send a real chat through OpenCode Desktop's installed composer and MCP Code Mode."""

import argparse
import asyncio
import json
import os
import signal
import socket
import subprocess
import time
from contextlib import nullcontext
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlencode

from macos_window import check as macos_window
from model_endpoint import Model
from windows_window import check as windows_window

PROMPT = "Use the installed openJiuwen desktop tool for the local acceptance task."


def send(binary, process, root, workspace, env):
    windows = os.name == "nt"
    if windows:
        control = [
            "powershell.exe",
            "-NoProfile",
            "-ExecutionPolicy",
            "RemoteSigned",
            "-File",
            str(Path(__file__).with_name("opencode_ui.ps1")),
            str(process.pid),
        ]
    else:
        helper = root / "opencode-ui"
        subprocess.run(
            [
                "swiftc",
                str(Path(__file__).with_name("opencode_ui.swift")),
                "-o",
                helper,
            ],
            check=True,
        )
        control = [str(helper), str(process.pid)]
    link = "opencode://new-session?" + urlencode(
        {"directory": str(workspace), "prompt": PROMPT}
    )
    deadline = time.monotonic() + 90
    opened = False
    visible = set()
    while time.monotonic() < deadline:
        if process.returncode is not None:
            raise RuntimeError(
                f"OpenCode exited before the conversation: {process.returncode}"
            )
        view = subprocess.run(
            control,
            check=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=20,
        )
        visible = {line.strip() for line in view.stdout.splitlines()}
        if not opened and len(visible) > 2:
            command = (
                [str(binary), link]
                if windows
                else ["open", "-g", "-a", str(binary.parents[2]), link]
            )
            subprocess.Popen(command, cwd=workspace, env=env).wait(timeout=15)
            opened = True
        elif opened:
            confirm = next(
                (
                    s
                    for s in ("Open project", "Open", "打开项目", "打开")
                    if s in visible
                ),
                None,
            )
            if str(workspace) in visible and confirm:
                subprocess.run([*control, confirm], check=True, timeout=12)
            elif PROMPT in visible and any(
                "Local acceptance" in value for value in visible
            ):
                button = next(
                    (s for s in ("Send", "Send message", "发送") if s in visible), None
                )
                if button:
                    subprocess.run([*control, button], check=True, timeout=12)
                    return
        time.sleep(0.6)
    raise RuntimeError(
        f"OpenCode did not show the isolated composer; last controls {sorted(visible)[:50]}"
    )


def stop_service(root, binary):
    # Each desktop creates its own service registration. Check the executable before using its PID.
    windows = os.name == "nt"
    for path in (root / "state").rglob("service.json"):
        record = json.loads(path.read_bytes())
        pid = record.get("pid")
        if not isinstance(pid, int) or pid <= 0:
            continue
        if windows:
            query = f"(Get-CimInstance Win32_Process -Filter 'ProcessId={pid}').ExecutablePath"
            result = subprocess.run(
                ["powershell.exe", "-NoProfile", "-Command", query],
                check=False,
                capture_output=True,
                text=True,
            )
            candidate = Path(result.stdout.strip())
            owned = (
                candidate.is_relative_to(root)
                or candidate == binary.parent / "resources/opencode-cli.exe"
            )
            if owned and candidate.stem.lower() in ("opencode", "opencode-cli"):
                subprocess.run(
                    ["taskkill", "/PID", str(pid), "/T", "/F"],
                    check=False,
                    capture_output=True,
                )
        else:
            result = subprocess.run(
                ["ps", "-p", str(pid), "-o", "command="],
                check=False,
                capture_output=True,
                text=True,
            )
            if (
                str(root) in result.stdout
                or str(binary.parents[1] / "Resources/opencode-cli") in result.stdout
            ):
                try:
                    os.kill(pid, signal.SIGTERM)
                except ProcessLookupError:
                    pass


async def verify(binary, config, fixture):
    with TemporaryDirectory(
        prefix="opencode-desktop-", ignore_cleanup_errors=True
    ) as tmp:
        root = Path(tmp)
        workspace, directory = root / "workspace", root / "config/opencode"
        workspace.mkdir()
        directory.mkdir(parents=True)
        model = Model()
        settings = json.loads(config.read_bytes())
        settings.update(
            model="fixture/desktop-test",
            small_model="fixture/desktop-test",
            provider={
                "fixture": {
                    "npm": "@ai-sdk/openai-compatible",
                    "name": "Local acceptance",
                    "options": {
                        "baseURL": model.url + "/v1",
                        "apiKey": "local-fixture",
                    },
                    "models": {
                        "desktop-test": {
                            "name": "Desktop test",
                            "tool_call": True,
                            "attachment": True,
                            "modalities": {
                                "input": ["text", "image"],
                                "output": ["text"],
                            },
                        }
                    },
                }
            },
        )
        config_path = directory / "opencode.json"
        config_path.write_text(json.dumps(settings), encoding="utf-8")
        with socket.socket() as port:
            port.bind(("127.0.0.1", 0))
            (directory / "service.json").write_text(
                json.dumps({"port": port.getsockname()[1]})
            )
        env = dict(
            os.environ,
            OPENCODE_DESKTOP_TEST_ROOT=tmp,
            OPENCODE_TEST_HOME=str(root / "home"),
            OPENCODE_CONFIG_DIR=str(directory),
            OPENCODE_CONFIG=str(config_path),
            OPENCODE_DB=str(root / "data/opencode.db"),
            OPENCODE_DISABLE_AUTOUPDATE="true",
        )
        process = await asyncio.create_subprocess_exec(
            str(binary),
            "--force-renderer-accessibility",
            str(workspace),
            cwd=workspace,
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            await asyncio.to_thread(send, binary, process, root, workspace, env)
            directory_result, _ = await model.execute(
                "variable=42\nprint('directory',isinstance(computer.list_apps(),list))"
            )
            assert "directory True" in directory_result, directory_result
            retained, _ = await model.execute("print('retained',variable)")
            assert "retained 42" in retained, retained
            if os.name == "nt":
                await windows_window(lambda: nullcontext(model))
            elif fixture:
                await macos_window(fixture, lambda: nullcontext(model))
            assert model.opencode_tool_found, (
                "Installed tool was not discovered in the desktop catalog"
            )
            model.finish(verified=True)
            print(
                f"PASS OpenCode Desktop composer, Code Mode catalog and {model.count} real calls"
            )
        finally:
            model.finish()
            if process.returncode is None:
                process.terminate()
                try:
                    await asyncio.wait_for(process.wait(), 12)
                except TimeoutError:
                    process.kill()
                    await process.wait()
            await asyncio.to_thread(stop_service, root, binary)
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
