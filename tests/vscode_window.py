"""Start-up and cleanup helpers for disposable VS Code user profiles."""

import asyncio
import os
import signal


def cli_script(binary):
    if os.name != "nt":
        return binary.parents[1] / "Resources/app/out/cli.js"
    (cli,) = (
        path
        for pattern in ("resources/app/out/cli.js", "*/resources/app/out/cli.js")
        for path in binary.parent.glob(pattern)
    )
    return cli


async def stop_editor(process):
    if process.returncode is not None:
        return
    if os.name == "nt":
        killer = await asyncio.create_subprocess_exec(
            "taskkill",
            "/PID",
            str(process.pid),
            "/T",
            "/F",
            stdout=asyncio.subprocess.DEVNULL,
        )
        await killer.wait()
    else:
        # These editor processes each own a new process group and temporary profile.
        os.killpg(process.pid, signal.SIGTERM)
        try:
            await asyncio.wait_for(process.wait(), 5)
            return
        except TimeoutError:
            os.killpg(process.pid, signal.SIGKILL)
    await asyncio.wait_for(process.wait(), 15)
