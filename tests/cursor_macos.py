"""Import the portable installer link into the signed Cursor app on a fresh Mac runner."""

import argparse
import asyncio
import json
import os
import plistlib
import re
import socket
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from editor_install_link import NAME, installation_link
from playwright.async_api import async_playwright
from vscode_window import stop_editor


async def verify(bundle, config):
    if (
        os.environ.get("RUNNER_ENVIRONMENT") != "github-hosted"
        or sys.platform != "darwin"
    ):
        raise RuntimeError(
            "Run on a disposable hosted Mac user. Cursor may write the user's MCP config."
        )
    uri, expected = installation_link("cursor", config)
    with (
        TemporaryDirectory(prefix="cursor-import-") as tmp,
        socket.socket() as reservation,
    ):
        workspace = Path(tmp)
        reservation.bind(("127.0.0.1", 0))
        port = reservation.getsockname()[1]
        reservation.close()
        info = plistlib.loads((bundle / "Contents/Info.plist").read_bytes())
        product = json.loads(
            (bundle / "Contents/Resources/app/product.json").read_bytes()
        )
        binary = bundle / "Contents/MacOS" / info["CFBundleExecutable"]
        profile = Path.home() / "Library/Application Support" / product["nameShort"]
        print(
            "Signed editor:",
            bundle.name,
            info["CFBundleShortVersionString"],
            product.get("urlProtocol"),
            flush=True,
        )
        sources = [
            Path.home() / ".cursor/mcp.json",
            Path.home() / product["dataFolderName"] / "mcp.json",
            profile / "User/mcp.json",
            workspace / "profile/User/mcp.json",
            workspace / ".cursor/mcp.json",
        ]
        log = workspace / "startup.log"
        with log.open("wb") as output:
            process = await asyncio.create_subprocess_exec(
                binary,
                f"--user-data-dir={workspace / 'profile'}",
                "--remote-debugging-address=127.0.0.1",
                f"--remote-debugging-port={port}",
                "--force-renderer-accessibility",
                "--skip-welcome",
                "--skip-release-notes",
                "--disable-updates",
                "--locale=en",
                "--new-window",
                workspace,
                start_new_session=True,
                stdout=output,
                stderr=output,
            )
        try:
            async with async_playwright() as playwright:
                async with asyncio.timeout(60):
                    while True:
                        if process.returncode is not None:
                            raise RuntimeError(
                                f"Cursor exited during startup with {process.returncode}"
                            )
                        try:
                            browser = await playwright.chromium.connect_over_cdp(
                                f"http://127.0.0.1:{port}", timeout=2_000
                            )
                            break
                        except Exception as error:
                            if "ECONNREFUSED" not in str(error):
                                raise
                            await asyncio.sleep(0.5)
                context = browser.contexts[0]
                confirmed = False
                next_link = 0
                deadline = asyncio.get_running_loop().time() + 110
                while asyncio.get_running_loop().time() < deadline:
                    for path in sources:
                        if path.is_file():
                            data = json.loads(path.read_bytes())
                            server = data.get(
                                "mcpServers", data.get("servers", {})
                            ).get(NAME)
                            if server:
                                assert (
                                    server["command"] == expected["command"]
                                    and server["args"] == expected["args"]
                                )
                                print(
                                    f"PASS Cursor imported the release command and all {len(server['args'])} arguments through macOS."
                                )
                                return
                    for page in context.pages:
                        if await page.get_by_text(NAME, exact=False).first.is_visible():
                            install = page.get_by_role(
                                "button",
                                name=re.compile(
                                    r"^(Install|Install Server|Install MCP Server|Add Server|Confirm)$",
                                    re.IGNORECASE,
                                ),
                            ).first
                            if not confirmed and await install.is_visible():
                                await install.click(timeout=3500)
                                confirmed = True
                        else:
                            skip = page.get_by_role(
                                "button",
                                name=re.compile(
                                    r"^(Skip|Skip for now)$", re.IGNORECASE
                                ),
                            ).first
                            if await skip.is_visible():
                                await skip.click(timeout=3500)
                    now = asyncio.get_running_loop().time()
                    if not confirmed and now >= next_link:
                        opened = await asyncio.create_subprocess_exec(
                            "open", "-a", bundle, uri
                        )
                        if await opened.wait():
                            raise RuntimeError(
                                "macOS could not open the release installation link in Cursor"
                            )
                        next_link = now + 20
                    await asyncio.sleep(0.4)
                for page in context.pages:
                    print(
                        "Disposable Cursor window:",
                        (await page.locator("body").inner_text())[-1400:],
                    )
                raise RuntimeError(
                    f"Cursor did not persist the released service, confirmation clicked={confirmed}"
                )
        except Exception:
            print(
                "Installed editor startup:",
                log.read_text(errors="replace")[-2000:],
                flush=True,
            )
            raise
        finally:
            await stop_editor(process)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path)
    parser.add_argument("config", type=Path)
    args = parser.parse_args()
    asyncio.run(verify(args.bundle.resolve(), args.config.resolve()))
