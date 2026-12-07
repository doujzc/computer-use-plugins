"""Upgrade and roll back the installed plugin in the same native Codex profile."""

import argparse
import asyncio
import json
import os
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from codex_host import app_server, thread_tools
from field_write import check as check_field_write

PLUGIN = "openjiuwen-computer-use"
INSTALL_ID = PLUGIN + "@desktop-plugins"


async def verify(binary, previous, current):
    program = ["node", str(binary)] if binary.suffix == ".js" else [str(binary)]
    with TemporaryDirectory(prefix="codex-switch-", ignore_cleanup_errors=True) as root:
        profile = Path(root) / "profile"
        profile.mkdir()
        env = dict(os.environ, CODEX_HOME=str(profile))
        for index, edition in enumerate((previous, current, previous)):
            commands = []
            if index:
                commands.extend(
                    [
                        ["remove", INSTALL_ID],
                        ["marketplace", "remove", "desktop-plugins"],
                    ]
                )
            commands.extend(
                [
                    ["marketplace", "add", str(edition / "marketplace")],
                    ["add", INSTALL_ID],
                ]
            )
            for args in commands:
                await asyncio.to_thread(
                    subprocess.run,
                    [*program, "plugin", *args],
                    cwd=root,
                    env=env,
                    timeout=60,
                    check=True,
                )
            manifests = [
                p
                for p in (profile / "plugins/cache").rglob(".mcp.json")
                if PLUGIN in p.parts
            ]
            assert len(manifests) == 1, manifests
            cached = json.loads(manifests[0].read_bytes())["mcpServers"][PLUGIN]
            expected = json.loads((edition / "config/mcp.json").read_bytes())[
                "mcpServers"
            ][PLUGIN]
            assert cached == expected and Path(cached["args"][-1]).parent == edition, (
                cached
            )
            async with app_server(program, env, root) as rpc:
                await check_field_write(await thread_tools(rpc, root))
            print(
                f"PASS Codex selected {edition.name} and wrote once in the original profile.",
                flush=True,
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument(
        "previous", type=Path, help="previously installed kit directory"
    )
    parser.add_argument("current", type=Path, help="currently released kit directory")
    args = parser.parse_args()
    asyncio.run(
        asyncio.wait_for(
            verify(
                args.binary.resolve(), args.previous.resolve(), args.current.resolve()
            ),
            300,
        )
    )
