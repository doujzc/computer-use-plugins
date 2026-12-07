"""Run the MCP server declared by a published Claude Desktop extension."""

import argparse
import asyncio
import json
import zipfile
from functools import partial
from pathlib import Path

from ci_host import installed_kit_directory
from macos_window import check as macos_window
from stdio import check as check_protocol
from stdio import connect
from windows_window import check as windows_window


async def verify(bundle, fixture):
    with installed_kit_directory() as root:
        extension = root / "Claude Desktop extension"
        with zipfile.ZipFile(bundle) as archive:
            archive.extractall(extension)
        manifest = json.loads((extension / "manifest.json").read_bytes())
        server = manifest["server"]
        config = server["mcp_config"]
        assert server["type"] == config["command"] == "uv"
        assert (extension / server["entry_point"]).is_file()
        command = [
            config["command"],
            *(a.replace("${__dirname}", str(extension)) for a in config["args"]),
        ]
        print(
            f"Checking the published MCPB {manifest['version']} with its declared uv command.",
            flush=True,
        )
        await check_protocol(command)
        connection = partial(connect, command)
        if fixture:
            await macos_window(fixture, connection)
        else:
            await windows_window(connection)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path)
    platform = parser.add_mutually_exclusive_group(required=True)
    platform.add_argument("--macos-fixture", type=Path)
    platform.add_argument("--windows-fixture", action="store_true")
    args = parser.parse_args()
    asyncio.run(asyncio.wait_for(verify(args.bundle, args.macos_fixture), timeout=300))
