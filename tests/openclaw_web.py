"""Send a desktop task from the published OpenClaw Control UI on a fresh Gateway."""

import asyncio
import json
from contextlib import asynccontextmanager
from urllib.parse import urlsplit

from playwright.async_api import async_playwright

SESSION = "agent:main:desktop-verification"


@asynccontextmanager
async def conversation(command, env, root, port, message):
    dashboard = await asyncio.create_subprocess_exec(
        *command,
        "dashboard",
        "--no-open",
        "--json",
        cwd=root,
        env=env,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    output, _ = await dashboard.communicate()
    handoff = json.loads(output)
    assert dashboard.returncode == 0 and handoff.get("ok"), (
        "Gateway did not issue a dashboard link"
    )
    url = urlsplit(handoff["browserUrl"])
    assert url.hostname in ("localhost", "127.0.0.1") and url.port == port

    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(channel="chrome")
        try:
            page = await browser.new_page()
            await page.goto(handoff["browserUrl"])
            await page.wait_for_function(
                "() => window.openclawControlUi?.snapshot().gatewayPhase === 'connected'",
                timeout=45_000,
            )
            await page.goto(
                f"{url.scheme}://{url.netloc}/chat/main/desktop-verification"
            )
            pane = page.locator("openclaw-chat-pane.chat-pane-cache__pane--active")
            composer = pane.get_by_role("textbox")
            await composer.fill(message, timeout=45_000)
            await composer.press("Enter")
            yield page
        finally:
            await browser.close()
