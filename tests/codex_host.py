"""Install the marketplace into a clean Codex profile and call the installed plugin through Codex."""

import argparse
import asyncio
import os
from contextlib import asynccontextmanager, nullcontext
from pathlib import Path
from tempfile import TemporaryDirectory

from macos_window import check as check_window
from stdio import Client
from windows_window import check as check_windows


class ThreadTools(Client):
    def __init__(self, rpc, thread, server):
        self.rpc, self.thread, self.server = rpc, thread, server

    async def request(self, method, params):
        assert method == "tools/call"
        return await self.rpc.request(
            "mcpServer/tool/call",
            {
                "threadId": self.thread,
                "server": self.server,
                "tool": params["name"],
                "arguments": params["arguments"],
            },
        )


async def thread_tools(rpc, directory):
    opened = await rpc.request("thread/start", {"cwd": directory, "ephemeral": True})
    thread = opened["thread"]["id"]
    for _ in range(40):
        status = await rpc.request("mcpServerStatus/list", {"threadId": thread})
        servers = [
            item
            for item in status["data"]
            if item.get("pluginId", "")
            and "openjiuwen-computer-use" in item["pluginId"]
        ]
        if (
            len(servers) == 1
            and {"computer_use", "computer_use_reset"} <= servers[0]["tools"].keys()
        ):
            return ThreadTools(rpc, thread, servers[0]["name"])
        await asyncio.sleep(0.5)
    facts = [
        (s["name"], s.get("pluginId"), s.get("toolsError"), list(s["tools"]))
        for s in status["data"]
    ]
    raise RuntimeError(f"Codex did not register the plugin's tools: {facts}")


@asynccontextmanager
async def app_server(program, env, scratch):
    child = await asyncio.create_subprocess_exec(
        *program,
        "app-server",
        cwd=scratch,
        env=env,
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        limit=32 * 1024 * 1024,
    )
    try:
        rpc = Client(child)
        await rpc.request(
            "initialize",
            {
                "clientInfo": {"name": "plugin-acceptance", "version": "1"},
                "capabilities": {"experimentalApi": True},
            },
        )
        await rpc.send(method="initialized")
        yield rpc
    finally:
        child.stdin.close()
        try:
            await asyncio.wait_for(child.wait(), 12)
        except TimeoutError:
            child.terminate()
            await child.wait()


async def verify(binary, market, bundle, windows):
    with TemporaryDirectory(prefix="codex-desktop-plugin-") as scratch:
        profile = Path(scratch, "profile")
        profile.mkdir()
        env = dict(os.environ, CODEX_HOME=str(profile))
        program = ["node", binary] if Path(binary).suffix == ".js" else [binary]
        for args in (
            ["plugin", "marketplace", "add", market],
            ["plugin", "add", "openjiuwen-computer-use@desktop-plugins"],
        ):
            installing = await asyncio.create_subprocess_exec(
                *program, *args, env=env, cwd=scratch
            )
            if await installing.wait():
                raise RuntimeError(f"Codex installation failed: {args}")
        async with app_server(program, env, scratch) as rpc:
            first = await thread_tools(rpc, scratch)
            second = await thread_tools(rpc, scratch)
            result, _ = await first.execute(
                "marker = 41\nprint('desktop-directory', isinstance(computer.list_apps(), list))"
            )
            assert "desktop-directory True" in result, result
            result, _ = await second.execute("marker = 90\nprint('second', marker)")
            assert "second 90" in result, result
            result, _ = await first.execute("print('first', marker + 1)")
            assert "first 42" in result, result
            if bundle:
                await check_window(bundle, lambda: nullcontext(first))
            if windows:
                await check_windows(lambda: nullcontext(first))
            reset = await first.request(
                "tools/call", {"name": "computer_use_reset", "arguments": {}}
            )
            assert not reset.get("isError"), reset
            result, _ = await second.execute("print('survived', marker)")
            assert "survived 90" in result, result
            print(
                "PASS: installed plugin, Codex app-server, two independent chats, native observation, scoped reset."
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary")
    parser.add_argument("marketplace")
    parser.add_argument("--macos-fixture", type=Path)
    parser.add_argument("--windows-fixture", action="store_true")
    args = parser.parse_args()
    asyncio.run(
        asyncio.wait_for(
            verify(
                args.binary, args.marketplace, args.macos_fixture, args.windows_fixture
            ),
            timeout=180,
        )
    )
