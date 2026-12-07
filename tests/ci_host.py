"""Run the installed native host binary on the CI runner, from a clean host profile."""

import argparse
import os
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path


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
    else:
        command = [sys.executable, root / "tests/chat_host.py", args.name]
    sys.path.insert(0, str(root / "packaging"))
    from build import portable

    with tempfile.TemporaryDirectory(prefix="desktop-kit-") as tmp:
        directory = Path(tmp)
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
        else:
            config = edition / "marketplace"
        command += [options[0].resolve(), config]
        if windows and args.name != "cursor":
            command.append("--windows-fixture")
        subprocess.run(command, check=True)


if __name__ == "__main__":
    main()
