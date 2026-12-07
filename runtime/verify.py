"""Exercise the installed driver and a persistent stdio MCP session."""

import argparse
import asyncio
import json
import os
import sys
import sysconfig
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from computer_use.interaction.read.accessibility import _ax_read
from computer_use.paths import installed_backend_unavailable_reason, native_driver
from computer_use.protocol.session import NATIVE_PROTOCOL_VERSION, decode_hello


async def handshake(command):
    process = await asyncio.create_subprocess_exec(
        command, stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
    )
    try:
        request = {"version": NATIVE_PROTOCOL_VERSION, "id": 0, "method": "hello",
                   "params": {"globalInputAllowed": False}}
        process.stdin.write((json.dumps(request) + "\n").encode())
        await process.stdin.drain()
        reply = await asyncio.wait_for(process.stdout.readline(), timeout=20)
        hello = decode_hello(json.loads(reply), False)
        expected = "macos" if sys.platform == "darwin" else "windows"
        if hello["platform"] != expected:
            raise ValueError(f"unexpected native platform: {hello['platform']}")
        print(f"Native handshake: {expected}, protocol {NATIVE_PROTOCOL_VERSION}", flush=True)
    finally:
        process.stdin.close()
        try:
            await asyncio.wait_for(process.wait(), timeout=5)
        except TimeoutError:
            process.kill()
            await process.wait()


async def verify(parent_root):
    reason = installed_backend_unavailable_reason()
    if reason:
        raise RuntimeError(f"native SDK unavailable: {reason}")
    driver = Path(native_driver()["command"])
    if parent_root and driver != parent_root / "os_adapter/macos/.build/parent/computer-use-driver":
        raise ValueError(f"expected the plugin-owned parent driver, got {driver}")
    if not Path(_ax_read.__file__).is_file():
        raise ValueError("missing Rust extension")
    await handshake(driver)
    parameters = StdioServerParameters(
        command=str(Path(sysconfig.get_path("scripts")) / ("computer-use-mcp.exe" if os.name == "nt" else "computer-use-mcp")),
        args=["--no-allow-global-input"],
        env={k: os.environ[k] for k in ("PYTHONPATH", "COMPUTER_USE_MACOS_DRIVER") if parent_root and k in os.environ},
    )
    async with stdio_client(parameters) as (reader, writer), ClientSession(reader, writer) as session:
        await session.initialize()
        tools = {tool.name for tool in (await session.list_tools()).tools}
        if not {"computer_use", "computer_use_reset"} <= tools:
            raise ValueError(f"missing MCP tools: {tools}")
        for code, expected in [
            ("probe = 6 * 7\nprint(probe)", "42"),
            ("print('shared-sdk-' + str(probe))", "shared-sdk-42"),
        ]:
            result = await session.call_tool("computer_use", {"title": "Verify SDK", "code": code})
            body = "\n".join(item.text for item in result.content if item.type == "text")
            if result.isError or expected not in body:
                raise RuntimeError(f"MCP execution failed: {body}")
        result = await session.call_tool("computer_use_reset", {})
        if result.isError:
            raise RuntimeError("MCP reset failed")
    print("Installed MCP: initialize, tools/list, two calls with shared state, reset", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--parent-root", type=Path)
    args = parser.parse_args()
    asyncio.run(asyncio.wait_for(verify(args.parent_root), timeout=120))
