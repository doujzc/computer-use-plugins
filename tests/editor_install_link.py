"""Import a published installation link using the editor's native confirmation UI."""

import argparse
import html
import json
import os
import plistlib
import re
import signal
import subprocess
import sys
import time
from contextlib import suppress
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


def inspect_trae_chat(control):
    deadline = time.monotonic() + 15
    labels = set()
    while time.monotonic() < deadline:
        labels = desktop_ui.labels(control)
        if "Log in to start" in labels and "and start your first task" in labels:
            print(
                "CHAT NOT RUN: TRAE's first task shows the native 'Log in to start' button."
            )
            return
        time.sleep(0.5)
    raise RuntimeError(
        f"Check this fresh native chat before counting a conversation: {sorted(labels)[:60]}"
    )


def stop_editor(process):
    if process.poll() is not None:
        return
    if sys.platform == "darwin":
        # Only this disposable editor and its children share this group.
        with suppress(ProcessLookupError):
            os.killpg(process.pid, signal.SIGTERM)
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            with suppress(ProcessLookupError):
                os.killpg(process.pid, signal.SIGKILL)
    else:
        subprocess.run(
            ["taskkill", "/PID", str(process.pid), "/T", "/F"],
            check=False,
            stdout=subprocess.DEVNULL,
        )
    process.wait(timeout=15)


def verify(editor, binary, config, inspect_chat=False):
    mac = sys.platform == "darwin" and editor == "cursor"
    if os.environ.get("RUNNER_ENVIRONMENT") != "github-hosted" or not (
        mac or os.name == "nt"
    ):
        raise RuntimeError(
            "The editor may write the user's MCP configuration. Run on a disposable hosted desktop."
        )
    link, expected = installation_link(editor, config)
    with TemporaryDirectory(prefix="editor-install-") as tmp:
        root = Path(tmp)
        profile = root / "profile"
        workspace = root / "workspace"
        workspace.mkdir()
        sources = [profile / "User/mcp.json"]
        if editor == "cursor":
            sources.extend(
                [Path.home() / ".cursor/mcp.json", workspace / ".cursor/mcp.json"]
            )
        if mac:
            info = plistlib.loads((binary / "Contents/Info.plist").read_bytes())
            product = json.loads(
                (binary / "Contents/Resources/app/product.json").read_bytes()
            )
            executable = binary / "Contents/MacOS" / info["CFBundleExecutable"]
            sources.append(Path.home() / product["dataFolderName"] / "mcp.json")
            print(
                "Signed editor:",
                binary.name,
                info["CFBundleShortVersionString"],
                product["urlProtocol"],
                flush=True,
            )
        else:
            executable = binary
        flags = [
            str(executable),
            f"--user-data-dir={profile}",
            f"--extensions-dir={root / 'extensions'}",
            "--force-renderer-accessibility",
        ]
        startup_log = root / "startup.log"
        with startup_log.open("wb") as output:
            process = subprocess.Popen(
                [*flags, "--new-window", str(workspace)],
                cwd=workspace,
                stdout=output,
                stderr=output,
                start_new_session=mac,
            )
        try:
            control = desktop_ui.command(root, process.pid)
            deadline = time.monotonic() + 115
            next_link = 0
            labels = set()
            confirmed = False
            while time.monotonic() < deadline:
                if process.poll() is not None:
                    raise RuntimeError(
                        f"{editor} exited with {process.returncode}: {startup_log.read_text(errors='replace')[-1000:]}"
                    )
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
                            if inspect_chat:
                                inspect_trae_chat(control)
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
                if (
                    not confirmed
                    and (mac or len(labels) > 2)
                    and time.monotonic() >= next_link
                ):
                    subprocess.run(
                        ["open", "-a", binary, link]
                        if mac
                        else [*flags, "--open-url", link],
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
            stop_editor(process)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("host", choices=("cursor", "trae"))
    parser.add_argument("binary", type=Path)
    parser.add_argument("config", type=Path)
    parser.add_argument("--inspect-chat", action="store_true")
    args = parser.parse_args()
    verify(args.host, args.binary.resolve(), args.config.resolve(), args.inspect_chat)
