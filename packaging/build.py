"""Build portable installers and a Claude Desktop extension from the pinned launcher."""

import argparse
import hashlib
import io
import json
import tarfile
import tomllib
import zipfile
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
UV_URL = "https://github.com/astral-sh/uv/releases/download/0.12.5/"
ASSETS = {
    "uv-aarch64-apple-darwin.tar.gz": "5bb0e5fe008a773c3dbcb97ff79cd89e1241464fe9d2f986d52ad8f1b037bd62",
    "uv-x86_64-pc-windows-msvc.zip": "4c4d49d8738847d9b71ba319e49a5688c93eac0fe6204b1df24e98528dddf39a",
    "LICENSE-uv": "860e3d7a86b84e6a7012c7a635fc64df475cebc6cce34dfeb73a5982ec58176c",
}
VERSION = "0.1.4"


def asset(name, cache):
    path = cache / name
    if not path.exists():
        url = (
            UV_URL + name
            if name != "LICENSE-uv"
            else "https://raw.githubusercontent.com/astral-sh/uv/210d1f6785e95a8c8c0d53e284408c9be1134700/LICENSE-MIT"
        )
        with urlopen(url, timeout=90) as response:
            data = response.read()
    else:
        data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != ASSETS[name]:
        raise ValueError(f"Unexpected SHA-256 for {name}")
    if not path.exists():
        path.write_bytes(data)
    return data


def put(archive, path, content, executable=False):
    entry = zipfile.ZipInfo(path)
    entry.create_system = 3
    entry.external_attr = (0o100755 if executable else 0o100644) << 16
    archive.writestr(entry, content, compress_type=zipfile.ZIP_DEFLATED)


def portable(out, cache, windows):
    platform = "windows-x64" if windows else "macos-arm64"
    filename = out / f"openjiuwen-desktop-{platform}-{VERSION}.zip"
    if windows:
        with zipfile.ZipFile(
            io.BytesIO(asset("uv-x86_64-pc-windows-msvc.zip", cache))
        ) as package:
            binary = package.read("uv.exe")
    else:
        with tarfile.open(
            fileobj=io.BytesIO(asset("uv-aarch64-apple-darwin.tar.gz", cache)),
            mode="r:gz",
        ) as package:
            binary = package.extractfile("uv-aarch64-apple-darwin/uv").read()
    with zipfile.ZipFile(filename, "w") as bundle:
        put(bundle, "uv.exe" if windows else "uv", binary, True)
        put(bundle, "LICENSE-uv", asset("LICENSE-uv", cache))
        for path in (
            "runtime/desktop.py",
            "runtime/host_images.py",
            "runtime/host_preview.py",
            "runtime/host_preview.js",
            "packaging/install.py",
            "hosts/configs.py",
        ):
            put(bundle, Path(path).name, (ROOT / path).read_bytes())
        for directory in (".agents", ".claude-plugin", ".cursor-plugin", "plugins"):
            for path in sorted((ROOT / directory).rglob("*")):
                if path.is_file():
                    put(
                        bundle,
                        "marketplace/" + path.relative_to(ROOT).as_posix(),
                        path.read_bytes(),
                    )
        if windows:
            put(
                bundle,
                "Install.cmd",
                '@echo off\r\n"%~dp0uv.exe" run --no-config --no-project --python 3.12 --script "%~dp0install.py" --open\r\nif errorlevel 1 pause\r\n',
            )
        else:
            put(
                bundle,
                "Install.command",
                '#!/bin/sh\nset -eu\ncd "$(dirname "$0")"\nexec ./uv run --no-config --no-project --python 3.12 --script ./install.py --open\n',
                True,
            )
    return filename


def mcpb(out):
    source = (ROOT / "runtime/desktop.py").read_text()
    header, entry = source.removeprefix("# /// script\n").split("# ///\n", 1)
    requirements = tomllib.loads(
        "\n".join(line.removeprefix("# ") for line in header.splitlines())
    )
    manifest = {
        "manifest_version": "0.4",
        "name": "openjiuwen-computer-use",
        "display_name": "openJiuwen Computer Use",
        "version": VERSION,
        "description": "Observe and operate applications on your local desktop.",
        "author": {"name": "doujzc"},
        "compatibility": {"platforms": ["darwin", "win32"]},
        "server": {
            "type": "uv",
            "entry_point": "src/desktop.py",
            "mcp_config": {
                "command": "uv",
                "args": [
                    "run",
                    "--no-config",
                    "--directory",
                    "${__dirname}",
                    "src/desktop.py",
                ],
            },
        },
    }
    project = (
        f'[project]\nname = "openjiuwen-desktop-plugin"\nversion = "{VERSION}"\n'
        f"requires-python = {json.dumps(requirements['requires-python'])}\n"
        f"dependencies = {json.dumps(requirements['dependencies'], indent=2)}\n"
    )
    filename = out / f"openjiuwen-computer-use-{VERSION}.mcpb"
    with zipfile.ZipFile(filename, "w") as bundle:
        put(bundle, "manifest.json", json.dumps(manifest, indent=2))
        put(bundle, "pyproject.toml", project)
        put(bundle, "src/desktop.py", entry)
        for name in ("host_images.py", "host_preview.py", "host_preview.js"):
            put(bundle, "src/" + name, (ROOT / "runtime" / name).read_bytes())
        put(
            bundle,
            "README.md",
            (ROOT / "plugins/openjiuwen-computer-use/README.md").read_bytes(),
        )
    return filename


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--asset-cache", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    args.asset_cache.mkdir(parents=True, exist_ok=True)
    files = [
        mcpb(args.output),
        *(portable(args.output, args.asset_cache, win) for win in (False, True)),
    ]
    hashes = "".join(
        f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}\n" for p in files
    )
    (args.output / "SHA256SUMS").write_text(hashes)
    print(hashes, end="")
