"""Verify the installed Antigravity plugin through a real CLI turn using its Gemini gateway."""

import argparse
import asyncio
import json
import os
import queue
import re
import subprocess
import threading
from contextlib import nullcontext
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory

from field_write import check as check_field_write
from macos_window import check as macos_window
from windows_window import check as windows_window

NAME = "openjiuwen-computer-use"
SERVER = NAME + "_desktop"
FINAL = "Desktop verification complete."


def content_blocks(value):
    if isinstance(value, str):
        yield {"type": "text", "text": value}
    elif isinstance(value, list):
        for part in value:
            yield from content_blocks(part)
    elif isinstance(value, dict):
        if image := value.get("inlineData") or value.get("inline_data"):
            yield {
                "type": "image",
                "mimeType": image.get("mimeType", image.get("mime_type")),
                "data": image["data"],
            }
        else:
            for item in value.values():
                yield from content_blocks(item)


class Gateway:
    def __init__(self):
        self.steps = queue.Queue()
        self.results = queue.Queue()
        self.count = 0
        self.received = 0
        owner = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                if "countTokens" in self.path:
                    self.reply({"totalTokens": 1000})
                    return
                if (
                    "GenerateContent" not in self.path
                    and "generateContent" not in self.path
                ):
                    self.send_error(404)
                    return
                tools = {
                    f["name"]
                    for t in body.get("tools", [])
                    for f in t.get("functionDeclarations", [])
                }
                instructions = "\n".join(
                    p.get("text", "")
                    for p in body.get("systemInstruction", {}).get("parts", [])
                )
                listed = re.search(
                    r"^# " + re.escape(SERVER) + r"\s+Lazy:\s+computer_use\s",
                    instructions,
                    re.MULTILINE,
                )
                contents = body.get("contents", [])
                responses = [
                    m["parts"]
                    for m in contents
                    if any(
                        p.get("functionResponse", {}).get("name") == "call_mcp_tool"
                        for p in m.get("parts", [])
                    )
                ]
                if owner.count > owner.received and len(responses) > owner.received:
                    owner.results.put(list(content_blocks(responses[-1])))
                    owner.received += 1
                if (
                    listed
                    and "call_mcp_tool" in tools
                    and owner.count == owner.received
                ):
                    step = owner.steps.get(timeout=65)
                else:
                    step = None
                if step is None:
                    part = {"text": FINAL}
                else:
                    owner.count += 1
                    part = {
                        "functionCall": {
                            "name": "call_mcp_tool",
                            "args": {
                                "ServerName": SERVER,
                                "ToolName": "computer_use",
                                "Arguments": {
                                    "code": step,
                                    "title": "Verify desktop integration",
                                },
                            },
                        }
                    }
                response = {
                    "candidates": [
                        {
                            "content": {"role": "model", "parts": [part]},
                            "finishReason": "STOP",
                            "index": 0,
                        }
                    ],
                    "usageMetadata": {
                        "promptTokenCount": 120,
                        "candidatesTokenCount": 8,
                        "totalTokenCount": 128,
                    },
                }
                self.reply(response, "streamGenerateContent" in self.path)

            def reply(self, value, stream=False):
                data = json.dumps(value).encode()
                if stream:
                    data = b"data: " + data + b"\n\n"
                self.send_response(200)
                self.send_header(
                    "Content-Type",
                    "text/event-stream" if stream else "application/json",
                )
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    async def execute(self, code):
        self.steps.put(code)
        try:
            result = await asyncio.to_thread(self.results.get, True, 40)
        except queue.Empty:
            raise RuntimeError(
                f"Antigravity returned no result for operation {self.count + 1}, {self.received} received"
            ) from None
        return "\n".join(b["text"] for b in result if b["type"] == "text"), result

    def close(self):
        self.steps.put(None)
        self.server.shutdown()
        self.server.server_close()


async def verify(binary, kit, fixture):
    with TemporaryDirectory(
        prefix="agy-desktop-", dir=kit.parent, ignore_cleanup_errors=True
    ) as tmp:
        base = Path(tmp).resolve()
        workspace = base / "project"
        workspace.mkdir()
        home = base / "profile"
        cfg = home / ".gemini/antigravity-cli"
        cfg.mkdir(parents=True)
        (cfg / "settings.json").write_text(
            json.dumps(
                {
                    "modelProvider": "gemini",
                    "enableTelemetry": False,
                    "trustedWorkspaces": [str(workspace)],
                    "permissions": {"allow": [f"mcp({SERVER}/computer_use)"]},
                }
            ),
            encoding="utf-8",
        )
        gateway = Gateway()
        uv = kit / ("uv.exe" if os.name == "nt" else "uv")
        env = dict(
            os.environ,
            HOME=str(home),
            USERPROFILE=str(home),
            GEMINI_API_KEY="local-fixture",
            GOOGLE_GEMINI_BASE_URL=f"http://127.0.0.1:{gateway.server.server_port}",
            UV_CACHE_DIR=(
                await asyncio.to_thread(
                    subprocess.check_output, [uv, "cache", "dir"], text=True
                )
            ).strip(),
            UV_PYTHON_INSTALL_DIR=(
                await asyncio.to_thread(
                    subprocess.check_output, [uv, "python", "dir"], text=True
                )
            ).strip(),
        )
        plugin = kit / "marketplace/plugins" / NAME
        child = None
        try:
            install = await asyncio.create_subprocess_exec(
                binary,
                "plugin",
                "install",
                os.path.relpath(plugin, workspace),
                cwd=workspace,
                env=env,
            )
            if await install.wait():
                raise RuntimeError("Antigravity plugin installation failed")
            log = base / "turn.json"
            with log.open("wb") as out:
                child = await asyncio.create_subprocess_exec(
                    binary,
                    "-p",
                    "Use openJiuwen Computer Use on the verification window.",
                    "--output-format",
                    "json",
                    "--print-timeout",
                    "140s",
                    cwd=workspace,
                    env=env,
                    stdin=asyncio.subprocess.DEVNULL,
                    stdout=out,
                    stderr=out,
                )
            first, _ = await gateway.execute(
                "marker=42\nprint('directory',isinstance(computer.list_apps(),list))"
            )
            assert "directory True" in first, first[:650]
            second, _ = await gateway.execute("print('retained',marker)")
            assert "retained 42" in second, second[:650]
            if fixture is not None:
                await macos_window(fixture, lambda: nullcontext(gateway))
            elif os.name == "nt":
                await windows_window(lambda: nullcontext(gateway))
            if fixture is not None or os.name == "nt":
                await check_field_write(gateway)
            gateway.steps.put(None)
            if await asyncio.wait_for(child.wait(), 30):
                raise RuntimeError("Antigravity failed to finish the turn")
            output = json.loads(log.read_text(encoding="utf-8"))
            assert output.get("status") == "SUCCESS" and FINAL in output["response"], (
                output.get("status")
            )
            print(
                f"PASS Antigravity model received {gateway.received} installed tool results in one CLI turn."
            )
        except BaseException:
            if child is not None and child.returncode is not None:
                print(
                    "Host status:",
                    log.read_text(encoding="utf-8", errors="replace")[-1000:],
                )
            raise
        finally:
            gateway.close()
            if child is not None and child.returncode is None:
                child.terminate()
                await child.wait()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("kit", type=Path)
    parser.add_argument("--macos-fixture", type=Path)
    args = parser.parse_args()
    asyncio.run(
        asyncio.wait_for(
            verify(args.binary.resolve(), args.kit.resolve(), args.macos_fixture), 190
        )
    )
