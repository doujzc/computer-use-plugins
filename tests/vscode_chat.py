"""Verify the installed MCP through the genuine VS Code Agent chat using its offline BYOK provider."""

import argparse
import asyncio
import json
import os
import re
from contextlib import nullcontext
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from macos_window import check as macos_window
from model_endpoint import Model
from playwright.async_api import async_playwright
from vscode_window import cli_script, stop_editor
from windows_window import check as windows_window

PROMPT = "Use the installed openJiuwen tool to observe and operate the local verification window."


async def verify(binary, config, mac_fixture):
    with TemporaryDirectory(prefix="vscode-byok-", ignore_cleanup_errors=True) as tmp:
        root = Path(tmp)
        user = root / "profile/User"
        project = root / "workspace"
        user.mkdir(parents=True)
        project.mkdir()
        model = Model(single_desktop_mcp=True)
        (user / "settings.json").write_text(
            json.dumps(
                {
                    "workbench.startupEditor": "none",
                    "telemetry.telemetryLevel": "off",
                    "chat.mcp.autostart": "always",
                    "chat.editor.localAgent.enabled": True,
                    "chat.agentHost.byokModels.enabled": True,
                    "chat.defaultToCopilotHarness": False,
                    "chat.editor.preferCopilotHarness": False,
                    "extensions.autoUpdate": False,
                    "update.mode": "none",
                }
            )
        )
        (user / "chatLanguageModels.json").write_text(
            json.dumps(
                [
                    {
                        "vendor": "customendpoint",
                        "name": "Local desktop verification",
                        "apiKey": "local-fixture",
                        "apiType": "messages",
                        "models": [
                            {
                                "id": "claude-sonnet-4-6",
                                "name": "Local desktop verification",
                                "url": model.url + "/v1/messages",
                                "toolCalling": True,
                                "vision": True,
                                "maxInputTokens": 200000,
                                "maxOutputTokens": 8192,
                            }
                        ],
                    }
                ]
            )
        )
        installed = json.loads(config.read_bytes())
        marker = uuid4().hex
        installed["servers"]["openjiuwen-computer-use"].setdefault("env", {})[
            "OPENJIUWEN_ACCEPTANCE_ID"
        ] = marker
        (user / "mcp.json").write_text(json.dumps(installed), encoding="utf-8")
        extension = Path(__file__).with_name("vscode").resolve()
        env = dict(
            os.environ,
            OPENJIUWEN_ACCEPTANCE_DIRECTORY=tmp,
            OPENJIUWEN_ACCEPTANCE_PROMPT=PROMPT,
            OPENJIUWEN_CHAT_ACCEPTANCE="1",
        )
        # The official portable editor can ship Copilot as a lazily installed extension.
        cli = cli_script(binary)
        installer = await asyncio.create_subprocess_exec(
            str(binary),
            str(cli),
            f"--user-data-dir={user.parent}",
            f"--extensions-dir={root / 'extensions'}",
            "--install-extension",
            "GitHub.copilot-chat",
            env=dict(env, ELECTRON_RUN_AS_NODE="1"),
        )
        if await asyncio.wait_for(installer.wait(), 100):
            raise RuntimeError(
                "VS Code could not install GitHub Copilot Chat from its marketplace"
            )
        for base in (cli.parents[1] / "extensions", root / "extensions"):
            providers = []
            for manifest in base.glob("*/package.json"):
                entry = json.loads(manifest.read_bytes())
                identifier = entry.get("publisher", "") + "." + entry.get("name", "")
                if "copilot" in identifier.lower():
                    providers.append(identifier + "@" + entry.get("version", ""))
            print(f"Installed providers in {base.name}: {providers}", flush=True)
        child = await asyncio.create_subprocess_exec(
            str(binary),
            f"--user-data-dir={user.parent}",
            f"--extensions-dir={root / 'extensions'}",
            f"--extensionDevelopmentPath={extension}",
            "--remote-debugging-address=127.0.0.1",
            "--remote-debugging-port=0",
            "--disable-workspace-trust",
            "--use-inmemory-secretstorage",
            "--skip-welcome",
            "--skip-release-notes",
            "--new-window",
            "--locale=en",
            str(project),
            cwd=project,
            env=env,
            start_new_session=os.name != "nt",
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
        )

        def check():
            if (root / "error.txt").exists():
                raise RuntimeError((root / "error.txt").read_text())
            if child.returncode is not None:
                raise RuntimeError(
                    f"Editor exited {child.returncode} before chat confirmation"
                )

        try:
            async with asyncio.timeout(90):
                port = user.parent / "DevToolsActivePort"
                while not port.exists():
                    check()
                    await asyncio.sleep(0.3)
            async with async_playwright() as p:
                browser = await p.chromium.connect_over_cdp(
                    "http://127.0.0.1:" + port.read_text().splitlines()[0]
                )
                context = browser.contexts[0]
                async with asyncio.timeout(45):
                    while not context.pages:
                        check()
                        await asyncio.sleep(0.2)
                page = context.pages[0]
                try:
                    async with asyncio.timeout(90):
                        while not (root / "provider.json").exists():
                            check()
                            await asyncio.sleep(0.35)
                    print(
                        "Actual VS Code chat provider:",
                        (root / "provider.json").read_text(),
                        flush=True,
                    )
                    await page.get_by_text(PROMPT, exact=False).first.wait_for(
                        state="visible", timeout=35000
                    )

                    async def approve():
                        while True:
                            button = (
                                page.get_by_role("button")
                                .filter(
                                    has_text=re.compile(
                                        r"^\s*(Allow|Allow once|Allow (?:Without Review )?in this Session|Continue)\s*$",
                                        re.IGNORECASE,
                                    )
                                )
                                .first
                            )
                            if await button.is_visible():
                                await button.click(timeout=2500)
                            await asyncio.sleep(0.3)

                    approval = asyncio.create_task(approve())
                    try:
                        first, _ = await model.execute(
                            "import os\nv=42\nprint('directory',isinstance(computer.list_apps(),list),os.environ.get('OPENJIUWEN_ACCEPTANCE_ID'))"
                        )
                        assert f"directory True {marker}" in first, first
                        second, _ = await model.execute("print('retained',v)")
                        assert "retained 42" in second, second
                        if mac_fixture:
                            await macos_window(mac_fixture, lambda: nullcontext(model))
                        else:
                            await windows_window(lambda: nullcontext(model))
                        model.finish(verified=True)
                        print(
                            f"PASS VS Code Agent chat: {model.count} installed tool calls, prompt visible in the native Chat view.",
                            flush=True,
                        )
                    finally:
                        approval.cancel()
                        await asyncio.gather(approval, return_exceptions=True)
                except Exception:
                    print(
                        "Disposable VS Code window:",
                        (await page.locator("body").inner_text())[-1500:],
                        flush=True,
                    )
                    raise
        finally:
            model.finish()
            (root / "finished").touch()
            await stop_editor(child)
            model.close()


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("binary", type=Path)
    p.add_argument("config", type=Path)
    p.add_argument("--macos-fixture", type=Path)
    a = p.parse_args()
    if os.name != "nt" and not a.macos_fixture:
        p.error("--macos-fixture must identify the disposable test window on macOS")
    asyncio.run(verify(a.binary.resolve(), a.config.resolve(), a.macos_fixture))
