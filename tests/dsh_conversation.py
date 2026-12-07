"""Install the released DSH bundle into a fresh profile and use it from a real DSH turn."""

import argparse
import asyncio
import json
import os
from contextlib import nullcontext
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from field_write import check as check_field_write
from macos_window import check as macos_window
from model_endpoint import Model
from stdio import Client
from windows_window import check as windows_window


class Conversation(Client):
    def __init__(self, child):
        super().__init__(child)
        self.id = str(uuid4())
        self.pending = {}

    async def request(self, method, params):
        self.sequence += 1
        reply = asyncio.get_running_loop().create_future()
        self.pending[self.sequence] = reply
        await self.send(id=self.sequence, method=method, params=params)
        return await asyncio.wait_for(reply, timeout=35)

    async def read(self):
        async for line in self.child.stdout:
            if not line.startswith(b"{"):
                continue
            msg = json.loads(line)
            if msg.get("method") == "approval/request":
                p = msg["params"]
                allowed = (
                    p.get("toolName") == "computer_use"
                    and p.get("sessionId") == self.id
                )
                await self.send(
                    id=msg["id"],
                    result={"outcome": "allowed-once" if allowed else "rejected"},
                )
            elif "method" not in msg and (
                future := self.pending.pop(msg.get("id"), None)
            ):
                if future.done():
                    continue
                if "error" in msg:
                    future.set_exception(RuntimeError(str(msg["error"])))
                else:
                    future.set_result(msg.get("result"))


async def install_plugin(cmd, archive, root, env, profile_name):
    install = await asyncio.create_subprocess_exec(
        *cmd,
        "plugin",
        "--profile",
        profile_name,
        "add",
        str(archive.resolve()),
        env=env,
        cwd=root,
    )
    if await asyncio.wait_for(install.wait(), 180):
        raise RuntimeError("DSH plugin installation failed")
    profile = root / "dsh/profiles" / profile_name / "package.json"
    manifest = json.loads(profile.read_bytes())
    bundles = manifest["dsh"]["profile"]["bundles"]
    if "dsh-openjiuwen-computer-use" not in bundles:
        bundles.append("dsh-openjiuwen-computer-use")
        profile.write_text(json.dumps(manifest))


async def verify(program, archive, fixture, windows):
    cmd = ["node", program] if program.suffix == ".js" else [program]
    with TemporaryDirectory(prefix="dsh-desktop-") as tmp:
        root = Path(tmp)
        env = dict(
            os.environ, DSH_HOME=str(root / "dsh"), DSH_ACCEPTANCE_KEY="local-fixture"
        )
        await install_plugin(cmd, archive, root, env, "sdk")
        model = Model()
        patch = root / "model.json"
        patch.write_text(
            json.dumps(
                [
                    {
                        "id": "llm-pi-ai",
                        "config": {
                            "providers": {
                                "anthropic": {
                                    "baseURL": model.url,
                                    "apiKeyEnv": "DSH_ACCEPTANCE_KEY",
                                    "models": [{"id": "claude-sonnet-4-6"}],
                                }
                            }
                        },
                    }
                ]
            )
        )
        child = await asyncio.create_subprocess_exec(
            *cmd,
            "--profile",
            "sdk",
            "--patch",
            str(patch),
            env=env,
            cwd=root,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            limit=32 * 1024 * 1024,
        )
        rpc = Conversation(child)
        reader = asyncio.create_task(rpc.read())
        try:
            await rpc.request(
                "initialize",
                {
                    "provider": "anthropic",
                    "model": "claude-sonnet-4-6",
                    "cwd": str(root),
                    "approvalRequests": True,
                },
            )
            await rpc.request(
                "session/prompt",
                {
                    "sessionId": rpc.id,
                    "contentBlocks": [
                        {
                            "type": "text",
                            "text": "Use the installed openJiuwen computer_use tool on the test desktop.",
                        }
                    ],
                },
            )
            text, _ = await model.execute(
                "token=42\nprint('directory',isinstance(computer.list_apps(),list))"
            )
            assert "directory True" in text, text
            text, _ = await model.execute("print('retained',token)")
            assert "retained 42" in text, text
            if windows:
                await windows_window(lambda: nullcontext(model))
            elif fixture:
                await macos_window(fixture, lambda: nullcontext(model))
            if fixture or windows:
                await check_field_write(model)
            model.finish()
            await rpc.request("session/wait", {"sessionId": rpc.id})
            print(f"PASS released DSH plugin; {model.count} calls in one conversation")
        finally:
            model.finish()
            child.stdin.close()
            try:
                await asyncio.wait_for(child.wait(), 12)
            except TimeoutError:
                child.terminate()
                await child.wait()
            await reader
            model.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--macos-fixture", type=Path)
    parser.add_argument("--windows-fixture", action="store_true")
    args = parser.parse_args()
    asyncio.run(
        verify(
            args.binary.resolve(),
            args.archive,
            args.macos_fixture,
            args.windows_fixture,
        )
    )
