"""Build the pinned upstream wheel and verify the files intended for publication."""

import argparse
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import venv
import zipfile
from pathlib import Path

VERIFY = Path(__file__).with_name("verify.py").resolve()
PARENT_DRIVER = Path("os_adapter/macos/.build/parent/computer-use-driver")


def run(*args, **options):
    subprocess.run(args, check=True, **options)


def build_parent(source, output, python, wheel, scratch):
    # Upstream selects its direct executable for an SDK in source layout. Keep
    # just the two layout markers and this driver in the optional companion.
    run(
        python,
        "-c",
        "from computer_use_native_tools.native import build_mac_os\n"
        "import sys\nbuild_mac_os(sys.argv[1], configuration='release', parent_process=True)",
        source,
    )
    name = f"macos-parent-arm64-{os.environ['SDK_COMMIT'][:12]}.tar.gz"
    with tarfile.open(output / name, "w:gz") as archive:
        for entry in (
            PARENT_DRIVER,
            "pyproject.toml",
            "os_adapter/macos/Package.swift",
            "LICENSE",
            "OPEN_SOURCE_SOFTWARE_NOTICE.md",
        ):
            archive.add(source / entry, arcname=str(entry))

    private_sdk = scratch / "parent-sdk"
    run(python, "-m", "pip", "install", "--no-deps", "--target", private_sdk, wheel)
    with tarfile.open(output / name) as archive:
        archive.extractall(private_sdk, filter="data")
    env = {
        **os.environ,
        "PYTHONPATH": str(private_sdk),
        "COMPUTER_USE_MACOS_DRIVER": "parent",
    }
    run(python, VERIFY, "--parent-root", private_sdk, cwd=scratch, env=env)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    source, output = args.source.resolve(), args.output.resolve()
    commit = os.environ["SDK_COMMIT"]
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        parser.error("SDK_COMMIT must be a full Git commit")
    head = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=source, text=True
    ).strip()
    if head != commit:
        parser.error(f"source is at {head}, expected {commit}")
    if sys.implementation.name != "cpython" or sys.version_info[:2] != (3, 12):
        parser.error("use CPython 3.12")
    platforms = {
        ("darwin", "arm64"): "macosx_14_0_arm64",
        ("win32", "amd64"): "win_amd64",
    }
    wheel_platform = platforms[(sys.platform, platform.machine().lower())]

    with tempfile.TemporaryDirectory(prefix="cu-") as folder:
        scratch = Path(folder)
        stage = scratch / "dist"
        stage.mkdir()
        run(sys.executable, "-m", "build", "--wheel", "--outdir", stage, source)
        (wheel,) = stage.glob("*.whl")
        if not wheel.name.endswith(f"-cp312-cp312-{wheel_platform}.whl"):
            raise ValueError(
                f"wheel does not contain the expected native extension: {wheel.name}"
            )
        with zipfile.ZipFile(wheel) as archive:
            names = set(archive.namelist())
            if "computer_use/_resources/backend.json" not in names:
                raise ValueError(
                    "upstream wheel build did not produce its platform driver"
                )
            if not any(
                n.endswith("/_ax_read_licenses/THIRD_PARTY_LICENSES.txt") for n in names
            ):
                raise ValueError("missing read engine license notices")

        env_dir = scratch / "env"
        venv.EnvBuilder(with_pip=True).create(env_dir)
        python = env_dir / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        run(
            python,
            "-m",
            "pip",
            "install",
            f"openjiuwen-computeruse[mcp] @ {wheel.as_uri()}",
        )
        run(python, "-m", "pip", "check")
        run(python, "-I", VERIFY, cwd=scratch)
        if sys.platform == "darwin":
            build_parent(source, stage, python, wheel, scratch)
        output.mkdir(parents=True, exist_ok=True)
        hashes = {}
        for asset in stage.iterdir():
            with asset.open("rb") as stream:
                hashes[asset.name] = hashlib.file_digest(stream, "sha256").hexdigest()
            shutil.copy2(asset, output / asset.name)
        name = "macos-arm64" if sys.platform == "darwin" else "windows-x64"
        receipt = {
            "commit": head,
            "run": os.environ.get("GITHUB_RUN_ID"),
            "assets": hashes,
        }
        (output / f"{name}.build.json").write_text(
            json.dumps(receipt, indent=2) + "\n", encoding="utf-8"
        )


if __name__ == "__main__":
    main()
