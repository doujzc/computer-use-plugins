"""Use a released Cline VSIX, its own provider settings, and its real chat sidebar."""

import argparse
import asyncio
import json
import os
import re
from contextlib import nullcontext
from pathlib import Path
from tempfile import TemporaryDirectory

from host_image_files import NativeReader
from macos_window import check as macos_window
from model_endpoint import Model
from playwright.async_api import async_playwright
from vscode_window import cli_script, stop_editor
from windows_window import check as windows_window


async def sidebar(page):
    tab = page.get_by_role("tab", name=re.compile("Cline")).first
    await tab.click(timeout=45000)
    async with asyncio.timeout(60):
        while True:
            for frame in page.frames:
                if not frame.is_detached() and (await frame.title()).startswith(
                    "Cline"
                ):
                    return frame
            await asyncio.sleep(0.3)


async def configure(frame, model):
    await frame.get_by_text("Bring my own API key", exact=True).click(timeout=35000)
    await frame.get_by_role("button", name="Continue", exact=True).click()
    await frame.get_by_test_id("provider-selector-input").click()
    await frame.get_by_test_id("provider-option-anthropic").click()
    key = frame.get_by_role("textbox", name="Anthropic API Key")
    if not await key.count():
        key = frame.locator('input[type="password"]')
    await key.fill("local-fixture")
    await key.press("Tab")
    await frame.get_by_text("Use custom base URL", exact=True).click()
    url_field = frame.locator('input[placeholder="Default: https://api.anthropic.com"]')
    await url_field.fill(model.url)
    await url_field.press("Tab")
    await frame.get_by_role("button", name="Continue", exact=True).click()
    prompt = frame.get_by_test_id("chat-input")
    await prompt.fill(
        "Use the installed openJiuwen desktop tool to inspect and operate the test window."
    )
    await prompt.press("Enter")


async def verify(binary, vsix, config, mac_fixture):
    with TemporaryDirectory(prefix="cline-vscode-", ignore_cleanup_errors=True) as tmp:
        root = Path(tmp)
        workspace = root / "workspace"
        workspace.mkdir()
        user = root / "profile/User"
        user.mkdir(parents=True)
        (user / "settings.json").write_text(
            json.dumps(
                {
                    "workbench.startupEditor": "none",
                    "window.restoreWindows": "none",
                    "telemetry.telemetryLevel": "off",
                    "extensions.autoUpdate": False,
                }
            )
        )
        config_dir = user / "globalStorage/saoudrizwan.claude-dev/settings"
        config_dir.mkdir(parents=True)
        server = json.loads(config.read_bytes())
        # This disposable fixture registers only the single SDK operation requested by its model.
        server["mcpServers"]["openjiuwen-computer-use"]["autoApprove"] = [
            "computer_use"
        ]
        (config_dir / "cline_mcp_settings.json").write_text(json.dumps(server))
        flags = [
            "--user-data-dir",
            str(user.parent),
            "--extensions-dir",
            str(root / "extensions"),
        ]
        env = dict(
            os.environ,
            CLINE_DATA_DIR=str(root / "cline"),
            VSCODE_DISABLE_CRASH_REPORTER="1",
        )
        cli = cli_script(binary)
        installer = await asyncio.create_subprocess_exec(
            str(binary),
            str(cli),
            *flags,
            "--install-extension",
            str(vsix),
            env=dict(env, ELECTRON_RUN_AS_NODE="1"),
            cwd=workspace,
        )
        if await asyncio.wait_for(installer.wait(), 75):
            raise RuntimeError("VS Code could not install the official Cline extension")
        model = Model()
        # The local Anthropic provider also reads these from the extension host.
        env.update(ANTHROPIC_API_KEY="local-fixture", ANTHROPIC_BASE_URL=model.url)
        process = await asyncio.create_subprocess_exec(
            str(binary),
            *flags,
            "--remote-debugging-address=127.0.0.1",
            "--remote-debugging-port=0",
            "--disable-workspace-trust",
            "--use-inmemory-secretstorage",
            "--disable-updates",
            "--skip-welcome",
            "--skip-release-notes",
            "--locale=en",
            "--new-window",
            str(workspace),
            env=env,
            cwd=workspace,
            start_new_session=os.name != "nt",
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
        )
        try:
            async with asyncio.timeout(60):
                port = user.parent / "DevToolsActivePort"
                while not port.exists():
                    if process.returncode is not None:
                        raise RuntimeError(
                            f"The isolated VS Code exited {process.returncode}"
                        )
                    await asyncio.sleep(0.3)
            async with async_playwright() as automation:
                local = "http://127.0.0.1:" + port.read_text().splitlines()[0]
                browser = await automation.chromium.connect_over_cdp(local)
                context = browser.contexts[0]
                async with asyncio.timeout(45):
                    while not context.pages:
                        await asyncio.sleep(0.2)
                page = context.pages[0]
                frame = await sidebar(page)
                try:
                    await configure(frame, model)

                    async def allow_requested_tools():
                        while True:
                            button = frame.get_by_role(
                                "button",
                                name=re.compile(
                                    r"^(Approve|Allow once|Approve once|Allow)$"
                                ),
                            ).first
                            if await button.is_visible():
                                await button.click(timeout=4000)
                            await asyncio.sleep(0.25)

                    approvals = asyncio.create_task(allow_requested_tools())
                    try:
                        first, _ = await model.execute(
                            "value=42\nprint('directory',isinstance(computer.list_apps(),list))"
                        )
                        assert "directory True" in first, first
                        second, _ = await model.execute("print('retained',value)")
                        assert "retained 42" in second, second
                        reader = NativeReader(model, "read_files")
                        if mac_fixture:
                            await macos_window(mac_fixture, lambda: nullcontext(reader))
                        else:
                            await windows_window(lambda: nullcontext(reader))
                        model.finish(verified=True)
                        print(
                            f"PASS real Cline VS Code conversation and {model.count} installed tool calls"
                        )
                    finally:
                        approvals.cancel()
                        await asyncio.gather(approvals, return_exceptions=True)
                except Exception:
                    print(
                        "Cline sidebar:",
                        (await frame.locator("body").inner_text())[-1800:],
                        flush=True,
                    )
                    raise
        finally:
            model.finish()
            await stop_editor(process)
            model.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("vsix", type=Path)
    parser.add_argument("config", type=Path)
    parser.add_argument("--macos-fixture", type=Path)
    args = parser.parse_args()
    if os.name != "nt" and not args.macos_fixture:
        parser.error(
            "--macos-fixture must identify the disposable test window on macOS"
        )
    asyncio.run(
        verify(
            args.binary.resolve(),
            args.vsix.resolve(),
            args.config.resolve(),
            args.macos_fixture,
        )
    )
