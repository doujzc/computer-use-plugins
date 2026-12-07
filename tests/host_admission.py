"""Submit a harmless first prompt from a fresh, unsigned-in hosted test runner."""

import os
import subprocess


def check_login_required(host, command, root, env):
    if os.environ.get("RUNNER_ENVIRONMENT") != "github-hosted":
        raise RuntimeError("Check account admission only on a fresh hosted runner")
    args = ["chat", "--no-interactive"] if host == "kiro" else ["-p"]
    reply = subprocess.run(
        [
            *command,
            *args,
            "Use the installed openJiuwen computer_use tool to print 17 + 25.",
        ],
        check=False,
        cwd=root,
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=45,
    )
    markers = (
        "not logged in",
        "kiro-cli login",
        "not authenticated",
        "authentication required",
        "please log in",
        "please login",
    )
    for line in reply.stdout.splitlines():
        if any(marker in line.casefold() for marker in markers):
            print(
                f"CHAT NOT RUN: {host}, exit {reply.returncode}: {line.strip()[:350]}",
                flush=True,
            )
            return
    raise RuntimeError(
        f"Check native chat admission, exit={reply.returncode}: {reply.stdout[:500]}"
    )
