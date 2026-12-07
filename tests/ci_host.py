"""Run the installed native host binary on the CI runner, from a clean host profile."""

import argparse
import os
import subprocess
import sys
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name", choices=("codex", "claude", "copilot", "opencode"))
    parser.add_argument("node_modules", type=Path)
    args = parser.parse_args()
    windows = os.name == "nt"
    arch = "win32-x64" if windows else "darwin-arm64"
    exe = ".exe" if windows else ""
    paths = {
        "codex": f"@openai/codex-{arch}/vendor/*/codex/codex{exe}",
        "claude": f"@anthropic-ai/claude-code-{arch}/claude{exe}",
        "copilot": f"@github/copilot-{arch}/copilot{exe}",
        "opencode": f"opencode-{'windows-x64' if windows else arch}/bin/opencode{exe}",
    }
    options = list(args.node_modules.glob(paths[args.name]))
    if not options and args.name == "codex":
        options = list(args.node_modules.glob(f"@openai/**/codex/codex{exe}"))
    if not options:
        raise RuntimeError(
            f"Could not locate native {args.name} binary in the installed package"
        )
    root = Path(__file__).resolve().parents[1]
    if args.name == "codex":
        command = [sys.executable, root / "tests/codex_host.py"]
    else:
        command = [sys.executable, root / "tests/chat_host.py", args.name]
    command += [options[0].resolve(), root]
    if windows and args.name in ("codex", "claude", "opencode"):
        command.append("--windows-fixture")
    subprocess.run(command, check=True)


if __name__ == "__main__":
    main()
