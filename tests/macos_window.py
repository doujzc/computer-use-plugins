"""Click one control in the upstream WindowContentProbe fixture through a host's MCP command."""

import argparse
import asyncio
import base64
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from stdio import connect


async def check(bundle, connection):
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
            async with connection() as client:
                text, blocks = await client.execute(
                    "import time\n"
                    "for attempt in range(12):\n"
                    f"    windows = computer.list_windows(app_name={bundle.stem!r}).windows\n"
                    f"    matches = [w for w in windows if w.title == {title!r}]\n"
                    "    if len(matches) == 1: break\n"
                    "    time.sleep(0.15)\n"
                    "if not matches:\n"
                    "    import ctypes\n"
                    "    ax = ctypes.CDLL('/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices')\n"
                    "    cg = ctypes.CDLL('/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics')\n"
                    "    ax.AXIsProcessTrusted.restype = cg.CGPreflightScreenCaptureAccess.restype = ctypes.c_bool\n"
                    "    raise RuntimeError(f'Fixture discovery: {len(windows)} windows, "
                    "{sum(bool(w.title) for w in windows)} titled, accessibility={ax.AXIsProcessTrusted()}, "
                    "screen_recording={cg.CGPreflightScreenCaptureAccess()}')\n"
                    "(window,) = matches\napp = computer.app(window.app_id)\n"
                    "app.read(view='both', full=True, window=window.window_ref)"
                )
                assert title + " icon" in text and title + " poster" in text, text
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
                    "One directed down/up; adjacent and sibling controls untouched; foreground retained.",
                    flush=True,
                )
                images = [b for b in blocks if b["type"] == "image"]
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
    asyncio.run(
        asyncio.wait_for(check(args.bundle, lambda: connect(args.command)), timeout=150)
    )
