"""Generate a versioned plugin lock and checksums from the verified CI assets."""

import argparse
import hashlib
import json
import re
import zipfile
from email.parser import BytesParser
from pathlib import Path

REPOSITORY = "https://github.com/doujzc/computer-use-plugins"


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--revision", type=int, default=1)
    parser.add_argument("--run-id", type=int, required=True)
    args = parser.parse_args()
    if (
        not re.fullmatch(r"[0-9a-f]{40}", args.commit)
        or min(args.revision, args.run_id) < 1
    ):
        parser.error(
            "supply the complete upstream SHA and positive revision and Actions run ID"
        )
    tag = f"runtime-{args.commit[:12]}-r{args.revision}"
    base = f"{REPOSITORY}/releases/download/{tag}"
    checksums = {}

    def asset(path, receipt):
        digest = sha256(path)
        if receipt["assets"].get(path.name) != digest:
            raise ValueError(f"{path.name} does not match the native build receipt")
        checksums[path.name] = digest
        return {
            "file": path.name,
            "url": f"{base}/{path.name}",
            "size": path.stat().st_size,
            "sha256": digest,
        }

    platforms = {}
    builds = set()
    for name, target, tag_suffix in [
        ("macos-arm64", "macos-arm64", "macosx_14_0_arm64"),
        ("windows-x64", "windows-x86_64", "win_amd64"),
    ]:
        receipt = json.loads((args.directory / f"{name}.build.json").read_bytes())
        if (receipt["commit"], receipt["run"]) != (args.commit, str(args.run_id)):
            raise ValueError(
                f"{name} was built from a different commit or workflow run"
            )
        (wheel,) = args.directory.glob(
            f"openjiuwen_computeruse-*-cp312-cp312-{tag_suffix}.whl"
        )
        with zipfile.ZipFile(wheel) as archive:
            backend = json.loads(archive.read("computer_use/_resources/backend.json"))
            (metadata,) = (
                key for key in archive.namelist() if key.endswith(".dist-info/METADATA")
            )
            package = BytesParser().parsebytes(archive.read(metadata))
        if backend["target"] != target or package["Name"] != "openjiuwen-computeruse":
            raise ValueError(f"unexpected package or native backend in {wheel.name}")
        builds.add((package["Version"], backend["protocol"]))
        platforms[name] = {"wheel": asset(wheel, receipt)}
        if name == "macos-arm64":
            parent = args.directory / f"macos-parent-arm64-{args.commit[:12]}.tar.gz"
            platforms[name]["parentDriver"] = asset(parent, receipt)
    if len(builds) != 1:
        raise ValueError(
            "the two platforms must have the same SDK version and native protocol"
        )
    version, protocol = builds.pop()
    manifest = {
        "schemaVersion": 1,
        "tag": tag,
        "source": {
            "repository": "https://github.com/openJiuwen-ai/computer-use",
            "branch": "develop",
            "commit": args.commit,
        },
        "buildRun": f"{REPOSITORY}/actions/runs/{args.run_id}",
        "package": {
            "name": "openjiuwen-computeruse",
            "version": version,
            "extra": "mcp",
        },
        "pythonABI": "cp312",
        "nativeProtocol": protocol,
        "platforms": platforms,
    }
    lock = args.directory / f"{tag}.json"
    lock.write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    checksums[lock.name] = sha256(lock)
    sums = "".join(f"{digest}  {name}\n" for name, digest in sorted(checksums.items()))
    (args.directory / "SHA256SUMS").write_text(sums, encoding="utf-8", newline="\n")
    print(lock)


if __name__ == "__main__":
    main()
