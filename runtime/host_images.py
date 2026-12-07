"""Deliver published MCP image blocks through the host's native local image reader."""

import argparse
import asyncio
import base64
import json
import signal
from collections import deque
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

from computer_use_mcp.server import ComputerUseServer
from mcp import types
from PIL import Image


class LocalImages:
    def __init__(self, reader):
        self.reader = reader
        self.observations = deque()

    def clear(self):
        while self.observations:
            self.observations.popleft().cleanup()

    def present(self, content):
        if not any(isinstance(block, types.ImageContent) for block in content):
            return content
        folder = None
        output = []
        try:
            folder = TemporaryDirectory(
                prefix="openjiuwen-observation-", ignore_cleanup_errors=True
            )
            for index, block in enumerate(content):
                if not isinstance(block, types.ImageContent):
                    output.append(block)
                    continue
                data = base64.b64decode(block.data, validate=True)
                with Image.open(BytesIO(data)) as im:
                    width, height = im.size
                    suffix = {"JPEG": "jpg", "WEBP": "webp", "PNG": "png"}[im.format]
                path = Path(folder.name, f"window-{index}.{suffix}")
                path.write_bytes(data)
                args = (
                    {"file_path": str(path)}
                    if self.reader == "read_file"
                    else {"files": [{"path": str(path)}]}
                )
                instruction = f"Screenshot {width}×{height}. Open with {self.reader}({json.dumps(args, ensure_ascii=False)})."
                if self.reader == "read_file":
                    instruction += " Map points from a resized view back to these dimensions."
                output.append(types.TextContent(type="text", text=instruction))
        except (OSError, ValueError, KeyError) as exc:
            if folder is not None:
                folder.cleanup()
            return [
                *content,
                types.TextContent(
                    type="text", text=f"Local screenshot file unavailable: {exc}"
                ),
            ]

        self.observations.append(folder)
        if len(self.observations) > 8:
            self.observations.popleft().cleanup()
        return output


async def serve(reader, allow_global_input):
    host = ComputerUseServer(allow_global_input=allow_global_input)
    images = LocalImages(reader)
    # Let the installed SDK own dispatch, cancellation, approvals, progress and previews.
    # Change only image blocks of its completed call at the MCP response boundary.
    dispatch = host.server.request_handlers[types.CallToolRequest]

    async def call(request):
        response = await dispatch(request)
        result = response.root
        if isinstance(result, types.CallToolResult):
            if request.params.name == "computer_use_reset" and not result.isError:
                images.clear()
            elif request.params.name == "computer_use":
                delivered = images.present(result.content)
                if delivered is not result.content:
                    return types.ServerResult(
                        result.model_copy(update={"content": delivered})
                    )
        return response

    host.server.request_handlers[types.CallToolRequest] = call
    loop = asyncio.get_running_loop()
    task = asyncio.current_task()
    try:
        loop.add_signal_handler(signal.SIGTERM, task.cancel)
    except (NotImplementedError, RuntimeError):
        pass
    try:
        await host.run()
    finally:
        images.clear()


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reader", choices=["read_file", "read_files"])
    parser.add_argument(
        "--allow-global-input", action=argparse.BooleanOptionalAction, default=True
    )
    args = parser.parse_args(argv)
    try:
        asyncio.run(serve(args.reader, args.allow_global_input))
    except asyncio.CancelledError:
        pass
