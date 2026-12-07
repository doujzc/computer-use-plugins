# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = []
# ///
"""Install the portable desktop runtime and prepare host-specific configuration files."""

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
import webbrowser
from pathlib import Path

from configs import configure_marketplace, render

EDITION = "0.1.5"


def install(base):
    source = Path(__file__).resolve().parent
    target = base / EDITION
    uv = "uv.exe" if sys.platform == "win32" else "uv"
    base.mkdir(parents=True, exist_ok=True)
    if not target.exists():
        with tempfile.TemporaryDirectory(prefix=".install-", dir=base) as stage:
            content = Path(stage) / "desktop"
            content.mkdir()
            for name in (
                uv,
                "desktop.py",
                "host_images.py",
                "host_preview.py",
                "host_preview.js",
                "LICENSE-uv",
            ):
                shutil.copy2(source / name, content / name)
            shutil.copytree(source / "marketplace", content / "marketplace")
            config = render(
                content / "config", str(target / uv), str(target / "desktop.py")
            )
            configure_marketplace(content / "marketplace", config, content / uv)
            try:
                content.rename(target)
            except OSError:
                if not (target / "config" / "mcp.json").is_file():
                    raise
    subprocess.run(
        [
            target / uv,
            "run",
            "--no-config",
            "--no-project",
            "--script",
            target / "desktop.py",
            "--help",
        ],
        check=True,
        stdout=subprocess.DEVNULL,
    )
    return target


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    default = (
        Path(os.environ["LOCALAPPDATA"])
        if sys.platform == "win32"
        else Path.home() / "Library/Application Support"
    )
    parser.add_argument(
        "--prefix", type=Path, default=default / "openJiuwen" / "Desktop Plugins"
    )
    parser.add_argument("--open", action="store_true")
    args = parser.parse_args()
    root = install(args.prefix.resolve())
    page = root / "config" / "install.html"
    print(
        f"Local marketplace: {root / 'marketplace'}\nHost configuration: {root / 'config'}\nInstall links: {page}"
    )
    if args.open:
        webbrowser.open(page.as_uri())
