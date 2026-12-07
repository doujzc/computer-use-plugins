"""Install the local SDK in an isolated VS Code window and call the language-model tool API."""

import argparse
import asyncio
import json
import os
from contextlib import nullcontext
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from macos_window import check as macos_window
from windows_window import check as windows_window


class ExtensionHost:
    def __init__(self, directory):
        self.directory = directory
        self.index = 0

    async def receive(self, name):
        async with asyncio.timeout(90):
            while not (self.directory / name).exists():
                if (self.directory / "error.json").exists():
                    raise RuntimeError((self.directory / "error.json").read_text())
                await asyncio.sleep(0.1)
        return json.loads((self.directory / name).read_bytes())

    def send(self, data):
        self.index += 1
        path = self.directory / f"request-{self.index}"
        temp = path.with_suffix(".tmp")
        temp.write_text(json.dumps(data))
        temp.replace(path)

    async def execute(self, code):
        self.send({"code": code})
        blocks = await self.receive(f"response-{self.index}")
        return "\n".join(
            part["text"] for part in blocks if part["type"] == "text"
        ), blocks


async def verify(code, config, fixture, windows):
    extension = Path(__file__).with_name("vscode").resolve()
    with TemporaryDirectory(
        prefix="vscode-desktop-", ignore_cleanup_errors=True
    ) as directory:
        work = Path(directory)
        user = work / "data" / "User"
        user.mkdir(parents=True)
        project = work / "project"
        project.mkdir()
        (user / "settings.json").write_text(
            json.dumps(
                {
                    "workbench.startupEditor": "none",
                    "telemetry.telemetryLevel": "off",
                    "window.restoreWindows": "none",
                    "update.mode": "none",
                    "extensions.autoUpdate": False,
                    "chat.mcp.discovery.enabled": {},
                    "chat.mcp.autostart": "always",
                }
            )
        )
        marker = uuid4().hex
        server = json.loads(config.read_bytes())["servers"]["openjiuwen-computer-use"]
        server = {
            **server,
            "name": "openjiuwen-computer-use",
            "env": {**server.get("env", {}), "OPENJIUWEN_ACCEPTANCE_ID": marker},
        }
        launch_env = dict(os.environ)
        if os.name == "nt" and Path(code).suffix.lower() == ".exe":
            # The vendor code.cmd uses Electron as Node for its CLI.
            launch_env["ELECTRON_RUN_AS_NODE"] = "1"
            base_dir = Path(code).parent
            scripts = [
                path
                for pattern in (
                    "resources/app/out/cli.js",
                    "*/resources/app/out/cli.js",
                )
                for path in base_dir.glob(pattern)
            ]
            if len(scripts) != 1:
                raise RuntimeError(
                    f"Expected one VS Code CLI in the portable distribution; found {len(scripts)}"
                )
            program = [code, str(scripts[0])]
        else:
            program = [code]
        base = [
            *program,
            "--user-data-dir",
            str(work / "data"),
            "--extensions-dir",
            str(work / "extensions"),
        ]
        install = await asyncio.create_subprocess_exec(
            *base, "--add-mcp", json.dumps(server), env=launch_env
        )
        if (status := await install.wait()) != 0:
            # VS Code also supports a user-level mcp.json in the active profile.
            # This profile is created for this invocation and has no pre-existing entries.
            path = user / "mcp.json"
            name, server_config = (
                server["name"],
                {k: v for k, v in server.items() if k != "name"},
            )
            path.write_text(json.dumps({"servers": {name: server_config}}))
            print(
                f"--add-mcp exited with {status}. Continuing with the documented profile mcp.json.",
                flush=True,
            )
        client = ExtensionHost(work)
        with (work / "launch.log").open("wb") as log:
            host = await asyncio.create_subprocess_exec(
                *base,
                "--new-window",
                "--wait",
                "--disable-workspace-trust",
                "--skip-welcome",
                "--skip-release-notes",
                f"--extensionDevelopmentPath={extension}",
                f"--extensionTestsPath={extension / 'run.cjs'}",
                str(project),
                env=dict(launch_env, OPENJIUWEN_ACCEPTANCE_DIRECTORY=directory),
                stdout=log,
                stderr=log,
            )
            try:
                info = await client.receive("ready.json")
                result, _ = await client.execute(
                    "import os\nprobe = 42\nprint('provider', os.environ.get('OPENJIUWEN_ACCEPTANCE_ID'), isinstance(computer.list_apps(), list))"
                )
                assert f"provider {marker} True" in result, result
                result, _ = await client.execute("print('retained',probe)")
                assert "retained 42" in result, result
                if fixture:
                    permissions, _ = await client.execute(
                        "import ctypes\n"
                        "cg = ctypes.CDLL('/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics')\n"
                        "ax = ctypes.CDLL('/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices')\n"
                        "cg.CGPreflightScreenCaptureAccess.restype = ctypes.c_bool\n"
                        "ax.AXIsProcessTrusted.restype = ctypes.c_bool\n"
                        "print('Host SDK permissions: accessibility', ax.AXIsProcessTrusted(), 'screen recording', cg.CGPreflightScreenCaptureAccess())"
                    )
                    print(permissions, flush=True)
                    await macos_window(fixture, lambda: nullcontext(client))
                if windows:
                    await windows_window(lambda: nullcontext(client))
                print(
                    f"PASS: VS Code {info['version']} invoked {info['tool']}; verified provider marker and retained variable."
                )
            except Exception:
                log.flush()
                print("VS Code launcher exit:", host.returncode, flush=True)
                for line in (
                    (work / "launch.log").read_text(errors="replace").splitlines()[-10:]
                ):
                    print(line[:300])
                raise
            finally:
                client.send({"done": True})
                await asyncio.wait_for(host.wait(), 30)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("code")
    p.add_argument("config", type=Path)
    p.add_argument("--macos-fixture", type=Path)
    p.add_argument("--windows-fixture", action="store_true")
    a = p.parse_args()
    asyncio.run(verify(a.code, a.config, a.macos_fixture, a.windows_fixture))
