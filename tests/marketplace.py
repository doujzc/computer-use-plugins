"""Verify the command bound by an installed Agent Plugins host after it copies a plugin."""

import json
import os
import shutil
import tempfile
from pathlib import Path
from sys import path

ROOT = Path(__file__).resolve().parents[1]
path.insert(0, str(ROOT / "hosts"))
from configs import NAME, configure_marketplace, render


def check():
    with tempfile.TemporaryDirectory() as directory:
        base = Path(directory)
        market = base / "kit" / "marketplace"
        shutil.copytree(ROOT / "plugins", market / "plugins")
        installed = base / "runtime with spaces"
        installed.mkdir()
        uv = installed / ("uv.exe" if os.name == "nt" else "uv")
        uv.write_bytes(b"contained launcher fixture")
        script = installed / "desktop.py"
        wrapped = render(installed / "config", str(uv), str(script))
        web = json.loads((installed / "config/workbuddy-web.json").read_bytes())[
            "mcpServers"
        ][NAME]
        standard = wrapped["mcpServers"][NAME]
        swarm = json.loads((installed / "config/workswarm.json").read_bytes())[
            "mcpServers"
        ][NAME]
        assert swarm == {
            "type": "stdio",
            "command": str(uv),
            "args": [*standard["args"], "local-image-reader", "read_file"],
        }
        gateway = (installed / "config/jiuwenswarm.yaml").read_text(encoding="utf-8")
        assert json.loads(gateway.split("      args: ", 1)[1]) == swarm["args"]
        assert web["command"] == standard["command"] and web["args"] == [
            *standard["args"],
            "mcp-app-view",
        ]
        cline = json.loads((installed / "config/cline.json").read_bytes())[
            "mcpServers"
        ][NAME]
        assert Path(cline["cwd"]) == installed
        assert (installed / cline["command"]).resolve() == uv.resolve()
        assert cline["args"] == [
            "run",
            "--no-config",
            "--no-project",
            "--script",
            "desktop.py",
            "local-image-reader",
            "read_files",
        ]
        configure_marketplace(market, wrapped, uv)
        cached = base / "host cache" / NAME
        shutil.copytree(market / "plugins" / NAME, cached)
        stdio = json.loads((cached / "mcp.json").read_bytes())["mcpServers"][NAME]
        assert stdio["command"].startswith("./")
        assert (cached / stdio["command"]).resolve().is_relative_to(cached.resolve())
        assert (cached / stdio["command"]).read_bytes() == uv.read_bytes()
        assert stdio["args"][-1] == str(script)
        assert json.loads((cached / ".mcp.json").read_bytes()) == wrapped
        for kind in ("codex", "claude", "cursor"):
            manifest = json.loads(
                (cached / f".{kind}-plugin" / "plugin.json").read_bytes()
            )
            assert (cached / manifest["mcpServers"]).is_file()


if __name__ == "__main__":
    check()
    print("PASS: installed plugin still resolves its executable from the host cache.")
