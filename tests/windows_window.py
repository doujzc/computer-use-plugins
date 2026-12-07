"""Click one Windows Forms control through the installed MCP server on a signed-in desktop."""

import argparse
import asyncio
import base64
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from stdio import connect


async def check(connection):
    title = "openJiuwen host test " + uuid4().hex[:10]
    with TemporaryDirectory() as directory:
        state = Path(directory)
        fixture = Path(__file__).with_name("desktop-form.ps1")
        child = await asyncio.create_subprocess_exec(
            "powershell.exe",
            "-NoProfile",
            "-STA",
            "-File",
            str(fixture),
            directory,
            title,
        )
        try:
            while not (state / "state.json").exists():
                if child.returncode is not None:
                    raise RuntimeError(
                        f"Windows Forms exited before showing the test window ({child.returncode})"
                    )
                await asyncio.sleep(0.1)
            async with connection() as client:
                text, blocks = await client.execute(
                    f"app = computer.app(window_title={title!r})\napp.read(view='both', full=True)"
                )
                assert "Target button" in text and "Adjacent button" in text, text
                receipt, _ = await client.execute(
                    "app.element('Target button').click()"
                )
                for _ in range(50):
                    result = json.loads((state / "state.json").read_bytes())
                    if result["target"]:
                        break
                    await asyncio.sleep(0.1)
                assert result == {"target": 1, "adjacent": 0, "sibling": 0}, (
                    receipt,
                    result,
                )
                print("One click; target count 1, both control counts 0.", flush=True)
                images = [block for block in blocks if block["type"] == "image"]
                assert len(images) == 1, (
                    f"Model received {len(images)} images for the target window. "
                    + repr(
                        [
                            line[:180]
                            for line in text.splitlines()
                            if "image" in line.lower() or "screenshot" in line.lower()
                        ][-3:]
                    )
                )
                image = images[0]
                data = base64.b64decode(image["data"], validate=True)
                assert data.startswith((b"\x89PNG", b"\xff\xd8", b"RIFF")), image[
                    "mimeType"
                ]
            print(
                f"PASS: Windows window returned {image['mimeType']} ({len(data)} bytes), target fired once, both controls retained zero clicks."
            )
        finally:
            (state / "stop").touch()
            try:
                await asyncio.wait_for(child.wait(), timeout=10)
            except TimeoutError:
                child.terminate()
                await child.wait()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", nargs="+")
    args = parser.parse_args()
    asyncio.run(asyncio.wait_for(check(lambda: connect(args.command)), timeout=150))
