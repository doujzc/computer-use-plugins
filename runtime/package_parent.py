"""Package the published upstream parent driver for a host-owned Python environment."""

import argparse
import base64
import csv
import hashlib
import io
import json
import tarfile
import zipfile
from pathlib import Path


def package(manifest, archive, output):
    release = json.loads(manifest.read_text())
    asset = release["platforms"]["macos-arm64"]["parentDriver"]
    if hashlib.sha256(archive.read_bytes()).hexdigest() != asset["sha256"]:
        raise ValueError(
            "The parent driver archive does not match the shared SDK release"
        )
    version = "0.1.0"
    name = "openjiuwen_computeruse_parent"
    tag = "py3-none-macosx_14_0_arm64"
    metadata = f"{name}-{version}.dist-info"
    wheel = output / f"{name}-{version}-{tag}.whl"
    output.mkdir(parents=True, exist_ok=True)
    files = {}
    driver = "os_adapter/macos/.build/parent/computer-use-driver"
    with tarfile.open(archive, "r:gz") as source:
        for path in (
            driver,
            "pyproject.toml",
            "os_adapter/macos/Package.swift",
            "LICENSE",
            "OPEN_SOURCE_SOFTWARE_NOTICE.md",
        ):
            entry = source.getmember(path)
            if not entry.isfile():
                raise ValueError(f"Expected a file in the release: {path}")
            dest = (
                f"{metadata}/licenses/{path}"
                if path in ("LICENSE", "OPEN_SOURCE_SOFTWARE_NOTICE.md")
                else path
            )
            files[dest] = source.extractfile(entry).read()
    files[f"{metadata}/METADATA"] = (
        f"Metadata-Version: 2.4\nName: openjiuwen-computeruse-parent\nVersion: {version}\n"
        f"Summary: macOS parent driver from {release['tag']} for openJiuwen desktop plugins\n"
        "License-File: LICENSE\nLicense-File: OPEN_SOURCE_SOFTWARE_NOTICE.md\n"
    ).encode()
    files[f"{metadata}/WHEEL"] = (
        f"Wheel-Version: 1.0\nRoot-Is-Purelib: false\nTag: {tag}\n".encode()
    )
    record = io.StringIO(newline="")
    rows = csv.writer(record, lineterminator="\n")
    for path, data in sorted(files.items()):
        digest = (
            base64.urlsafe_b64encode(hashlib.sha256(data).digest()).decode().rstrip("=")
        )
        rows.writerow((path, "sha256=" + digest, len(data)))
    rows.writerow((f"{metadata}/RECORD", "", ""))
    files[f"{metadata}/RECORD"] = record.getvalue().encode()
    with zipfile.ZipFile(wheel, "w") as artifact:
        for path, data in sorted(files.items()):
            entry = zipfile.ZipInfo(path)
            entry.create_system = 3
            entry.external_attr = (0o100755 if path == driver else 0o100644) << 16
            artifact.writestr(entry, data, compress_type=zipfile.ZIP_DEFLATED)
    return wheel


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("manifest", "archive", "output"):
        parser.add_argument(arg, type=Path)
    args = parser.parse_args()
    result = package(args.manifest, args.archive, args.output)
    print(f"{hashlib.sha256(result.read_bytes()).hexdigest()}  {result.name}")
