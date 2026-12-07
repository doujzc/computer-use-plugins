"""Register the released connector and send a task from WorkSwarm's own Web interface."""

import asyncio
import re

from playwright.async_api import TimeoutError as PlaywrightTimeout
from playwright.async_api import async_playwright


CONNECTORS = re.compile(r"^(连接器|Connectors?|MCP)$", re.I)


async def register(page, config, landing_page):
    editor = page.get_by_test_id("chat-panel-input")
    await editor.wait_for(timeout=45_000)
    skip = page.get_by_role("button", name=re.compile(r"^(跳过|Skip)$", re.I))

    # A late tour click dismisses the connector picker. Finish the first-run tour
    # before opening any menus. Some editions do not show it.
    try:
        await skip.wait_for(timeout=40_000)
    except PlaywrightTimeout:
        pass
    else:
        await skip.click()
        await skip.wait_for(state="hidden")
    await page.get_by_role(
        "button", name=re.compile(r"^(扩展|Extensions)$", re.I)
    ).click()
    await (
        page.get_by_test_id("connector-market-tab")
        .filter(has_text=re.compile("我的|My", re.I))
        .click()
    )
    await (
        page.get_by_test_id("connector-market-my-kind-tab")
        .filter(has_text=CONNECTORS)
        .click()
    )
    await page.get_by_test_id("connector-market-create-menu").click()
    menu = page.get_by_test_id("connector-market-create-menu-popover")
    await menu.get_by_text(
        re.compile("配置连接器|Configure Connector|Register", re.I)
    ).click()
    field = page.get_by_test_id("connector-market-register-mcp-json")
    await field.fill(config.read_text(encoding="utf-8"))
    await page.locator(".form-page-layout__footer-btn-primary").click()
    await field.wait_for(state="hidden", timeout=40_000)
    # A fresh task page must find the previously saved connector.
    await page.goto(landing_page)
    await editor.wait_for(timeout=45_000)
    await page.get_by_test_id("chat-panel-input-attach-trigger").click()
    await page.get_by_test_id("chat-panel-input-attach-menu-extension").click()
    await (
        page.get_by_test_id("chat-panel-extension-picker-tab")
        .filter(has_text=CONNECTORS)
        .click()
    )
    item = page.get_by_test_id("chat-panel-extension-picker-item").filter(
        has_text="openjiuwen-computer-use"
    )
    toggle = item.get_by_role("switch")
    connect = item.get_by_role("button", name=re.compile(r"连接|Connect", re.I))
    await toggle.or_(connect).first.wait_for(timeout=25_000)
    if await connect.is_visible():
        await connect.click()
    await toggle.wait_for(timeout=25_000)
    if await toggle.get_attribute("aria-checked") != "true":
        await toggle.click()
    await editor.click()
    return editor


async def allow_fixture_actions(page):
    allow = page.get_by_role(
        "button",
        name=re.compile(
            r"^(允许|允许一次|本次允许|同意|确认执行|Allow once|Allow|Approve)$", re.I
        ),
    ).first
    while True:
        await allow.click(timeout=0)


async def chat(port, token, config, verify_tools):
    async with asyncio.timeout(55):
        while True:
            try:
                _, connection = await asyncio.open_connection("127.0.0.1", port)
                connection.close()
                await connection.wait_closed()
                break
            except OSError:
                await asyncio.sleep(0.3)
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(channel="chrome")
        try:
            page = await browser.new_page(locale="en-US")
            landing_page = f"http://127.0.0.1:{port}/?dt={token}"
            await page.goto(landing_page)
            try:
                editor = await register(page, config, landing_page)
                print(
                    "Registered the installed JSON and enabled the connector in this conversation.",
                    flush=True,
                )
                prompt = "Use the installed openJiuwen MCP service to operate the verification window."
                await editor.fill(prompt)
                await editor.press("Enter")
                await page.get_by_text(prompt, exact=True).first.wait_for()
                approvals = asyncio.create_task(allow_fixture_actions(page))
                try:
                    await verify_tools()
                    await page.get_by_text(
                        "Desktop check complete.", exact=True
                    ).first.wait_for(timeout=35_000)
                finally:
                    approvals.cancel()
                    await asyncio.gather(approvals, return_exceptions=True)
            except Exception:
                print(
                    "WorkSwarm test window:",
                    (await page.locator("body").inner_text())[-1600:],
                    flush=True,
                )
                raise
        finally:
            await browser.close()
