"""Use the released WorkSwarm desktop's own Gateway, agent, model loop and local reader."""

import argparse
import asyncio
import json
import os
import re
import signal
import socket
from contextlib import nullcontext
from pathlib import Path
from secrets import token_urlsafe
from tempfile import TemporaryDirectory
from uuid import uuid4

import yaml
from field_write import check as check_field_write
from host_image_files import NativeReader
from macos_window import check as macos_window
from model_endpoint import Model
from websockets.asyncio.client import connect
from windows_window import check as windows_window


def port():
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]


async def stop_apple_workers(binary, root):
    log = root / "agent.log"
    if not log.is_file():
        return
    # The macOS supervisor starts each worker in its own process group.
    for pid in set(
        re.findall(r"\[Supervisor\] worker pid=(\d+)", log.read_text(errors="replace"))
    ):
        for attempt in range(16):
            query = await asyncio.create_subprocess_exec(
                "ps", "-p", pid, "-o", "command=", stdout=asyncio.subprocess.PIPE
            )
            stdout, _ = await query.communicate()
            cmd = stdout.decode(errors="replace").strip()
            if (
                not cmd.startswith(f"{binary} -m jiuwenswarm.server.worker.main ")
                or f"--socket {root}/" not in cmd
            ):
                break
            if attempt in (0, 12):
                try:
                    os.kill(
                        int(pid), signal.SIGTERM if attempt == 0 else signal.SIGKILL
                    )
                except ProcessLookupError:
                    break
            await asyncio.sleep(0.25)
        else:
            raise RuntimeError(f"WorkSwarm test worker {pid} did not exit")


async def verify_tools(model, fixture, windows):
    first, _ = await model.execute(
        "token=42\nprint('directory',isinstance(computer.list_apps(),list))"
    )
    assert "directory True" in first, first
    second, _ = await model.execute("print('retained',token)")
    assert "retained 42" in second, second
    reader = NativeReader(model, "read_file")
    if windows:
        await windows_window(lambda: nullcontext(reader))
    elif fixture:
        await macos_window(fixture, lambda: nullcontext(reader))
    if fixture or windows:
        await check_field_write(reader)
    model.finish(verified=True)


async def verify(binary, config, fixture, windows, web_config, workspace_root=None):
    # WorkSwarm binds a filesystem Unix socket in the workspace on macOS.
    with TemporaryDirectory(
        prefix="workswarm-",
        dir=workspace_root
        or (os.environ.get("RUNNER_TEMP") if os.name == "nt" else "/tmp"),
    ) as tmp:
        root = Path(tmp)
        model = Model()
        services = []
        settings = {
            "API_BASE": model.url + "/v1",
            "API_KEY": "local-fixture",
            "MODEL_NAME": "desktop-test",
            "MODEL_PROVIDER": "OpenAI",
        }
        agent_port, gateway_port, web_port = port(), port(), port()
        frontend_port = port()
        desktop_token = token_urlsafe(28)
        env = dict(
            os.environ,
            **settings,
            JIUWENSWARM_DATA_DIR=tmp,
            JIUWENSWARM_ELECTRON="1",
            JIUWENSWARM_DESKTOP="1",
            AGENT_SERVER_PORT=str(agent_port),
            AGENT_PORT=str(agent_port),
            GATEWAY_PORT=str(gateway_port),
            WEB_PORT=str(web_port),
            FRONTEND_HOST="127.0.0.1",
            FRONTEND_PORT=str(frontend_port),
            AGENT_SERVER_URL=f"ws://127.0.0.1:{agent_port}",
        )
        try:
            prep = await asyncio.create_subprocess_exec(
                binary,
                "--desktop-prepare-runtime-workspace",
                env=env,
                cwd=binary.parent,
                stdout=asyncio.subprocess.DEVNULL,
            )
            if await asyncio.wait_for(prep.wait(), 100):
                raise RuntimeError(
                    "WorkSwarm could not initialize its isolated workspace"
                )
            path = root / "config/config.yaml"
            data = yaml.safe_load(path.read_text(encoding="utf-8"))
            # The Web chat uses the user's registered connectors and per-chat switch.
            data["mcp"]["servers"] = (
                []
                if web_config
                else yaml.safe_load(config.read_bytes())["mcp"]["servers"]
            )
            data.setdefault("react", {})["enable_read_image_multimodal"] = True
            path.write_text(
                yaml.safe_dump(data, allow_unicode=True, sort_keys=False),
                encoding="utf-8",
            )
            dotenv = root / "config/.env"
            text = dotenv.read_text(encoding="utf-8") if dotenv.exists() else ""
            for key, value in settings.items():
                text = (
                    re.sub("^" + key + "=.*$", "", text, flags=re.MULTILINE)
                    + f"\n{key}={json.dumps(value)}\n"
                )
            dotenv.write_text(text, encoding="utf-8")
            env["JIUWENSWARM_RUNTIME_WORKSPACE_READY"] = "1"
            services_to_start = (
                ("agent", "gateway", "web") if web_config else ("agent", "gateway")
            )
            for name in services_to_start:
                logpath = root / (name + ".log")
                with logpath.open("wb") as log:
                    services.append(
                        await asyncio.create_subprocess_exec(
                            binary,
                            "--desktop-run-" + name,
                            cwd=binary.parent,
                            env=dict(env, JIUWENSWARM_DESKTOP_TOKEN=desktop_token)
                            if name == "web"
                            else env,
                            stdout=log,
                            stderr=log,
                            start_new_session=os.name != "nt",
                        )
                    )
            if web_config:
                from workswarm_web import chat

                await chat(
                    frontend_port,
                    desktop_token,
                    web_config,
                    lambda: verify_tools(model, fixture, windows),
                )
                print(
                    f"PASS WorkSwarm Web rendered the final reply after {model.count} installed tool calls"
                )
                return
            async with asyncio.timeout(55):
                while True:
                    try:
                        ws = await connect(
                            f"ws://127.0.0.1:{gateway_port}/tui",
                            open_timeout=2,
                            close_timeout=2,
                            max_size=32 * 1024 * 1024,
                        )
                        break
                    except OSError:
                        await asyncio.sleep(0.35)
            session = "desktop-acceptance-" + uuid4().hex
            workspace = str(root / "agent/workspace")
            async with ws:
                await ws.recv()
                prompt = "Use the installed openJiuwen MCP service to operate the test window."
                await ws.send(
                    json.dumps(
                        {
                            "type": "req",
                            "id": "acceptance",
                            "method": "chat.send",
                            "is_stream": True,
                            "params": {
                                "session_id": session,
                                "mode": "code.normal",
                                "content": prompt,
                                "query": prompt,
                                "cwd": workspace,
                                "project_dir": workspace,
                                "trusted_dirs": [workspace],
                                "supports_user_interaction": False,
                                "agent_ref": {"mode": "code.normal", "id": "default"},
                            },
                        }
                    )
                )

                async def completion():
                    async for msg in ws:
                        event = json.loads(msg)
                        payload = event.get(
                            "payload", event.get("data", event.get("result", {}))
                        )
                        if (
                            not isinstance(payload, dict)
                            or payload.get("session_id", session) != session
                        ):
                            continue
                        kind = payload.get("event_type") or event.get(
                            "event", event.get("type")
                        )
                        if kind == "chat.error":
                            raise RuntimeError(
                                f"WorkSwarm chat failed: {str(payload.get('content', ''))[:280]}"
                            )
                        if kind == "chat.final":
                            print(
                                "WorkSwarm delivered the chat.final event", flush=True
                            )
                            return

                done = asyncio.create_task(completion())
                try:
                    await verify_tools(model, fixture, windows)
                    await asyncio.wait_for(done, 20)
                    print(
                        f"PASS WorkSwarm desktop Gateway finished the conversation after {model.count} calls"
                    )
                finally:
                    done.cancel()
        except Exception:
            for log in [
                root / "gateway.log",
                root / "agent.log",
                root / "web.log",
                *root.rglob("runtime-worker-*.stderr.log"),
            ]:
                if log.exists():
                    lines = log.read_text(
                        encoding="utf-8", errors="replace"
                    ).splitlines()
                    if log.name in ("agent.log", "gateway.log", "web.log"):
                        lines = [
                            s
                            for s in lines
                            if any(
                                word in s.lower()
                                for word in (
                                    "failed",
                                    "traceback",
                                    "exception",
                                    "worker pid",
                                    "timed out",
                                )
                            )
                        ]
                    print(
                        log.name,
                        "\n".join(line[:380] for line in lines[-12:]),
                        flush=True,
                    )
            raise
        finally:
            model.finish()
            for child in reversed(services):
                if child.returncode is None:
                    if os.name == "nt":
                        stop = await asyncio.create_subprocess_exec(
                            "taskkill",
                            "/PID",
                            str(child.pid),
                            "/T",
                            "/F",
                            stdout=asyncio.subprocess.DEVNULL,
                        )
                        await stop.wait()
                    else:
                        os.killpg(child.pid, signal.SIGTERM)
                    try:
                        await asyncio.wait_for(child.wait(), 8)
                    except TimeoutError:
                        child.kill()
                        await child.wait()
            if os.name != "nt":
                await stop_apple_workers(binary, root)
            model.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("config", type=Path)
    parser.add_argument(
        "--web-config",
        type=Path,
        help="Register this installed connector in a fresh Web chat",
    )
    parser.add_argument("--macos-fixture", type=Path)
    parser.add_argument("--windows-fixture", action="store_true")
    parser.add_argument(
        "--workspace-root",
        type=Path,
        help="Short writable path for the test workspace and Unix sockets",
    )
    args = parser.parse_args()
    asyncio.run(
        verify(
            args.binary.resolve(),
            args.config,
            args.macos_fixture,
            args.windows_fixture,
            args.web_config,
            args.workspace_root,
        )
    )
