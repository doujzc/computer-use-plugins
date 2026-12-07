"""Install the public plugin and operate a real window from the native ChatGPT/Codex composer."""

import argparse
import asyncio
import os
import re
import socket
import sqlite3
import subprocess
from contextlib import nullcontext
from pathlib import Path
from tempfile import TemporaryDirectory

from codex_conversation import Responses
from field_write import check as check_field_write
from macos_window import check as macos_window
from playwright.async_api import TimeoutError as PlaywrightTimeout
from playwright.async_api import async_playwright
from vscode_window import stop_editor
from windows_window import check as windows_window


async def composer(page):
    editor = page.locator("textarea:visible,[contenteditable=true]:visible").last
    previous = None
    async with asyncio.timeout(85):
        while not await editor.is_visible():
            go = page.get_by_role(
                "button",
                name=re.compile(r"^(Go to ChatGPT|前往 ChatGPT)$", re.IGNORECASE),
            ).first
            if await go.is_visible():
                await go.click()
                continue
            body = (await page.locator("body").inner_text()).lower()
            if body != previous:
                print(
                    "Fresh desktop welcome:", " ".join(body.split())[:500], flush=True
                )
                previous = body
            if (
                "先从一个简单任务" in body
                or "start with a simple task" in body
                or "欢迎使用 chatgpt 桌面版" in body
                or "welcome to chatgpt desktop" in body
                or "welcome to the chatgpt" in body
                or "best describes your work" in body
                or "best describes your role" in body
                or "what type of work do you do" in body
                or "customize chatgpt to fit the way you work" in body
                or "let’s start with" in body
            ):
                skip = page.get_by_text(
                    re.compile("^(Skip|Skip for now|跳过)$", re.IGNORECASE)
                ).first
                if await skip.is_visible():
                    await skip.click()
                    continue
                role = (
                    page.locator("select")
                    .filter(
                        has=page.locator("option").filter(
                            has_text=re.compile("^工程$|^Engineering$", re.IGNORECASE)
                        )
                    )
                    .first
                )
                if await role.count():
                    options = await role.locator("option").all_text_contents()
                    await role.select_option(
                        label=next(
                            item for item in options if item in ("工程", "Engineering")
                        )
                    )
                advance = page.get_by_role(
                    "button", name=re.compile("^(Continue|继续)$", re.IGNORECASE)
                ).first
                if await advance.is_visible() and await advance.is_enabled():
                    await advance.click()
                    continue
            await asyncio.sleep(0.3)
    return editor


async def select_installed_plugin(page, editor):
    option = page.get_by_text("openJiuwen Computer Use", exact=True).first
    setup = page.get_by_text(
        re.compile(r"^(Finishing Windows setup|正在完成 Windows 设置)$", re.IGNORECASE)
    ).first
    for attempt in range(3):
        if await setup.is_visible():
            await setup.wait_for(state="hidden", timeout=75_000)
        await editor.click()
        if attempt:
            await editor.fill("")
        await editor.press_sequentially("@openjiuwen", delay=40)
        try:
            await option.wait_for(state="visible", timeout=12_000)
            break
        except PlaywrightTimeout:
            body = " ".join((await page.locator("body").inner_text()).split())
            print("Plugin picker before submission:", body[-650:], flush=True)
            if attempt == 2:
                raise
    await option.click()


def print_startup_status(profile):
    # Only read the disposable application's own startup diagnostics.
    for database in profile.glob("logs_*.sqlite"):
        with sqlite3.connect(database.as_uri() + "?mode=ro", uri=True) as connection:
            rows = connection.execute(
                """SELECT level, target, substr(feedback_log_body, -520) FROM logs
                   WHERE (target LIKE '%mcp%' OR target LIKE '%plugin%'
                       OR target LIKE '%sandbox%' OR target LIKE '%trust%')
                     AND target NOT LIKE '%stdio_server_launcher%'
                     AND (level IN ('WARN','ERROR') OR target LIKE '%catalog%'
                       OR feedback_log_body LIKE '%startup%')
                   ORDER BY id DESC LIMIT 40"""
            )
            for level, target, message in reversed(list(rows)):
                print(f"Native startup {level} {target}: {message}", flush=True)


async def verify(binary, cli, market, fixture):
    if os.name == "nt" and os.environ.get("RUNNER_ENVIRONMENT") != "github-hosted":
        raise RuntimeError(
            "Use an empty Windows runner for the Store application test."
        )
    with TemporaryDirectory(
        prefix="codex-desktop-chat-", ignore_cleanup_errors=True
    ) as temporary:
        root = Path(temporary).resolve()
        profile, ui, workspace = (
            root / name for name in ("profile", "ui-state", "workspace")
        )
        for path in (profile, ui, workspace):
            path.mkdir()
        gateway = Responses()
        child = None
        try:
            (profile / "config.toml").write_text(
                f"""mcp_optional_startup_grace_ms = 0
model_provider = "desktop-fixture"
model = "gpt-5.2"
web_search = "disabled"
analytics.enabled = false
cli_auth_credentials_store = "file"
[model_providers.desktop-fixture]
name = "Local desktop acceptance"
wire_api = "responses"
base_url = "http://127.0.0.1:{gateway.server.server_port}/v1"
supports_websockets = false
requires_openai_auth = false
""",
                encoding="utf-8",
            )
            env = dict(os.environ, CODEX_HOME=str(profile))
            for key in ("OPENAI_API_KEY", "OPENAI_BASE_URL", "CHATGPT_API_KEY"):
                env.pop(key, None)
            for key in ("http_proxy", "https_proxy", "all_proxy"):
                env[key] = env[key.upper()] = "http://127.0.0.1:9"
            env["no_proxy"] = env["NO_PROXY"] = "127.0.0.1,localhost"
            for args in (
                ["plugin", "marketplace", "add", str(market)],
                ["plugin", "add", "openjiuwen-computer-use@desktop-plugins"],
            ):
                installer = await asyncio.create_subprocess_exec(
                    cli, *args, cwd=workspace, env=env
                )
                if await installer.wait():
                    raise RuntimeError("Codex marketplace installation failed")
            with socket.socket() as reservation:
                reservation.bind(("127.0.0.1", 0))
                port = reservation.getsockname()[1]
            child = await asyncio.create_subprocess_exec(
                binary,
                f"--user-data-dir={ui}",
                f"--remote-debugging-port={port}",
                "--remote-debugging-address=127.0.0.1",
                "--proxy-server=http://127.0.0.1:9",
                "--proxy-bypass-list=127.0.0.1;localhost",
                workspace,
                env=env,
                cwd=workspace,
                start_new_session=os.name != "nt",
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.DEVNULL,
            )
            async with async_playwright() as pw:
                async with asyncio.timeout(35):
                    while True:
                        if child.returncode is not None:
                            raise RuntimeError(
                                f"Isolated desktop exited with {child.returncode}"
                            )
                        try:
                            browser = await pw.chromium.connect_over_cdp(
                                f"http://127.0.0.1:{port}", timeout=1800
                            )
                            break
                        except Exception as e:
                            if "ECONNREFUSED" not in str(e):
                                raise
                            await asyncio.sleep(0.4)
                if os.name != "nt":
                    opened = await asyncio.to_thread(
                        subprocess.check_output,
                        ["lsof", "-p", str(child.pid), "-Fn"],
                        text=True,
                    )
                    assert (
                        str(ui) in opened
                        and str(Path.home() / "Library/Application Support/Codex/")
                        + "/"
                        not in opened
                    )
                context = browser.contexts[0]
                async with asyncio.timeout(18):
                    while not context.pages:
                        await asyncio.sleep(0.2)
                page = context.pages[0]
                editor = await composer(page)
                await select_installed_plugin(page, editor)
                await editor.press("End")
                await editor.press_sequentially(
                    " Use the plugin on the designated verification window.", delay=5
                )
                await editor.press("Enter")

                async def confirm():
                    while True:
                        button = page.get_by_role(
                            "button",
                            name=re.compile(
                                r"^(Allow once|Allow|Approve once|Approve|允许一次|允许|批准一次|批准|仅本次允许)$",
                                re.IGNORECASE,
                            ),
                        ).first
                        if gateway.count and await button.is_visible():
                            await button.click(timeout=2500)
                        await asyncio.sleep(0.35)

                approvals = asyncio.create_task(confirm())
                try:
                    first, _ = await gateway.execute(
                        "marker=42\nprint('directory',isinstance(computer.list_apps(),list))"
                    )
                    assert "directory True" in first, first[:500]
                    result, _ = await gateway.execute("print('retained',marker)")
                    assert "retained 42" in result, result[:500]
                    if os.name == "nt":
                        await windows_window(lambda: nullcontext(gateway))
                    else:
                        await macos_window(fixture, lambda: nullcontext(gateway))
                    await check_field_write(gateway)
                    gateway.calls.put(None)
                    await page.get_by_text(
                        "Desktop check complete.", exact=True
                    ).first.wait_for(timeout=30000)
                    print(
                        f"PASS native desktop composer and plugin mention, {gateway.count} installed tool calls, "
                        f"{gateway.directory_waits} extra read-only tool lookups, final reply rendered."
                    )
                except Exception:
                    body = " ".join((await page.locator("body").inner_text()).split())
                    print("Fresh desktop after submission:", body[-850:], flush=True)
                    print("First model request:", gateway.first_request, flush=True)
                    try:
                        print_startup_status(profile)
                    except sqlite3.Error as e:
                        print("Fresh desktop startup log:", e, flush=True)
                    raise
                finally:
                    approvals.cancel()
                    await asyncio.gather(approvals, return_exceptions=True)
        finally:
            if child is not None:
                await stop_editor(child)
            gateway.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("cli", type=Path)
    parser.add_argument("market", type=Path)
    parser.add_argument("--macos-fixture", type=Path, required=os.name != "nt")
    a = parser.parse_args()
    asyncio.run(
        asyncio.wait_for(
            verify(
                a.binary.resolve(), a.cli.resolve(), a.market.resolve(), a.macos_fixture
            ),
            220,
        )
    )
