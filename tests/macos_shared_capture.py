"""Capture successive test windows on one Mac through two independent release MCP processes."""

import argparse
import asyncio
import json
from contextlib import nullcontext
from pathlib import Path

from macos_window import check as check_window
from stdio import connect


async def check(fixture, config, release_previous):
    server = json.loads(config.read_bytes())["mcpServers"]["openjiuwen-computer-use"]
    command = [server["command"], *server["args"]]
    async with connect(command) as first, connect(command) as second:
        for client in (first, second):
            text, _ = await client.execute(
                "print(isinstance(computer.list_apps(), list))"
            )
            assert "True" in text, text
        print("First connection (no UI capability)", flush=True)
        await check_window(fixture, lambda: nullcontext(first))
        if release_previous:
            result = await first.request(
                "tools/call", {"name": "computer_use_reset", "arguments": {}}
            )
            assert not result.get("isError"), result
        print(
            f"Second connection, previous session released={release_previous}",
            flush=True,
        )
        await check_window(fixture, lambda: nullcontext(second))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "fixture", type=Path, help="The upstream WindowContentProbe.app"
    )
    parser.add_argument("config", type=Path, help="The installed kit's config/mcp.json")
    parser.add_argument("--release-previous-session", action="store_true")
    args = parser.parse_args()
    asyncio.run(
        asyncio.wait_for(
            check(args.fixture, args.config, args.release_previous_session), 180
        )
    )
