"""Verify screenshot bytes, MCP receipts and file ownership over three real SDK connections."""

import argparse
import asyncio
import base64
import json
import re
from pathlib import Path

from stdio import connect


def receipt_strings(value):
    if isinstance(value, str):
        try:
            nested = json.loads(value)
        except ValueError:
            yield value
        else:
            yield from receipt_strings(nested)
    elif isinstance(value, dict):
        for v in value.values():
            yield from receipt_strings(v)
    elif isinstance(value, list):
        for v in value:
            yield from receipt_strings(v)


class NativeReader:
    """Act as the model: open each file described in the installed tool's own receipt."""

    def __init__(self, model, reader):
        self.model = model
        self.reader = reader

    async def execute(self, code):
        text, blocks = await self.model.execute(code)
        images = []
        for line in receipt_strings(text):
            for match in re.finditer(
                r"Screenshot \d+×\d+\. Open with " + self.reader + r"\(", line
            ):
                args, _ = json.JSONDecoder().raw_decode(line[match.end() :])
                path = Path(
                    args["file_path"]
                    if self.reader == "read_file"
                    else args["files"][0]["path"]
                )
                assert (
                    path.parent.name.startswith("openjiuwen-observation-")
                    and path.is_file()
                )
                _, read = await self.model.execute(
                    {"tool": self.reader, "arguments": args}
                )
                (image,) = (b for b in read if b["type"] == "image")
                if self.reader == "read_files":
                    assert (
                        base64.b64decode(image["data"], validate=True)
                        == path.read_bytes()
                    )
                images.append(image)
        return text, [*blocks, *images]


DRAW = """from io import BytesIO
from PIL import Image
fixture = BytesIO()
Image.new("RGB", (23, 17), (15, 82, 131)).save(fixture, format="PNG")
print("before image")
print_image(fixture.getvalue())
print("after image")
"""


async def capture(client):
    reply = await client.request(
        "tools/call", {"name": "computer_use", "arguments": {"code": DRAW}}
    )
    assert not reply.get("isError"), reply.get("content")
    assert reply["_meta"]["computer-use"]["progress"]["completion"] == "finished"
    return reply["content"]


def file_receipt(blocks, reader):
    assert not any(block["type"] == "image" for block in blocks)
    text = "\n".join(block["text"] for block in blocks)
    match = re.search(
        r"Screenshot 23×17\. Open with " + reader + r"\((\{[^\n]+\})\)\.", text
    )
    assert match and text.index("before image") < match.start() < text.index(
        "after image"
    ), text
    args = json.loads(match[1])
    return Path(
        args["file_path"] if reader == "read_file" else args["files"][0]["path"]
    )


async def verify(command):
    async with connect(command) as regular:
        (direct,) = (b for b in await capture(regular) if b["type"] == "image")
        png = base64.b64decode(direct["data"], validate=True)
        assert png.startswith(b"\x89PNG")
    async with (
        connect([*command, "local-image-reader", "read_files"]) as cline,
        connect([*command, "local-image-reader", "read_file"]) as swarm,
    ):
        a = file_receipt(await capture(cline), "read_files")
        b = file_receipt(await capture(swarm), "read_file")
        assert a.parent != b.parent and a.read_bytes() == b.read_bytes() == png
        reset = await cline.request(
            "tools/call", {"name": "computer_use_reset", "arguments": {}}
        )
        assert not reset.get("isError") and not a.exists() and b.read_bytes() == png
    assert not b.exists()
    print(
        "PASS identical screenshot bytes, ordered text, completion metadata, independent reset and exit cleanup"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", nargs="+")
    asyncio.run(verify(parser.parse_args().command))
