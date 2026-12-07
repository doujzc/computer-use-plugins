"""Import a published installation link using the official Cursor or TRAE Windows UI."""

import argparse
import html
import json
import os
import re
import subprocess
import time
from pathlib import Path
from tempfile import TemporaryDirectory

import desktop_ui

NAME = "openjiuwen-computer-use"


def installation_link(editor, config):
    scheme = "trae-cn" if editor == "trae" else "cursor"
    link = html.unescape(
        re.search(
            rf'href="({scheme}:[^"]+)"',
            (config / "install.html").read_text(encoding="utf-8"),
        )[1]
    )
    expected = json.loads((config / "mcp.json").read_bytes())["mcpServers"][NAME]
    return link, expected


def verify(editor, binary, config):
    if os.environ.get("RUNNER_ENVIRONMENT") != "github-hosted" or os.name != "nt":
        raise RuntimeError(
            "The editor may write the user MCP configuration. Run on a disposable hosted Windows user."
        )
    link, expected = installation_link(editor, config)
    with TemporaryDirectory(prefix="editor-install-") as tmp:
        root = Path(tmp)
        profile = root / "profile"
        workspace = root / "workspace"
        workspace.mkdir()
        flags = [
            str(binary),
            f"--user-data-dir={profile}",
            f"--extensions-dir={root / 'extensions'}",
            "--force-renderer-accessibility",
        ]
        process = subprocess.Popen(
            [*flags, "--new-window", str(workspace)],
            cwd=workspace,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        control = desktop_ui.command(root, process.pid)
        sources = [profile / "User/mcp.json"]
        if editor == "cursor":
            sources.extend(
                [Path.home() / ".cursor/mcp.json", workspace / ".cursor/mcp.json"]
            )
        try:
            deadline = time.monotonic() + 115
            next_link = 0
            labels = set()
            confirmed = False
            while time.monotonic() < deadline:
                for source in sources:
                    if source.is_file():
                        saved = json.loads(source.read_bytes())
                        entry = saved.get("mcpServers", saved.get("servers", {})).get(
                            NAME
                        )
                        if entry:
                            assert (
                                entry["command"] == expected["command"]
                                and entry["args"] == expected["args"]
                            ), entry
                            print(
                                f"PASS {editor} wrote the release command and all {len(expected['args'])} arguments to {source.name} from its desktop installation link."
                            )
                            return
                labels = desktop_ui.labels(control)
                if not confirmed and any(NAME in label for label in labels):
                    button = next(
                        (
                            b
                            for b in (
                                "确认",
                                "Install",
                                "Install Server",
                                "Install MCP Server",
                                "添加",
                                "安装",
                                "Confirm",
                                "Add Server",
                            )
                            if b in labels
                        ),
                        None,
                    )
                    if button:
                        desktop_ui.action(control, button)
                        confirmed = True
                elif skip := next(
                    (
                        b
                        for b in ("跳过", "Skip", "Skip for now", "Skip for Now")
                        if b in labels
                    ),
                    None,
                ):
                    desktop_ui.action(control, skip)
                if not confirmed and len(labels) > 2 and time.monotonic() >= next_link:
                    subprocess.run(
                        [*flags, "--open-url", link],
                        check=True,
                        timeout=15,
                        cwd=workspace,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                    )
                    next_link = time.monotonic() + 22
                time.sleep(0.6)
            raise RuntimeError(
                f"{editor} did not persist the service. Visible labels: {sorted(labels)[:65]}"
            )
        finally:
            if process.poll() is None:
                subprocess.run(
                    ["taskkill", "/PID", str(process.pid), "/T", "/F"],
                    check=False,
                    stdout=subprocess.DEVNULL,
                )
                process.wait(timeout=15)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("host", choices=("cursor", "trae"))
    parser.add_argument("binary", type=Path)
    parser.add_argument("config", type=Path)
    args = parser.parse_args()
    verify(args.host, args.binary.resolve(), args.config.resolve())
