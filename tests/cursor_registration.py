"""Check whether Cursor CLI can discover both tools from the user's installed MCP configuration."""

import argparse
import json
import os
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from host_admission import check_login_required


def verify(binary, config, check_admission=False):
    command = (
        ["powershell.exe", "-NoProfile", "-File", str(binary)]
        if binary.suffix == ".ps1"
        else [str(binary)]
    )
    with TemporaryDirectory(prefix="cursor-plugin-") as tmp:
        root = Path(tmp)
        profile = root / "profile"
        profile.mkdir()
        project_config = root / ".cursor"
        project_config.mkdir()
        (project_config / "mcp.json").write_bytes(config.read_bytes())
        env = dict(os.environ, CURSOR_CONFIG_DIR=str(profile))
        env.pop("CURSOR_API_KEY", None)
        for args in (
            ["--version"],
            ["mcp", "--help"],
            ["mcp", "enable", "openjiuwen-computer-use"],
            ["mcp", "list"],
            ["mcp", "list-tools", "openjiuwen-computer-use"],
        ):
            proc = subprocess.run(
                [*command, *args],
                check=False,
                cwd=root,
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=115,
            )
            print(proc.stdout[:3200], flush=True)
            if proc.returncode:
                raise RuntimeError(
                    f"Cursor {' '.join(args)} exited with status {proc.returncode}"
                )
        assert (
            "computer_use_reset" in proc.stdout
            and "computer_use" in proc.stdout.replace("computer_use_reset", "")
        ), proc.stdout[:500]
        assert (
            "openjiuwen-computer-use" in json.loads(config.read_bytes())["mcpServers"]
        )
        print("PASS Cursor CLI discovered the installed server and its two local tools")
        if check_admission:
            check_login_required("cursor", command, root, env)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("config", type=Path)
    parser.add_argument("--check-admission", action="store_true")
    args = parser.parse_args()
    verify(args.binary.resolve(), args.config, args.check_admission)
