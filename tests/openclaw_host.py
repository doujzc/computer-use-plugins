"""Call the installed SDK on two paired OpenClaw nodes through a local Gateway."""

import argparse
import asyncio
import json
import os
import socket
import tempfile
from contextlib import AsyncExitStack, nullcontext
from pathlib import Path
from uuid import uuid4

from field_write import check as check_field_write
from macos_window import check as macos_window
from model_endpoint import Model
from windows_window import check as windows_window


def free_port():
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]


def profile(directory, config, token):
    directory.mkdir()
    path = directory / "openclaw.json"
    path.write_text(json.dumps(config))
    return dict(
        os.environ,
        OPENCLAW_HOME=str(directory),
        OPENCLAW_STATE_DIR=str(directory),
        OPENCLAW_CONFIG_PATH=str(path),
        OPENCLAW_GATEWAY_TOKEN=token,
        OPENCLAW_LOG_LEVEL="warn",
        NO_COLOR="1",
    )


class NodeConversation(Model):
    def desktop_tool(self, name, definition):
        # The Gateway prefixes colliding node tools and caps their aliases at 64 characters.
        properties = definition.get("parameters", {}).get("properties", {})
        return (
            "openjiuwen-computer-use" in name and {"title", "code"} <= properties.keys()
        )

    async def execute(self, code):
        async with asyncio.timeout(70):
            while not self.desktop_catalog:
                await asyncio.sleep(0.1)
        routes = {
            label: [
                name
                for name, description in self.desktop_catalog.items()
                if description.endswith(f"(node: {label})")
            ]
            for label in ("desktop-a", "desktop-b")
        }
        assert all(len(names) == 1 for names in routes.values()), routes
        return await super().execute(
            {
                "tool": routes["desktop-b"][0],
                "arguments": {"title": "Operate desktop-b", "code": code},
            }
        )


class NodeTools:
    def __init__(self, call, node):
        self.call = call
        self.node = node["nodeId"]
        descriptors = {
            desc["mcp"]["tool"]: desc
            for desc in node.get("nodePluginTools", [])
            if desc.get("mcp", {}).get("server") == "openjiuwen-computer-use"
        }
        assert {"computer_use", "computer_use_reset"} <= descriptors.keys(), list(
            descriptors
        )
        self.routes = {name: desc["mcp"] for name, desc in descriptors.items()}
        self.preview_advertised = "ui://computer-use/preview.html" in json.dumps(
            descriptors["computer_use"]
        )

    async def invoke(self, tool, args):
        result = await self.call(
            "node.invoke",
            {
                "nodeId": self.node,
                "command": "mcp.tools.call.v1",
                "params": {**self.routes[tool], "arguments": args},
                "timeoutMs": 60000,
                "idempotencyKey": str(uuid4()),
            },
        )
        payload = result.get("payload")
        if isinstance(payload, str):
            payload = json.loads(payload)
        if not isinstance(payload, dict) or "content" not in payload:
            raise RuntimeError(
                f"Invalid node result structure: {list(result)} / {list(payload or {})[:10]}"
            )
        return payload

    async def execute(self, code):
        payload = await self.invoke(
            "computer_use", {"title": "Verify target desktop", "code": code}
        )
        content = payload["content"]
        text = "\n".join(p["text"] for p in content if p.get("type") == "text")
        if payload.get("isError"):
            raise RuntimeError(text)
        return text, content


async def check(binary, config, windows, fixture, release_previous=False, web=False):
    command = (
        ["node", str(binary)] if binary.suffix in (".js", ".mjs") else [str(binary)]
    )
    children = []
    with tempfile.TemporaryDirectory(
        prefix="openclaw-desktop-", ignore_cleanup_errors=True
    ) as base:
        base = Path(base)
        token = uuid4().hex
        port = free_port()
        model = NodeConversation()
        session = None
        browser = AsyncExitStack()
        page = None
        gateway_env = profile(
            base / "gateway",
            {
                "models": {
                    "mode": "replace",
                    "providers": {
                        "fixture": {
                            "api": "openai-completions",
                            "baseUrl": model.url + "/v1",
                            "apiKey": "local-fixture",
                            "models": [
                                {
                                    "id": "desktop-test",
                                    "name": "Desktop acceptance",
                                    "input": ["text", "image"],
                                }
                            ],
                        }
                    },
                },
                "agents": {
                    "defaults": {
                        "model": {"primary": "fixture/desktop-test"},
                        "workspace": str(base / "workspace"),
                    }
                },
                "tools": {"profile": "full", "toolSearch": False, "codeMode": False},
                "gateway": {
                    "mode": "local",
                    "port": port,
                    "bind": "loopback",
                    "auth": {"mode": "token", "token": token},
                    "nodes": {
                        "commands": {"allow": ["mcp.tools.call.v1"]},
                        "pairing": {"autoApproveLocal": True},
                    },
                },
            },
            token,
        )

        async def start(name, env, *args):
            with (base / (name + ".log")).open("ab") as log:
                child = await asyncio.create_subprocess_exec(
                    *command, *args, env=env, cwd=base, stdout=log, stderr=log
                )
                children.append(child)
            return child

        async def rpc(method, params=None):
            proc = await asyncio.create_subprocess_exec(
                *command,
                "gateway",
                "call",
                method,
                "--json",
                "--url",
                f"ws://127.0.0.1:{port}",
                "--token",
                token,
                "--timeout",
                "65000",
                "--params",
                json.dumps(params or {}),
                cwd=base,
                env=gateway_env,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            out, err = await proc.communicate()
            if proc.returncode:
                raise RuntimeError(
                    err.decode(errors="replace")[-400:].replace(token, "[test token]")
                )
            return json.loads(out)

        async def pair(label, env):
            args = [
                "node",
                "run",
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
                "--display-name",
                label,
            ]
            node_proc = await start(label, env, *args)
            async with asyncio.timeout(140):
                while True:
                    nodes = (await rpc("node.list")).get("nodes", [])
                    for node in nodes:
                        if (
                            node.get("displayName") == label
                            and node.get("connected")
                            and node.get("nodePluginTools")
                        ):
                            return NodeTools(rpc, node)
                    identity = base / label / "identity" / "device.json"
                    if identity.exists():
                        device_id = json.loads(identity.read_bytes())["deviceId"]
                        for kind, field in (("device", "deviceId"), ("node", "nodeId")):
                            entries = (await rpc(f"{kind}.pair.list")).get(
                                "pending", []
                            )
                            for item in entries:
                                if item.get(field) == device_id and (
                                    kind == "node" or item.get("role") == "node"
                                ):
                                    await rpc(
                                        f"{kind}.pair.approve",
                                        {"requestId": item["requestId"]},
                                    )
                    if node_proc.returncode is not None:
                        node_proc = await start(label, env, *args)
                    await asyncio.sleep(0.6)

        try:
            gateway = await start(
                "gateway",
                gateway_env,
                "gateway",
                "run",
                "--port",
                str(port),
                "--bind",
                "loopback",
            )
            async with asyncio.timeout(120):
                while True:
                    if gateway.returncode is not None:
                        raise RuntimeError(
                            f"OpenClaw gateway exited before readiness ({gateway.returncode})"
                        )
                    try:
                        await rpc("health")
                        break
                    except (RuntimeError, ValueError):
                        await asyncio.sleep(0.5)
            clients = []
            for label in ("desktop-a", "desktop-b"):
                conf = json.loads(config.read_bytes())
                server = conf["nodeHost"]["mcp"]["servers"]["openjiuwen-computer-use"]
                server["env"] = {**server.get("env", {}), "OPENJIUWEN_TEST_NODE": label}
                env = profile(base / label, conf, token)
                client = await pair(label, env)
                clients.append(client)
                result, _ = await client.execute(
                    "import os\nnode_marker = os.environ['OPENJIUWEN_TEST_NODE']\nprint('desktop', node_marker, isinstance(computer.list_apps(), list))"
                )
                assert f"desktop {label} True" in result, result
            message = "Use openJiuwen Computer Use on desktop-b to operate the verification window."
            if web:
                from openclaw_web import SESSION, conversation

                session = SESSION
                await rpc(
                    "sessions.create",
                    {
                        "key": session,
                        "agentId": "main",
                        "label": "Desktop verification",
                    },
                )
                page = await browser.enter_async_context(
                    conversation(command, gateway_env, base, port, message)
                )
            else:
                session = "agent:main:desktop-" + uuid4().hex
                started = await rpc(
                    "agent",
                    {
                        "sessionKey": session,
                        "message": message,
                        "deliver": False,
                        "idempotencyKey": str(uuid4()),
                    },
                )
                assert started.get("runId"), started
            answer, _ = await model.execute(
                "import os\nmarker=42\nprint('on',os.environ['OPENJIUWEN_TEST_NODE'],isinstance(computer.list_apps(),list))"
            )
            assert "on desktop-b True" in answer, answer
            answer, _ = await model.execute("print('retained',marker)")
            assert "retained 42" in answer, answer
            if windows:
                await windows_window(lambda: nullcontext(model))
            if fixture:
                await macos_window(fixture, lambda: nullcontext(model))
            if fixture or windows:
                await check_field_write(model)
            model.finish(verified=True)
            if page:
                await page.get_by_text(
                    "Desktop check complete.", exact=True
                ).last.wait_for(timeout=40_000)
                print(
                    "PASS final reply visible in the Control UI after sending from the chat composer. "
                    f"Preview URI in target node descriptor: {clients[1].preview_advertised}. "
                    f"Visible iframes after completion: {await page.locator('iframe:visible').count()}.",
                    flush=True,
                )
            else:
                terminal = await rpc(
                    "agent.wait", {"runId": started["runId"], "timeoutMs": 40000}
                )
                assert terminal.get("status") == "ok", terminal
            history = await rpc("chat.history", {"sessionKey": session, "limit": 12})
            assert "Desktop check complete." in json.dumps(history), (
                "Final reply missing from OpenClaw history"
            )
            print(
                f"PASS OpenClaw agent history and {model.count} model-facing calls on desktop-b.",
                flush=True,
            )
            result, _ = await clients[0].execute(
                "print('model touched this node', 'marker' in globals())"
            )
            assert "model touched this node False" in result, result
            await clients[0].invoke("computer_use_reset", {})
            result, _ = await clients[1].execute("print('still', node_marker, marker)")
            assert "still desktop-b 42" in result, result
            result, _ = await clients[0].execute(
                "print('reset', 'node_marker' not in globals())"
            )
            assert "reset True" in result, result
            if release_previous:
                await clients[1].invoke("computer_use_reset", {})
                print(
                    "Control: released B's test session before A captures the same Mac.",
                    flush=True,
                )
            if windows:
                await windows_window(lambda: nullcontext(clients[0]))
            if fixture:
                await macos_window(fixture, lambda: nullcontext(clients[0]))
            print(
                "PASS: two paired OpenClaw nodes routed to their own SDK and reset independently."
            )
        except Exception:
            if session:
                print(
                    "Last model request:",
                    model.last_shape,
                    "node tools:",
                    [name for name in model.last_tools if "openjiuwen" in name],
                    "tool result parts:",
                    model.last_parts,
                    flush=True,
                )
                history = await rpc(
                    "chat.history", {"sessionKey": session, "limit": 12}
                )
                for message in history.get("messages", []):
                    facts = {
                        key: message.get(key)
                        for key in (
                            "role",
                            "stopReason",
                            "errorMessage",
                            "toolName",
                            "toolCallId",
                        )
                        if message.get(key)
                    }
                    parts = message.get("content", [])
                    if isinstance(parts, list):
                        facts["parts"] = [
                            (p.get("type"), p.get("name"), str(p.get("text", ""))[:250])
                            for p in parts
                            if isinstance(p, dict)
                        ]
                    print("Fixture history:", facts, flush=True)
            for log in base.glob("*.log"):
                print(
                    log.name,
                    log.read_text(errors="replace")[-1300:].replace(
                        token, "[test token]"
                    ),
                    flush=True,
                )
            raise
        finally:
            try:
                await browser.aclose()
            finally:
                model.close()
                for child in reversed(children):
                    if child.returncode is None:
                        child.terminate()
                        try:
                            await asyncio.wait_for(child.wait(), 6)
                        except TimeoutError:
                            child.kill()
                            await child.wait()


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("binary", type=Path)
    p.add_argument("config", type=Path)
    p.add_argument("--macos-fixture", type=Path)
    p.add_argument("--windows-fixture", action="store_true")
    p.add_argument(
        "--web",
        action="store_true",
        help="Send the task from a fresh Control UI browser.",
    )
    p.add_argument(
        "--release-previous-session",
        action="store_true",
        help="Reset test node B before taking another screenshot on the same physical desktop.",
    )
    args = p.parse_args()
    asyncio.run(
        check(
            args.binary,
            args.config,
            args.windows_fixture,
            args.macos_fixture,
            args.release_previous_session,
            args.web,
        )
    )
