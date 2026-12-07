"""Install the portable release in an official host's fresh project without a cloud account."""

import argparse
import json
import os
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

NAME = "openjiuwen-computer-use"


def verify(host, binary, edition):
    plugin = edition / "marketplace" / "plugins" / NAME
    expected = json.loads((edition / "config/mcp.json").read_bytes())["mcpServers"][
        NAME
    ]
    with TemporaryDirectory(prefix="desktop-registration-", dir=edition.parent) as tmp:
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
            validation = run("plugin", "validate", source_path)
            print(validation[:1400], flush=True)
            installed = run("plugin", "install", source_path)
            print(installed[:1400], flush=True)
            listed = run("plugin", "list")
            assert NAME in listed and "MCP" in (installed + validation), listed
            config = root / ".agents" / "plugins" / NAME / "mcp_config.json"
            if config.is_file():
                assert (
                    json.loads(config.read_bytes())["mcpServers"]["desktop"] == expected
                )
        elif host == "kiro":
            installed = run("powers", "install", str(plugin))
            assert NAME in installed, installed
            manifests = [p for p in profile.rglob("POWER.md") if NAME in str(p.parent)]
            configs = [p for p in profile.rglob("*mcp.json") if NAME in str(p.parent)]
            assert manifests and configs, [
                str(p.relative_to(profile)) for p in profile.rglob("*")
            ][:65]
            assert any(
                "computer_use" in p.read_text(encoding="utf-8")
                or NAME in p.read_text(encoding="utf-8")
                for p in configs
            )
        else:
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
            assert NAME in run("mcp", "list")
        print(
            f"PASS {host} registered the portable plugin in an isolated project/profile"
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("host", choices=["antigravity", "kiro", "qoder"])
    parser.add_argument("binary", type=Path)
    parser.add_argument("edition", type=Path)
    args = parser.parse_args()
    verify(args.host, args.binary.resolve(), args.edition.resolve())
