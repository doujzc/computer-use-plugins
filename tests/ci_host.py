"""Run the installed native host binary on the CI runner, from a clean host profile."""

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "name", choices=("codex", "claude", "copilot", "opencode", "kimi")
    )
    parser.add_argument("node_modules", type=Path)
    args = parser.parse_args()
    windows = os.name == "nt"
    arch = "win32-x64" if windows else "darwin-arm64"
    exe = ".exe" if windows else ""
    paths = {
        "kimi": "@moonshot-ai/kimi-code/dist/main.mjs",
        "codex": "@openai/codex/bin/codex.js",
        "claude": f"@anthropic-ai/claude-code-{arch}/claude{exe}",
        "copilot": f"@github/copilot-{arch}/copilot{exe}",
        "opencode": f"opencode-{'windows-x64' if windows else arch}/bin/opencode{exe}",
    }
    options = list(args.node_modules.glob(paths[args.name]))
    if not options:
        raise RuntimeError(
            f"Could not locate native {args.name} binary in the installed package"
        )
    root = Path(__file__).resolve().parents[1]
    if args.name == "codex":
        command = [sys.executable, root / "tests/codex_host.py"]
    else:
        command = [sys.executable, root / "tests/chat_host.py", args.name]
    from importlib.util import module_from_spec, spec_from_file_location

    spec = spec_from_file_location("host_configs", root / "hosts" / "configs.py")
    configs = module_from_spec(spec)
    spec.loader.exec_module(configs)
    with tempfile.TemporaryDirectory(prefix="desktop-kit-") as tmp:
        kit = Path(tmp)
        for folder in (".agents", ".claude-plugin", ".cursor-plugin", "plugins"):
            shutil.copytree(root / folder, kit / folder)
        uv = shutil.which("uv")
        script = root / "runtime/desktop.py"
        subprocess.run(
            [uv, "run", "--no-config", "--no-project", "--script", script, "--help"],
            stdout=subprocess.DEVNULL,
            check=True,
        )
        configs.configure_marketplace(
            kit, configs.render(kit / "config", uv, str(script)), Path(uv)
        )
        command += [options[0].resolve(), kit]
        if windows:
            command.append("--windows-fixture")
        subprocess.run(command, check=True)


if __name__ == "__main__":
    main()
