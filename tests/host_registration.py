"""Install the portable release in an official host's fresh project without a cloud account."""

import argparse
import asyncio
import json
import os
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from host_admission import check_login_required
from stdio import check as check_stdio

NAME = "openjiuwen-computer-use"
MARKET_URL = "https://github.com/doujzc/computer-use-plugins.git"


def qoder_plugins(run, plugin):
    def listing():
        return json.loads(run("plugins", "list", "--json"))

    for source in ("local", "desktop-plugins"):
        identifier = f"{NAME}@{source}"
        if source == "local":
            assert "mcp-servers (1)" in run("plugins", "validate", str(plugin))
            install = str(plugin)
            original = plugin
        else:
            run("plugins", "marketplace", "add", MARKET_URL, "--scope", "project")
            (market,) = json.loads(run("plugins", "marketplace", "list", "--json"))
            assert market["name"] == source and market["source"]["url"] == MARKET_URL, (
                market
            )
            repo = Path(market["installLocation"])
            revision = subprocess.check_output(
                ["git", "-C", str(repo), "rev-parse", "HEAD"], text=True
            ).strip()
            print("Qoder Git marketplace commit:", revision, flush=True)
            install = identifier
            original = repo / "plugins" / NAME
        run("plugins", "install", install, "--scope", "project")
        (entry,) = listing()
        assert (entry["id"], entry["scope"], entry["enabled"]) == (
            identifier,
            "project",
            True,
        ), entry
        assert entry["resources"]["mcpServers"] == [{"name": NAME, "type": "stdio"}], (
            entry
        )
        manifest = json.loads((original / ".claude-plugin/plugin.json").read_bytes())
        assert entry["version"] == manifest["version"]
        cached = json.loads((Path(entry["installPath"]) / ".mcp.json").read_bytes())
        assert cached == json.loads((original / ".mcp.json").read_bytes())
        server = cached["mcpServers"][NAME]
        asyncio.run(
            asyncio.wait_for(
                check_stdio([server["command"], *server["args"]]), timeout=150
            )
        )
        for action, enabled in (("disable", False), ("enable", True)):
            run("plugins", action, identifier, "--scope", "project")
            (updated,) = listing()
            assert updated["id"] == identifier and updated["enabled"] is enabled
        run("plugins", "uninstall", identifier, "--scope", "project")
        assert not listing()
        print(
            f"PASS Qoder {identifier} {entry['version']}: installed, cached stdio checked independently, disabled, enabled and removed.",
            flush=True,
        )


def verify(host, binary, edition, check_admission=False):
    plugin = edition / "marketplace" / "plugins" / NAME
    expected = json.loads((edition / "config/mcp.json").read_bytes())["mcpServers"][
        NAME
    ]
    with TemporaryDirectory(
        prefix="desktop-registration-", dir=None if host == "qoder" else edition.parent
    ) as tmp:
        root = Path(tmp)
        profile = root / "profile"
        profile.mkdir()
        env = dict(os.environ, KIRO_HOME=str(profile), QODER_CONFIG_DIR=str(profile))
        command = ["node", str(binary)] if binary.suffix == ".cjs" else [str(binary)]

        def run(*args):
            result = subprocess.run(
                [*command, *args],
                check=False,
                cwd=root,
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=80,
            )
            if result.returncode:
                raise RuntimeError(
                    f"{host} {args[0]} exited {result.returncode}: {result.stdout[:900]}"
                )
            return result.stdout

        if host == "antigravity":
            source_path = os.path.relpath(plugin, root)
            run("plugin", "validate", source_path)
            run("plugin", "install", source_path)
            entries = json.loads(run("plugin", "list", "--json"))
            (entry,) = [item for item in entries if item["name"] == NAME]
            assert entry["enabled"] and entry["mcpServers"] == ["desktop"], entry
            registered = Path(entry["path"]) / "mcp_config.json"
            assert (
                json.loads(registered.read_bytes())["mcpServers"]["desktop"] == expected
            )
        elif host == "kiro":
            installed = run("powers", "install", str(plugin))
            assert NAME in installed, installed
            managed = profile / "powers/installed" / NAME
            assert json.loads((managed / "plugin.json").read_bytes())["name"] == NAME
            assert (managed / "mcp.json").read_bytes() == (
                plugin / "mcp.json"
            ).read_bytes()
            assert NAME in (profile / "powers/installed.json").read_text(
                encoding="utf-8"
            )
        else:
            qoder_plugins(run, plugin)
            run(
                "mcp",
                "add",
                "--scope",
                "project",
                NAME,
                "--",
                expected["command"],
                *expected["args"],
            )
            actual = json.loads((root / ".mcp.json").read_bytes())["mcpServers"][NAME]
            assert (actual["command"], actual["args"]) == (
                expected["command"],
                expected["args"],
            )
            effective = json.loads(
                run("mcp", "get", NAME, "--scope", "project", "--json")
            )
            assert effective[NAME] == actual, effective
        print(
            f"PASS {host} registered the portable plugin in an isolated project/profile"
        )
        if check_admission and host in {"qoder", "kiro"}:
            check_login_required(host, command, root, env)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("host", choices=["antigravity", "kiro", "qoder"])
    parser.add_argument("binary", type=Path)
    parser.add_argument("edition", type=Path)
    parser.add_argument("--check-admission", action="store_true")
    args = parser.parse_args()
    verify(
        args.host, args.binary.resolve(), args.edition.resolve(), args.check_admission
    )
