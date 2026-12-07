"""Exercise the same launcher command a desktop host installs, using MCP on stdio."""

import argparse
import asyncio
import json
from contextlib import asynccontextmanager


class Client:
    def __init__(self, child):
        self.child = child
        self.sequence = 0

    async def send(self, **fields):
        data = json.dumps({"jsonrpc": "2.0", **fields}).encode() + b"\n"
        self.child.stdin.write(data)
        await self.child.stdin.drain()

    async def request(self, method, params=None):
        self.sequence += 1
        identifier = self.sequence
        await self.send(id=identifier, method=method, params=params or {})
        while line := await self.child.stdout.readline():
            message = json.loads(line)
            if "method" in message:
                if message.get("method") == "ping" and "id" in message:
                    await self.send(id=message["id"], result={})
                continue
            if message.get("id") == identifier:
                if "error" in message:
                    raise RuntimeError(f"{method}: {message['error']}")
                return message["result"]
        raise RuntimeError(f"Server exited before replying to {method}")

    async def execute(self, code):
        reply = await self.request(
            "tools/call",
            {
                "name": "computer_use",
                "arguments": {"title": "Verify desktop plugin", "code": code},
            },
        )
        text = "\n".join(
            block["text"] for block in reply["content"] if block["type"] == "text"
        )
        if reply.get("isError"):
            raise RuntimeError(text)
        return text, reply["content"]


@asynccontextmanager
async def connect(command, preview=False):
    child = await asyncio.create_subprocess_exec(
        *command,
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        limit=32 * 1024 * 1024,
    )
    try:
        client = Client(child)
        capabilities = (
            {
                "extensions": {
                    "io.modelcontextprotocol/ui": {
                        "mimeTypes": ["text/html;profile=mcp-app"],
                    }
                }
            }
            if preview
            else {}
        )
        await client.request(
            "initialize",
            {
                "protocolVersion": "2025-11-25",
                "capabilities": capabilities,
                "clientInfo": {"name": "openjiuwen-plugin-acceptance", "version": "1"},
            },
        )
        await client.send(method="notifications/initialized")
        yield client
    finally:
        child.stdin.close()
        try:
            await asyncio.wait_for(child.wait(), timeout=12)
        except TimeoutError:
            child.kill()
            await child.wait()
            raise RuntimeError("Server failed to exit after its host disconnected")


async def check(command):
    async with connect(command) as first, connect(command, preview=True) as second:
        for client, preview in ((first, False), (second, True)):
            tools = {
                t["name"]: t for t in (await client.request("tools/list"))["tools"]
            }
            assert {"computer_use", "computer_use_reset"} <= tools.keys()
            uri = (
                tools["computer_use"].get("_meta", {}).get("ui", {}).get("resourceUri")
            )
            assert bool(uri) == preview, f"unexpected MCP Apps negotiation: {uri}"
            if uri:
                resource = (await client.request("resources/read", {"uri": uri}))[
                    "contents"
                ][0]
                assert resource["mimeType"] == "text/html;profile=mcp-app"
                assert (
                    "availableDisplayModes" in resource["text"]
                    and "pip" in resource["text"]
                )
        marker, _ = await first.execute(
            "token = 41\nprint('native-directory', isinstance(computer.list_apps(), list))"
        )
        assert "native-directory True" in marker, marker
        marker, _ = await second.execute("token = 90\nprint('second', token)")
        assert "second 90" in marker, marker
        marker, _ = await first.execute("print('first', token + 1)")
        assert "first 42" in marker, marker
        reset = await first.request(
            "tools/call", {"name": "computer_use_reset", "arguments": {}}
        )
        assert not reset.get("isError"), reset
        marker, _ = await first.execute("print('reset', 'token' in globals())")
        assert "reset False" in marker, marker
        marker, _ = await second.execute("print('survived', token)")
        assert "survived 90" in marker, marker
    print(
        "PASS: native enumeration, two stdio sessions, variable reuse, scoped reset, MCP Apps negotiation and resource."
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", nargs="+")
    asyncio.run(asyncio.wait_for(check(parser.parse_args().command), timeout=240))
