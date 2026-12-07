"""Check the released plugin in the WorkBuddy desktop UI of an empty hosted Windows account."""

import argparse
import asyncio
import json
import os
import re
import socket
import subprocess
from contextlib import ExitStack, nullcontext
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic

import desktop_ui
from model_endpoint import Model
from playwright.async_api import Error, async_playwright
from windows_window import check as windows_window

MODEL = "Desktop acceptance vision"
PROMPT = "Use the installed openJiuwen desktop tool to inspect the local verification window."
LOGIN = re.compile(
    r"^(登录后.{1,24}|登录 WorkBuddy|登录以继续|Sign in to (?:continue|WorkBuddy)|Continue with (?:Google|WeChat)|微信扫码登录|请先登录)$",
    re.IGNORECASE,
)


def native_labels(binary, directory):
    command = "Get-Process -Name WorkBuddy -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowHandle -ne 0 -and $_.Path -and $_.Path.StartsWith($env:WORKBUDDY_TEST_ROOT + '\\',[StringComparison]::OrdinalIgnoreCase) } | Select-Object -ExpandProperty Id"
    found = subprocess.run(
        ["powershell.exe", "-NoProfile", "-Command", command],
        check=True,
        capture_output=True,
        text=True,
        timeout=12,
        env=dict(os.environ, WORKBUDDY_TEST_ROOT=str(directory)),
    )
    return {
        label
        for n in found.stdout.split()
        if n.isdigit()
        for label in desktop_ui.labels(desktop_ui.command(binary.parent, int(n)))
    }


async def send_or_identify_login(browser):
    deadline = monotonic() + 65
    opened = chosen = False
    visible = []
    while monotonic() < deadline:
        for context in browser.contexts:
            for page in context.pages:
                for frame in page.frames:
                    if frame.is_detached():
                        continue
                    try:
                        body = frame.locator("body")
                        text = await body.inner_text(timeout=1500)
                        if text.strip():
                            visible = text.splitlines()[-45:]
                        composer = frame.locator(
                            'textarea:visible, [contenteditable="true"]:visible'
                        ).last
                        picker = frame.get_by_role(
                            "combobox",
                            name=re.compile("select model|模型", re.IGNORECASE),
                        ).first
                        if not await picker.is_visible():
                            picker = frame.get_by_label(
                                re.compile("select model", re.IGNORECASE)
                            ).first
                        if not opened and await picker.is_visible():
                            await picker.click()
                            opened = True
                        if opened and not chosen:
                            item = frame.get_by_text(MODEL, exact=True).first
                            if await item.is_visible():
                                await item.click()
                                chosen = True
                        if chosen and await composer.is_visible():
                            await composer.fill(PROMPT)
                            submit = frame.get_by_role(
                                "button",
                                name=re.compile(
                                    r"^(发送|Send)(?:消息| message)?$", re.IGNORECASE
                                ),
                            ).first
                            if await submit.is_enabled(timeout=1500):
                                await submit.click()
                                return True
                        if not await composer.is_visible() and (
                            gate := next(
                                (
                                    l.strip()
                                    for l in visible
                                    if LOGIN.fullmatch(l.strip())
                                ),
                                None,
                            )
                        ):
                            print(f"LOGIN_REQUIRED: {gate}", flush=True)
                            return False
                    except Error:
                        continue
        await asyncio.sleep(0.45)
    raise RuntimeError(
        f"WorkBuddy interface did not select the loopback model and send. Visible controls: {visible}"
    )


async def verify(binary, config):
    if os.name != "nt" or os.environ.get("RUNNER_ENVIRONMENT") != "github-hosted":
        raise RuntimeError(
            "This cold-profile test uses a disposable hosted Windows user"
        )
    with TemporaryDirectory(prefix="workbuddy-ui-") as tmp, ExitStack() as cleanup:
        work = Path(tmp)
        profile = Path.home() / ".codebuddy"
        profile.mkdir(exist_ok=True)
        model = Model()
        cleanup.callback(model.close)
        data = {
            "models": [
                {
                    "id": "desktop-test",
                    "name": MODEL,
                    "vendor": "OpenAI",
                    "url": model.url + "/v1/chat/completions",
                    "apiKey": "local-fixture",
                    "maxInputTokens": 128000,
                    "maxOutputTokens": 4096,
                    "supportsImages": True,
                    "supportsToolCall": True,
                }
            ],
            "availableModels": ["desktop-test"],
        }
        for name, value in [
            ("models.json", json.dumps(data).encode()),
            ("mcp.json", config.read_bytes()),
        ]:
            path = profile / name
            with path.open("xb") as f:
                f.write(value)
            cleanup.callback(path.unlink, missing_ok=True)
        with socket.socket() as reserved:
            reserved.bind(("127.0.0.1", 0))
            port = reserved.getsockname()[1]
        env = dict(
            os.environ,
            CODEBUDDY_DEFER_TOOL_LOADING="false",
            CODEBUDDY_FIRST_RUN_MCP_PREWAIT_TIMEOUT_MS="25000",
        )
        process = await asyncio.create_subprocess_exec(
            str(binary),
            "--force-renderer-accessibility",
            "--remote-debugging-address=127.0.0.1",
            f"--remote-debugging-port={port}",
            str(work),
            cwd=work,
            env=env,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
        )
        try:
            async with async_playwright() as automation:
                deadline = monotonic() + 60
                while True:
                    try:
                        browser = await automation.chromium.connect_over_cdp(
                            f"http://127.0.0.1:{port}", timeout=2000
                        )
                        break
                    except Error:
                        if monotonic() >= deadline:
                            labels = await asyncio.to_thread(
                                native_labels,
                                binary,
                                Path(os.environ["RUNNER_TEMP"]) / "workbuddy",
                            )
                            if gate := next(
                                (s for s in labels if LOGIN.fullmatch(s)), None
                            ):
                                print(f"LOGIN_REQUIRED: {gate}", flush=True)
                                return
                            raise RuntimeError(
                                f"The desktop did not open its test renderer. Native controls: {sorted(labels)[:55]}"
                            ) from None
                        await asyncio.sleep(0.6)
                if not await send_or_identify_login(browser):
                    return
                first, _ = await model.execute(
                    "v=42\nprint('directory',isinstance(computer.list_apps(),list))"
                )
                assert "directory True" in first, first
                second, _ = await model.execute("print('retained',v)")
                assert "retained 42" in second, second
                await windows_window(lambda: nullcontext(model))
                model.finish(verified=True)
                print(
                    f"PASS real WorkBuddy graphical conversation and {model.count} tool calls"
                )
        finally:
            model.finish()
            if process.returncode is None:
                kill = await asyncio.create_subprocess_exec(
                    "taskkill",
                    "/PID",
                    str(process.pid),
                    "/T",
                    "/F",
                    stdout=asyncio.subprocess.DEVNULL,
                )
                await kill.wait()
                await process.wait()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("config", type=Path)
    args = parser.parse_args()
    asyncio.run(verify(args.binary.resolve(), args.config.resolve()))
