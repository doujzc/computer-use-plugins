"""Exercise the released DSH Web floating preview against an actual Windows Forms window."""

import argparse
import asyncio
import json
import os
import re
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from dsh_conversation import install_plugin
from model_endpoint import Model
from playwright.async_api import TimeoutError as PlaywrightTimeout
from playwright.async_api import async_playwright


async def preview(url, model, title):
    async with async_playwright() as p:
        browser = await p.chromium.launch(channel="chrome")
        try:
            page = await browser.new_page(viewport={"width": 1200, "height": 900})
            await page.goto(url)
            for label in (r"^(继续|Continue)$", r"^(关闭|Close)$"):
                button = page.get_by_role("button", name=re.compile(label)).first
                try:
                    await button.click(timeout=1500)
                except PlaywrightTimeout:
                    pass
            workspace = page.get_by_text("Popup Preview Test", exact=True).first
            if await workspace.is_visible():
                await workspace.click()
            composer = page.locator("[contenteditable=true],textarea").last
            await composer.fill(
                "Use computer_use to read the local preview test window."
            )
            await composer.press("Enter")
            observation = asyncio.create_task(
                model.execute(
                    f"app=computer.app(window_title={title!r})\napp.read(view='both',full=True)"
                )
            )
            floating = page.locator(".ojcu-pip")
            image = floating.locator("img")
            allow = page.get_by_role(
                "button",
                name=re.compile(
                    "允许一次|仅此次|仅允许本次|Allow once|Allow this time",
                    re.IGNORECASE,
                ),
            ).first
            async with asyncio.timeout(90):
                while not await image.is_visible():
                    if observation.done() and observation.exception():
                        await observation
                    if await allow.is_visible():
                        await allow.click()
                    await asyncio.sleep(0.25)
            text, blocks = await observation
            assert "Target button" in text and any(
                b["type"] == "image" for b in blocks
            ), text
            pixels = await image.evaluate("el => [el.naturalWidth, el.naturalHeight]")
            assert min(pixels) > 0, pixels
            box = await floating.bounding_box()
            x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
            await page.mouse.move(x, y)
            await page.mouse.down()
            await page.mouse.move(x - 45, y + 28, steps=8)
            await page.mouse.up()
            moved = await floating.bounding_box()
            assert abs(box["x"] - moved["x"]) + abs(box["y"] - moved["y"]) > 20
            await floating.hover()
            await floating.get_by_role(
                "button", name=re.compile("放大画中画|Enlarge preview")
            ).click()
            assert (await floating.bounding_box())["width"] != moved["width"]
            await floating.hover()
            await floating.get_by_role(
                "button", name=re.compile("关闭画中画|Close preview")
            ).click()
            await floating.wait_for(state="hidden")
            await page.get_by_role(
                "button", name=re.compile("显示画中画|Show picture in picture")
            ).click()
            await image.wait_for(state="visible")
            model.finish(verified=True)
            await floating.wait_for(state="hidden", timeout=25000)
            print(
                f"PASS released DSH Web preview {pixels}, dragged, resized, closed, reopened and hidden at turn end"
            )
        finally:
            await browser.close()


async def verify(program, archive):
    with TemporaryDirectory(prefix="dsh-web-") as tmp:
        root = Path(tmp)
        workspace = root / "Popup Preview Test"
        workspace.mkdir()
        model = Model()
        env = dict(
            os.environ,
            DSH_HOME=str(root / "dsh"),
            DSH_FIXTURE_WORKSPACE=str(workspace),
            DSH_ACCEPTANCE_KEY="local-fixture",
            DEEPSEEK_API_KEY="local-fixture",
        )
        cmd = ["node", str(program)]
        await install_plugin(cmd, archive, root, env, "web")
        setup = root / "workspace.mjs"
        setup.write_text(
            "export const inject=['workspaceRegistry'];\n"
            "export async function apply(ctx){await ctx.workspaceRegistry.create(process.env.DSH_FIXTURE_WORKSPACE)}\n"
        )
        patch = root / "model.json"
        patch.write_text(
            json.dumps(
                [
                    {
                        "id": "llm-deepseek",
                        "config": {
                            "baseURL": model.url,
                            "apiKeyEnv": "DSH_ACCEPTANCE_KEY",
                        },
                    },
                    {"id": "test-workspace", "name": str(setup)},
                ]
            )
        )
        title = "Preview fixture " + uuid4().hex[:10]
        fixture = await asyncio.create_subprocess_exec(
            "powershell.exe",
            "-NoProfile",
            "-STA",
            "-File",
            str(Path(__file__).with_name("desktop-form.ps1")),
            tmp,
            title,
        )
        log = root / "web.log"
        with log.open("wb") as output:
            child = await asyncio.create_subprocess_exec(
                *cmd,
                "--profile",
                "web",
                "--patch",
                str(patch),
                "--port",
                "0",
                "--no-open",
                cwd=root,
                env=env,
                stdout=output,
                stderr=output,
            )
        try:
            async with asyncio.timeout(150):
                while child.returncode is None:
                    lines = log.read_text(encoding="utf-8", errors="replace")
                    match = re.search(
                        r"dsh web:\s*(https?://127\.0\.0\.1:\d+/\?token=[\w-]+)", lines
                    )
                    if match and (root / "state.json").exists():
                        await preview(match[1], model, title)
                        return
                    await asyncio.sleep(0.3)
                raise RuntimeError(
                    f"DSH Web exited during startup ({child.returncode}): {re.sub(r'token=[\w-]+', 'token=…', lines[-900:])}"
                )
        finally:
            model.finish()
            (root / "stop").touch()
            await asyncio.wait_for(fixture.wait(), 10)
            if child.returncode is None:
                terminate = await asyncio.create_subprocess_exec(
                    "taskkill",
                    "/PID",
                    str(child.pid),
                    "/T",
                    "/F",
                    stdout=asyncio.subprocess.DEVNULL,
                )
                await terminate.wait()
            await child.wait()
            model.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("program", type=Path)
    parser.add_argument("archive", type=Path)
    args = parser.parse_args()
    asyncio.run(verify(args.program.resolve(), args.archive.resolve()))
