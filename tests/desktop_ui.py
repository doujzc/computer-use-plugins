"""Read and operate native accessibility controls of one test-owned desktop process."""

import os
import subprocess
from pathlib import Path


def command(root, pid):
    if os.name == "nt":
        control = [
            "powershell.exe",
            "-NoProfile",
            "-ExecutionPolicy",
            "RemoteSigned",
            "-File",
            str(Path(__file__).with_name("desktop_ui.ps1")),
            str(pid),
        ]
    else:
        helper = root / "desktop-ui"
        subprocess.run(
            [
                "swiftc",
                str(Path(__file__).with_name("desktop_ui.swift")),
                "-o",
                helper,
            ],
            check=True,
        )
        control = [str(helper), str(pid)]
    return control


def labels(control):
    response = subprocess.run(
        control,
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=20,
    )
    return {line.strip() for line in response.stdout.splitlines()}


def action(control, *args):
    subprocess.run([*control, *args], check=True, timeout=15)
