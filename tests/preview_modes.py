# /// script
# requires-python = ">=3.12"
# dependencies = ["playwright"]
# ///
"""Exercise the installed SDK's actual MCP Apps view in Chromium against three host mode lists."""

import argparse
import asyncio
import json
from pathlib import Path

from playwright.async_api import async_playwright
from stdio import connect

HOST = """<!doctype html><iframe allow="fullscreen"></iframe><script>
const iframe = document.querySelector("iframe");
const frameImage = document.createElement("canvas").toDataURL("image/jpeg").split(",")[1];
window.requests = [];
addEventListener("message", ({data, source}) => {
  if (source !== iframe.contentWindow || data.jsonrpc !== "2.0" || !("id" in data)) return;
  let result;
  if (data.method === "ui/initialize") {
    result = {hostContext: {displayMode: "inline", availableDisplayModes: window.modes}};
  } else if (data.method === "resources/read") {
    const value = data.params.uri.endsWith("/source") ? {url: null} :
      {generation: 1, sequence: 1, available: true, name: "Test window", image: frameImage};
    result = {contents: [{text: JSON.stringify(value)}]};
  } else if (data.method === "ui/request-display-mode") {
    window.requests.push(data.params.mode);
    result = {mode: data.params.mode};
  } else return;
  source.postMessage({jsonrpc: "2.0", id: data.id, result}, "*");
});
</script>"""


async def verify(config, chrome):
    server = json.loads(config.read_bytes())["servers"]["openjiuwen-computer-use"]
    async with connect([server["command"], *server["args"]], preview=True) as client:
        tools = (await client.request("tools/list"))["tools"]
        tool = next(t for t in tools if t["name"] == "computer_use")
        uri = tool["_meta"]["ui"]["resourceUri"]
        view = (await client.request("resources/read", {"uri": uri}))["contents"][0]
        assert view["mimeType"] == "text/html;profile=mcp-app"

    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(channel=chrome)
        for modes, expected in [
            (["inline"], []),
            (["inline", "fullscreen"], ["fullscreen"]),
            (["inline", "fullscreen", "pip"], ["pip"]),
        ]:
            async with await browser.new_context() as context:
                page = await context.new_page()
                await page.route(
                    "http://localhost/host",
                    lambda r: r.fulfill(body=HOST, content_type="text/html"),
                )
                await page.route(
                    "http://localhost/view",
                    lambda r: r.fulfill(body=view["text"], content_type="text/html"),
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
        await browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config", type=Path, help="installed config/vscode.json")
    parser.add_argument(
        "--chrome", default="chrome", help="installed Chromium browser channel"
    )
    args = parser.parse_args()
    asyncio.run(verify(args.config, args.chrome))
