"""Send a real WorkBuddy Code Web chat and open the SDK window in the host's own PiP panel."""

import argparse
import asyncio
import os
import re
import signal
import socket
from contextlib import nullcontext, suppress
from pathlib import Path
from tempfile import TemporaryDirectory

from macos_window import check as macos_window
from model_endpoint import Model
from playwright.async_api import Error, async_playwright
from windows_window import check as windows_window

FLOATING = """() => Array.from(document.querySelectorAll('iframe')).flatMap(frame => {
  for(let el=frame.parentElement; el; el=el.parentElement) {
    if(getComputedStyle(el).position === 'fixed') {
      const rect = el.getBoundingClientRect();
      if (rect.width > 0 && rect.width < innerWidth && rect.height < innerHeight)
        return [[rect.x, rect.y, rect.width, rect.height].map(Math.round)];
    }
  }
  return [];
})"""


async def drag(page, x, y, dx, dy):
    await page.mouse.move(x, y)
    await page.mouse.down()
    try:
        await page.mouse.move(x + dx, y + dy, steps=8)
    finally:
        await page.mouse.up()


async def open_pip(page):
    try:
        async with asyncio.timeout(38):
            while True:
                for frame in reversed(page.frames):
                    if frame.is_detached():
                        continue
                    button = frame.get_by_role("button", name="放大预览")
                    try:
                        if not await button.is_visible():
                            continue
                        pixels = await frame.locator("canvas").evaluate(
                            "el => [el.width, el.height]"
                        )
                        if min(pixels) > 100:
                            await button.focus(timeout=1800)
                            await button.press("Enter", timeout=1800)
                            return pixels
                    except Error:
                        if not frame.is_detached():
                            raise
                await asyncio.sleep(0.2)
    except TimeoutError:
        snapshots = []
        for frame in page.frames:
            if not frame.is_detached():
                snapshots.append(
                    await frame.evaluate(
                        "({events:window.previewEvidence, frames:document.querySelectorAll('iframe').length})"
                    )
                )
        raise RuntimeError(
            f"The host did not display a window frame: {snapshots}"
        ) from None


class Viewer:
    def __init__(self, model, page):
        self.model = model
        self.page = page

    async def execute(self, code):
        result = await self.model.execute(code)
        if ".click()" in code:
            pixels = await open_pip(self.page)
            title = self.page.get_by_text(
                re.compile(r"^(画中画|Picture.in.picture)$", re.IGNORECASE)
            )
            await title.wait_for(state="visible", timeout=12000)
            boxes = await self.page.evaluate(FLOATING)
            assert len(boxes) == 1 and len(self.page.context.pages) == 1, boxes
            original = boxes[0]
            header = await title.bounding_box()
            await drag(
                self.page,
                header["x"] + 10,
                header["y"] + header["height"] / 2,
                -70,
                -50,
            )
            (moved,) = await self.page.evaluate(FLOATING)
            x, y, width, height = moved
            await drag(self.page, x + width - 3, y + height - 3, -55, -30)
            (resized,) = await self.page.evaluate(FLOATING)
            close = self.page.get_by_role(
                "button", name=re.compile("^(关闭|Close)$")
            ).last
            await close.click()
            await title.wait_for(state="hidden", timeout=8000)
            assert not await self.page.evaluate(FLOATING)
            await open_pip(self.page)
            await title.wait_for(state="visible", timeout=8000)
            assert len(await self.page.evaluate(FLOATING)) == 1
            await close.click()
            await title.wait_for(state="hidden", timeout=8000)
            print(
                f"PASS host-managed PiP: {pixels[0]} x {pixels[1]} SDK pixels in a {original[2]} x {original[3]} floating panel. "
                f"After dragging its title: {original[:2]} -> {moved[:2]}. After dragging its lower right corner: "
                f"{moved[2:]} -> {resized[2:]}. Closed, reopened and closed through the host UI.",
                flush=True,
            )
        return result


async def verify(binary, config, fixture):
    with TemporaryDirectory(prefix="workbuddy-web-") as tmp:
        root = Path(tmp)
        workspace = root / "Desktop preview test"
        profile = root / "profile"
        workspace.mkdir()
        profile.mkdir()
        (profile / ".mcp.json").write_bytes(config.read_bytes())
        model = Model()
        env = dict(
            os.environ,
            CODEBUDDY_CONFIG_DIR=str(profile),
            CODEBUDDY_BASE_URL=model.url,
            CODEBUDDY_API_KEY="local-fixture",
            CODEBUDDY_MODEL="claude-sonnet-4-6",
            CODEBUDDY_DEFER_TOOL_LOADING="false",
            CODEBUDDY_FIRST_RUN_MCP_PREWAIT_TIMEOUT_MS="25000",
        )
        with socket.socket() as reserved:
            reserved.bind(("127.0.0.1", 0))
            port = reserved.getsockname()[1]
        log = root / "gateway.log"
        with log.open("wb") as output:
            child = await asyncio.create_subprocess_exec(
                "node",
                str(binary),
                "--serve",
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
                "--auth",
                "password",
                "--agent",
                "cli",
                "--permission-mode",
                "dontAsk",
                "--mcp-config",
                str(config),
                "--allowedTools",
                "mcp__openjiuwen-computer-use__computer_use",
                cwd=workspace,
                env=env,
                stdout=output,
                stderr=asyncio.subprocess.STDOUT,
                start_new_session=os.name != "nt",
            )
            try:
                async with asyncio.timeout(45):
                    while True:
                        if child.returncode is not None:
                            raise RuntimeError(
                                f"WorkBuddy Code exited {child.returncode} before the Web UI opened"
                            )
                        match = re.search(
                            rf"http://(?:127\.0\.0\.1|localhost):{port}/[^\s\x1b]*password=[a-zA-Z0-9%_~.\-]+",
                            log.read_text(encoding="utf-8", errors="replace"),
                        )
                        if match:
                            break
                        await asyncio.sleep(0.3)
                async with async_playwright() as p:
                    browser = await p.chromium.launch(channel="chrome")
                    page = await browser.new_page(
                        viewport={"width": 1280, "height": 780}
                    )
                    await page.context.add_init_script("""window.previewEvidence = {};
                      addEventListener('message', ({data}) => {
                        if(data?.jsonrpc !== '2.0') return;
                        if(data.method === 'ui/notifications/tool-result') {
                          window.previewEvidence.toolResult = data.params?.content?.map(x=>x.type) ?? [];
                        }
                        if(data.method === 'resources/read') {
                          window.previewEvidence.read = data.params.uri.split('?')[0];
                        }
                        const item = data.result?.contents?.[0];
                        if(item?.mimeType === 'application/json' && item.text) {
                          try { const x=JSON.parse(item.text); if('available' in x) window.previewEvidence.frame=[x.available,x.generation,x.sequence]; } catch {}
                        }
                      });""")
                    await page.goto(match[0])
                    composer = page.get_by_role(
                        "textbox",
                        name=re.compile("给智能体发消息|message", re.IGNORECASE),
                    )
                    await composer.fill(
                        "Use the installed openJiuwen tool to observe and operate the local test window."
                    )
                    await page.get_by_role(
                        "button", name=re.compile("^发送|^Send")
                    ).click()
                    first, _ = await model.execute(
                        "v=42\nprint('directory',isinstance(computer.list_apps(),list))"
                    )
                    assert "directory True" in first, first
                    second, _ = await model.execute("print('retained',v)")
                    assert "retained 42" in second, second
                    viewer = Viewer(model, page)
                    if os.name == "nt":
                        await windows_window(lambda: nullcontext(viewer))
                    else:
                        await macos_window(fixture, lambda: nullcontext(viewer))
                    model.finish(verified=True)
                    print(
                        f"PASS WorkBuddy Code Web conversation: {model.count} actual tool calls",
                        flush=True,
                    )
                    await browser.close()
            finally:
                model.finish()
                if child.returncode is None:
                    if os.name == "nt":
                        stop = await asyncio.create_subprocess_exec(
                            "taskkill",
                            "/PID",
                            str(child.pid),
                            "/T",
                            "/F",
                            stdout=asyncio.subprocess.DEVNULL,
                        )
                        await stop.wait()
                    else:
                        with suppress(ProcessLookupError):
                            os.killpg(child.pid, signal.SIGTERM)
                    await asyncio.wait_for(child.wait(), 15)
                model.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("config", type=Path)
    parser.add_argument("--macos-fixture", type=Path, required=os.name != "nt")
    args = parser.parse_args()
    asyncio.run(
        verify(args.binary.resolve(), args.config.resolve(), args.macos_fixture)
    )
