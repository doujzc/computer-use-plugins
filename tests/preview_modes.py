# /// script
# requires-python = ">=3.12"
# dependencies = ["playwright"]
# ///
"""Exercise the installed SDK's actual MCP Apps view in Chromium against three host mode lists."""

import argparse
import asyncio
import json
from functools import partial
from pathlib import Path

from playwright.async_api import async_playwright
from stdio import connect

HOST = """<!doctype html><iframe allow="fullscreen"></iframe><script>
const iframe = document.querySelector("iframe");
const frameImage = document.createElement("canvas").toDataURL("image/jpeg").split(",")[1];
window.requests = [];
addEventListener("message", ({data, source}) => {
  if (source !== iframe.contentWindow || data.jsonrpc !== "2.0") return;
  if (data.method === 'ui/notifications/initialized' && window.snapshotOnly) {
    const canvas = document.createElement('canvas'); canvas.width = 23; canvas.height = 17;
    source.postMessage({jsonrpc:'2.0', method:'ui/notifications/tool-result', params:{
      content:[{type:'image',mimeType:'image/png',data:canvas.toDataURL().split(',')[1]}]}},'*');
  }
  if (!("id" in data)) return;
  let result;
  if (data.method === "ui/initialize") {
    result = {hostContext: {displayMode: "inline", availableDisplayModes: window.modes}};
  } else if (data.method === "resources/read") {
    const value = data.params.uri.endsWith("/source") ? {url: null} :
      (window.snapshotOnly ? {generation:0, sequence:0, available:false} :
      {generation: 1, sequence: 1, available: true, name: "Test window", image: frameImage});
    result = {contents: [{text: JSON.stringify(value)}]};
  } else if (data.method === "ui/request-display-mode") {
    window.requests.push(data.params.mode);
    result = {mode: data.params.mode};
  } else return;
  source.postMessage({jsonrpc: "2.0", id: data.id, result}, "*");
});
</script>"""


async def serve_html(content, route):
    await route.fulfill(body=content, content_type="text/html")


async def view_from(config, preview):
    servers = json.loads(config.read_bytes())
    server = servers.get("servers", servers.get("mcpServers"))[
        "openjiuwen-computer-use"
    ]
    async with connect([server["command"], *server["args"]], preview=preview) as client:
        tools = (await client.request("tools/list"))["tools"]
        tool = next(t for t in tools if t["name"] == "computer_use")
        uri = tool["_meta"]["ui"]["resourceUri"]
        view = (await client.request("resources/read", {"uri": uri}))["contents"][0]
        assert view["mimeType"] == "text/html;profile=mcp-app"
        assert all(
            "ui" not in t.get("_meta", {}) for t in tools if t["name"] != "computer_use"
        )
        return view["text"]


async def verify(config, chrome):
    standard = await view_from(config, preview=True)
    web = await view_from(config.with_name("workbuddy-web.json"), preview=False)
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(channel=chrome)
        for view, modes, expected in [
            (standard, ["inline"], []),
            (standard, ["inline", "fullscreen"], ["fullscreen"]),
            (standard, ["inline", "fullscreen", "pip"], ["pip"]),
            (web, None, ["pip"]),
            (web, [], []),
            (web, ["inline", "fullscreen"], []),
            (web, ["inline", "pip"], ["pip"]),
        ]:
            async with await browser.new_context() as context:
                page = await context.new_page()
                await page.route(
                    "http://localhost/host",
                    partial(serve_html, HOST),
                )
                await page.route(
                    "http://localhost/view",
                    partial(serve_html, view),
                )
                await page.goto("http://localhost/host")
                await page.evaluate(
                    "(modes) => { window.modes = modes; document.querySelector('iframe').src = '/view'; }",
                    modes,
                )
                frame = page.frame_locator("iframe")
                await frame.get_by_text("Test window").wait_for(state="attached")
                assert await page.evaluate("window.requests") == []
                button = frame.get_by_role("button", name="放大预览")
                await button.focus()
                await button.press("Enter")
                if expected:
                    await page.wait_for_function("window.requests.length > 0")
                else:
                    # Allow any requested mode or popup from the user gesture to reach the host.
                    await page.evaluate(
                        "new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))"
                    )
                assert await page.evaluate("window.requests") == expected
                assert len(context.pages) == 1
            print(f"PASS host modes {modes}, expand requested {expected}")
        async with await browser.new_context() as context:
            page = await context.new_page()
            await page.route("http://localhost/host", partial(serve_html, HOST))
            await page.route("http://localhost/view", partial(serve_html, web))
            await page.goto("http://localhost/host")
            await page.evaluate(
                "window.snapshotOnly=true;document.querySelector('iframe').src='/view'"
            )
            frame = page.frame_locator("iframe")
            await frame.get_by_text("本次操作截图").wait_for(
                state="attached", timeout=2500
            )
            assert await frame.locator("canvas").evaluate("e=>[e.width,e.height]") == [
                23,
                17,
            ]
            assert await page.evaluate("window.requests") == []
            print(
                "PASS the current tool screenshot kept its original pixels without a live stream"
            )
        await browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config", type=Path, help="installed config/vscode.json")
    parser.add_argument(
        "--chrome", default="chrome", help="installed Chromium browser channel"
    )
    args = parser.parse_args()
    asyncio.run(verify(args.config, args.chrome))
