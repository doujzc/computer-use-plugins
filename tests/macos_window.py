"""Click one control in the upstream WindowContentProbe fixture through a host's MCP command."""

import argparse
import asyncio
import base64
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from stdio import connect


async def check(bundle, command):
    title = "Host acceptance " + uuid4().hex[:10]
    with TemporaryDirectory() as directory:
        state = Path(directory)
        mode = state / "mode"
        mode.write_text("ordinary")
        child = await asyncio.create_subprocess_exec(
            "open", "-ngW", str(bundle), "--args", directory, title
        )
        try:
            snapshot = state / "state.json"
            while not snapshot.exists():
                await asyncio.sleep(0.1)
            initial = json.loads(snapshot.read_bytes())
            assert initial["front"] != initial["pid"] and initial["target"] == [0, 0]
            async with connect(command) as client:
                text, blocks = await client.execute(
                    f"(window,) = [w for w in computer.list_windows(app_name={bundle.stem!r}).windows "
                    f"if w.title == {title!r}]\napp = computer.app(window.app_id)\n"
                    "app.read(view='both', full=True, window=window.window_ref)"
                )
                assert title + " icon" in text and title + " poster" in text, text
                (image,) = [b for b in blocks if b["type"] == "image"]
                data = base64.b64decode(image["data"], validate=True)
                assert data.startswith((b"\x89PNG", b"\xff\xd8", b"RIFF")), image[
                    "mimeType"
                ]
                receipt, _ = await client.execute(
                    f"app.element({(title + ' icon')!r}, window=window.window_ref).click()"
                )
                for _ in range(40):
                    final = json.loads(snapshot.read_bytes())
                    if final["target"] == [1, 1]:
                        break
                    await asyncio.sleep(0.05)
                assert final["target"] == [1, 1], receipt
                assert final["poster"] == [0, 0] and final["sibling"] == [0, 0, 0, 0], (
                    final
                )
                assert (
                    final["front"] == initial["front"]
                    and final["targetFrontAtEvent"] == [initial["front"]] * 2
                ), final
            print(
                f"PASS: {image['mimeType']} ({len(data)} bytes), one directed down/up, adjacent and sibling controls untouched, foreground retained."
            )
        finally:
            mode.write_text("stop")
            await asyncio.wait_for(child.wait(), timeout=15)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path)
    parser.add_argument("command", nargs="+")
    args = parser.parse_args()
    asyncio.run(asyncio.wait_for(check(args.bundle, args.command), timeout=150))
