"""Open the signed WorkBuddy desktop app with the released MCP and a local model in a fresh user."""

import argparse
import asyncio
import json
import os
import socket
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory

from model_endpoint import Model
from playwright.async_api import Error, async_playwright


async def verify(binary, config):
    if os.name != "nt" or os.environ.get("RUNNER_ENVIRONMENT") != "github-hosted":
        raise RuntimeError("This test needs a disposable hosted Windows user")
    profile = Path.home() / ".codebuddy"
    profile.mkdir(exist_ok=True)
    with TemporaryDirectory(prefix="workbuddy-ui-") as work, ExitStack() as cleanup:
        model = Model()
        cleanup.callback(model.close)
        data = {
            "models": [
                {
                    "id": "desktop-test",
                    "name": "Desktop acceptance vision",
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
            with path.open("xb") as target:
                target.write(value)
            cleanup.callback(path.unlink, missing_ok=True)
        with socket.socket() as reserved:
            reserved.bind(("127.0.0.1", 0))
            port = reserved.getsockname()[1]
        process = await asyncio.create_subprocess_exec(
            str(binary),
            "--force-renderer-accessibility",
            "--remote-debugging-address=127.0.0.1",
            f"--remote-debugging-port={port}",
            work,
            cwd=work,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
        )
        try:
            async with async_playwright() as automation, asyncio.timeout(75):
                while True:
                    try:
                        browser = await automation.chromium.connect_over_cdp(
                            f"http://127.0.0.1:{port}", timeout=2000
                        )
                        break
                    except Error:
                        await asyncio.sleep(0.5)
                while True:
                    for page in browser.contexts[0].pages:
                        for frame in page.frames:
                            if frame.is_detached():
                                continue
                            text = await frame.locator("body").inner_text(timeout=3500)
                            lines = {line.strip() for line in text.splitlines()}
                            if {
                                "Sign In",
                                "Privacy Policy",
                                "Terms of Service",
                            } <= lines:
                                assert not await frame.locator(
                                    'textarea:visible, [contenteditable="true"]:visible'
                                ).count()
                                assert model.count == 0
                                print(
                                    "LOGIN_REQUIRED: WorkBuddy shows Sign In, Privacy Policy and Terms of Service; there is no composer. The configured local model received zero tool calls."
                                )
                                return
                    await asyncio.sleep(0.4)
        finally:
            if process.returncode is None:
                stop = await asyncio.create_subprocess_exec(
                    "taskkill",
                    "/PID",
                    str(process.pid),
                    "/T",
                    "/F",
                    stdout=asyncio.subprocess.DEVNULL,
                )
                await stop.wait()
                await process.wait()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("config", type=Path)
    args = parser.parse_args()
    asyncio.run(verify(args.binary.resolve(), args.config.resolve()))
