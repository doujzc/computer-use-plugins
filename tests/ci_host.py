"""Run the installed native host binary on the CI runner, from a clean host profile."""

import argparse
import errno
import os
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from contextlib import contextmanager
from pathlib import Path


@contextmanager
def installed_kit_directory():
    directory = Path(tempfile.mkdtemp(prefix="desktop-kit-"))
    try:
        yield directory
    finally:
        deadline = time.monotonic() + 25
        while True:
            try:
                shutil.rmtree(directory)
                break
            except OSError as error:
                # Windows can still hold the executable while a host's last
                # stdio child is responding to EOF after the host exits.
                if (
                    os.name != "nt"
                    or error.errno not in (errno.EACCES, errno.EBUSY, errno.ENOTEMPTY)
                    or time.monotonic() >= deadline
                ):
                    raise
                time.sleep(0.5)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "name",
        choices=(
            "codex",
            "claude",
            "copilot",
            "opencode",
            "kimi",
            "qwen",
            "cline",
            "cursor",
            "junie",
            "hermes",
            "vscode",
            "openclaw",
            "workswarm",
            "workbuddy",
            "opencode-desktop",
            "kimi-desktop",
        ),
    )
    parser.add_argument("node_modules", type=Path, nargs="?")
    parser.add_argument("--binary", type=Path)
    args = parser.parse_args()
    windows = os.name == "nt"
    arch = "win32-x64" if windows else "darwin-arm64"
    exe = ".exe" if windows else ""
    paths = {
        "qwen": "@qwen-code/qwen-code/cli-entry.js",
        "kimi": "@moonshot-ai/kimi-code/dist/main.mjs",
        "codex": "@openai/codex/bin/codex.js",
        "claude": f"@anthropic-ai/claude-code-{arch}/claude{exe}",
        "copilot": f"@github/copilot-{arch}/copilot{exe}",
        "opencode": f"opencode-{'windows-x64' if windows else arch}/bin/opencode{exe}",
    }
    options = (
        [args.binary] if args.binary else list(args.node_modules.glob(paths[args.name]))
    )
    if not options:
        raise RuntimeError(
            f"Could not locate native {args.name} binary in the installed package"
        )
    root = Path(__file__).resolve().parents[1]
    if args.name == "cursor":
        command = [sys.executable, root / "tests/cursor_registration.py"]
    elif args.name == "codex":
        command = [sys.executable, root / "tests/codex_host.py"]
    elif args.name == "openclaw":
        command = [sys.executable, root / "tests/openclaw_host.py"]
    elif args.name == "vscode":
        command = [sys.executable, root / "tests/vscode_host.py"]
    elif args.name == "workswarm":
        command = [sys.executable, root / "tests/workswarm_conversation.py"]
    elif args.name == "kimi-desktop":
        command = [sys.executable, root / "tests/kimi_desktop.py"]
    elif args.name == "opencode-desktop":
        command = [sys.executable, root / "tests/opencode_desktop.py"]
    else:
        command = [sys.executable, root / "tests/chat_host.py", args.name]
    sys.path.insert(0, str(root / "packaging"))
    from build import portable

    with installed_kit_directory() as directory:
        source = directory / "unpacked"
        archive = portable(directory, directory, windows)
        with zipfile.ZipFile(archive) as bundle:
            bundle.extractall(source)
        launcher = source / ("uv.exe" if windows else "uv")
        if not windows:
            launcher.chmod(0o755)
        subprocess.run(
            [
                launcher,
                "run",
                "--no-config",
                "--no-project",
                "--script",
                source / "install.py",
                "--prefix",
                directory / "installed kit",
            ],
            check=True,
        )
        (edition,) = (directory / "installed kit").iterdir()
        if args.name == "cursor":
            config = edition / "config" / "mcp.json"
        elif args.name == "vscode":
            config = edition / "config" / "vscode.json"
        elif args.name == "openclaw":
            config = edition / "config" / "openclaw-node.json"
        elif args.name == "workswarm":
            config = edition / "config" / "jiuwenswarm.yaml"
        elif args.name == "kimi-desktop":
            config = edition / "config" / "mcp.json"
        elif args.name == "opencode-desktop":
            config = edition / "config" / "opencode.json"
            os.environ["UV_CACHE_DIR"] = subprocess.check_output(
                [launcher, "cache", "dir"], text=True
            ).strip()
        else:
            config = edition / "marketplace"
        command += [options[0].resolve(), config]
        if (
            args.name == "cursor"
            and os.environ.get("RUNNER_ENVIRONMENT") == "github-hosted"
        ):
            command.append("--check-admission")
        if windows and args.name != "cursor":
            command.append("--windows-fixture")
        subprocess.run(command, check=True)


if __name__ == "__main__":
    main()
