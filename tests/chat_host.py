"""Exercise a local host's actual conversation tool loop with a deterministic model."""

import argparse
import asyncio
import json
import os
import subprocess
import sys
from contextlib import nullcontext
from pathlib import Path
from tempfile import TemporaryDirectory

from field_write import check as check_field_write
from host_image_files import NativeReader
from macos_window import check as macos_window
from model_endpoint import Model
from windows_window import check as windows_window

NAME = "openjiuwen-computer-use"
PROMPT = "Use the installed openJiuwen desktop tool for the acceptance steps supplied by the test model."


async def cli(binary, args, env, cwd, **options):
    program = (
        ["node", binary] if Path(binary).suffix in (".cjs", ".mjs", ".js") else [binary]
    )
    if os.name == "nt" and Path(binary).stem.lower() == "junie":
        program = [
            sys.executable,
            str(Path(__file__).with_name("windows_console.py")),
            *program,
        ]
    return await asyncio.create_subprocess_exec(
        *program, *args, env=env, cwd=cwd, **options
    )


async def wait_for_hermes_gateway(binary, env, work, gateway):
    async with asyncio.timeout(45):
        while gateway.returncode is None:
            try:
                result = await asyncio.to_thread(
                    subprocess.run,
                    [binary, "gateway", "attach", "--json"],
                    env=env,
                    cwd=work,
                    capture_output=True,
                    timeout=5,
                )
                if result.returncode == 0 and json.loads(result.stdout).get("url"):
                    return
            except (ValueError, subprocess.TimeoutExpired):
                pass
            await asyncio.sleep(0.25)
    raise RuntimeError(
        f"Hermes foreground gateway exited with code {gateway.returncode}"
    )


async def verify(host, binary, market, fixture, windows, foreground_gateway=False):
    with TemporaryDirectory(prefix="agent-desktop-") as directory:
        work = Path(directory)
        profile = work / "profile"
        profile.mkdir()
        model = Model()
        env = dict(os.environ)
        child = None
        gateway = None
        try:
            if host == "claude":
                env.update(
                    CLAUDE_CONFIG_DIR=str(profile),
                    ANTHROPIC_BASE_URL=model.url,
                    ANTHROPIC_AUTH_TOKEN="local-fixture",
                    CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC="1",
                    ENABLE_TOOL_SEARCH="false",
                )
                commands = [
                    ["plugin", "install", NAME, "--marketplace", market, "--yes"]
                ]
                args = [
                    "-p",
                    "--model",
                    "claude-sonnet-4-6",
                    "--permission-mode",
                    "dontAsk",
                    "--allowedTools",
                    f"mcp__plugin_{NAME}_{NAME}__computer_use",
                    "--",
                    PROMPT,
                ]
            elif host == "copilot":
                env.update(
                    COPILOT_HOME=str(profile),
                    COPILOT_PROVIDER_BASE_URL=model.url,
                    COPILOT_OFFLINE="true",
                    COPILOT_PROVIDER_TYPE="anthropic",
                    COPILOT_PROVIDER_VISION="true",
                    COPILOT_PROVIDER_API_KEY="local-fixture",
                )
                commands = [
                    ["plugin", "marketplace", "add", market],
                    ["plugin", "install", NAME + "@desktop-plugins"],
                ]
                args = [
                    "--model",
                    "claude-sonnet-4.6",
                    "--log-dir",
                    str(profile / "acceptance-logs"),
                    "--log-level",
                    "debug",
                    "--trust-folder",
                    "--no-auto-update",
                    "--no-ask-user",
                    "--allow-tool",
                    NAME + "(computer_use)",
                    "-p",
                    PROMPT,
                ]
            elif host == "kimi":
                env.update(KIMI_CODE_HOME=str(profile), KIMI_CODE_NO_TELEMETRY="1")
                server = Path(market) / "plugins" / NAME / ".mcp.json"
                (profile / "mcp.json").write_bytes(server.read_bytes())
                (profile / "config.toml").write_text(
                    f'''default_model = "acceptance"
telemetry = false
default_permission_mode = "auto"
[providers.fixture]
type = "anthropic"
base_url = "{model.url}"
api_key = "local-fixture"
[models.acceptance]
provider = "fixture"
model = "claude-sonnet-4-6"
max_context_size = 200000
capabilities = ["image_in", "tool_use"]
[mcp]
startup_wait_ms = 60000
'''
                )
                commands = []
                args = ["--model", "acceptance", "-p", PROMPT]
            elif host == "qwen":
                env.update(
                    QWEN_HOME=str(profile),
                    QWEN_CODE_LEGACY_MCP_BLOCKING="1",
                    OPENAI_API_KEY="local-fixture",
                )
                (profile / "trustedFolders.json").write_text(
                    json.dumps({str(work.resolve()): "TRUST_FOLDER"})
                )
                source = Path(market) / "plugins" / NAME
                commands = [
                    [
                        "extensions",
                        "install",
                        str(source),
                        "--scope",
                        "project",
                        "--consent",
                    ]
                ]
                args = [
                    "--auth-type",
                    "openai",
                    "--openai-base-url",
                    model.url + "/v1",
                    "--openai-api-key",
                    "local-fixture",
                    "--model",
                    "gpt-4o",
                    "--allowed-mcp-server-names",
                    NAME,
                    "--allowed-tools",
                    f"mcp__{NAME}__computer_use",
                    "--chat-recording",
                    "false",
                    "-p",
                    PROMPT,
                ]
            elif host == "hermes":
                env.update(
                    HERMES_HOME=str(profile),
                    HERMES_DISABLE_LAZY_INSTALLS="1",
                    OPENAI_API_KEY="local-fixture",
                    OPENAI_BASE_URL=model.url + "/v1",
                )
                snippet = Path(market).parent / "config" / "hermes.yaml"
                (profile / "config.yaml").write_bytes(
                    snippet.read_bytes()
                    + b"\nmodel:\n  default: gpt-4o\n  provider: custom\n  supports_vision: true\nagent:\n  image_input_mode: native\n"
                    + b"gateway:\n  unmanaged_idle_exit_seconds: 12\n"
                )
                if foreground_gateway:
                    with (work / "gateway.log").open("wb") as gateway_log:
                        gateway = await cli(
                            binary,
                            ["gateway", "run"],
                            env,
                            work,
                            stdout=gateway_log,
                            stderr=gateway_log,
                        )
                    await wait_for_hermes_gateway(binary, env, work, gateway)
                commands = []
                args = [
                    "chat",
                    "--quiet",
                    "--provider",
                    "custom",
                    "--model",
                    "gpt-4o",
                    "--base-url",
                    model.url + "/v1",
                    "--api-key",
                    "local-fixture",
                    "-q",
                    PROMPT,
                ]
            elif host == "junie":
                env.update(JUNIE_HOME=str(profile))
                project = profile
                (project / "models").mkdir(parents=True)
                (project / "mcp").mkdir()
                (project / "mcp" / "mcp.json").write_bytes(
                    (Path(market).parent / "config" / "mcp.json").read_bytes()
                )
                (project / "models" / "fixture.json").write_text(
                    json.dumps(
                        {
                            "apiType": "OpenAICompletion",
                            "baseUrl": model.url + "/v1/chat/completions",
                            "id": "gpt-4o",
                            "apiKey": "local-fixture",
                            "maxContextLength": 120000,
                        }
                    )
                )
                commands = []
                args = [
                    "--project",
                    str(work),
                    "--trust-project",
                    "--model",
                    "custom:fixture",
                    "--act-as-interactive",
                    "--output-format=json",
                    "--task",
                    PROMPT,
                ]
            elif host == "cline":
                config = profile / "mcp.json"
                env.update(CLINE_MCP_SETTINGS_PATH=str(config))
                config.write_bytes(
                    (Path(market).parent / "config" / "cline.json").read_bytes()
                )
                prefix = ["--config", str(profile), "--data-dir", str(profile / "data")]
                commands = [
                    [
                        *prefix,
                        "auth",
                        "-p",
                        "openai-compatible",
                        "-k",
                        "local-fixture",
                        "-m",
                        "gpt-4o",
                        "-b",
                        model.url + "/v1",
                    ],
                    [*prefix, "config", "mcp"],
                ]
                args = [
                    *prefix,
                    "--cwd",
                    str(work),
                    "--provider",
                    "openai-compatible",
                    "--model",
                    "gpt-4o",
                    "--timeout",
                    "100",
                    "--json",
                    PROMPT,
                ]
            elif host == "workbuddy":
                env.update(
                    CODEBUDDY_CONFIG_DIR=str(profile),
                    CODEBUDDY_BASE_URL=model.url,
                    CODEBUDDY_MODEL="claude-sonnet-4-6",
                    CODEBUDDY_DEFER_TOOL_LOADING="false",
                    CODEBUDDY_FIRST_RUN_MCP_PREWAIT_TIMEOUT_MS="25000",
                    CODEBUDDY_API_KEY="local-fixture",
                )
                config_path = str(Path(market) / "plugins" / NAME / ".mcp.json")
                commands = []
                args = [
                    "--mcp-config",
                    config_path,
                    "--strict-mcp-config",
                    "--allowedTools",
                    f"mcp__{NAME}__computer_use",
                    "--permission-mode",
                    "dontAsk",
                    "-p",
                    PROMPT,
                ]
            else:
                env.update(
                    XDG_CONFIG_HOME=str(profile / "config"),
                    XDG_STATE_HOME=str(profile / "state"),
                    XDG_DATA_HOME=str(profile / "data"),
                    OPENCODE_DISABLE_AUTOUPDATE="true",
                    OPENCODE_CONFIG=str(work / "opencode.json"),
                )
                server = json.loads(
                    (Path(market) / "plugins" / NAME / ".mcp.json").read_bytes()
                )["mcpServers"][NAME]
                config = {
                    "$schema": "https://opencode.ai/config.json",
                    "provider": {
                        "fixture": {
                            "npm": "@ai-sdk/openai-compatible",
                            "name": "Local acceptance",
                            "options": {
                                "baseURL": model.url + "/v1",
                                "apiKey": "local-fixture",
                            },
                            "models": {
                                "desktop-test": {
                                    "name": "Desktop test",
                                    "tool_call": True,
                                    "attachment": True,
                                    "modalities": {
                                        "input": ["text", "image"],
                                        "output": ["text"],
                                    },
                                }
                            },
                        }
                    },
                    "model": "fixture/desktop-test",
                    "snapshot": False,
                    "small_model": "fixture/desktop-test",
                    "mcp": {
                        NAME: {
                            "type": "local",
                            "command": [server["command"], *server["args"]],
                            "timeout": 60000,
                        }
                    },
                    "permission": {
                        "*": "deny",
                        NAME.replace("-", "_") + "_*": "allow",
                        NAME + "_*": "allow",
                    },
                }
                (work / "opencode.json").write_text(json.dumps(config))
                commands = []
                args = [
                    "run",
                    "--dir",
                    str(work),
                    "--print-logs",
                    "--log-level",
                    "DEBUG",
                    "--model",
                    "fixture/desktop-test",
                    PROMPT,
                ]
            for argv in commands:
                process = await cli(binary, argv, env, work)
                if await process.wait():
                    raise RuntimeError(f"{host} failed to install the plugin")
            with (work / "host.log").open("w+b") as log:
                child = await cli(
                    binary,
                    args,
                    env,
                    work,
                    stdout=log,
                    stderr=log,
                    stdin=asyncio.subprocess.DEVNULL,
                )
                try:
                    first, _ = await model.execute(
                        "acceptance_token = 42\nprint('desktop-directory', isinstance(computer.list_apps(), list))"
                    )
                    assert "desktop-directory True" in first, first[:500]
                    second, _ = await model.execute(
                        "print('reused-token', acceptance_token)"
                    )
                    assert "reused-token 42" in second, second[:500]
                    client = (
                        NativeReader(model, "read_files") if host == "cline" else model
                    )
                    if fixture:
                        await macos_window(fixture, lambda: nullcontext(client))
                    if windows:
                        await windows_window(lambda: nullcontext(client))
                    if fixture or windows:
                        await check_field_write(client)
                    model.finish(verified=True)
                    if await asyncio.wait_for(child.wait(), 25):
                        raise RuntimeError(
                            f"{host} exited with code {child.returncode}"
                        )
                except BaseException:
                    log.seek(0)
                    lines = log.read().decode(errors="replace").splitlines()
                    print(
                        "Host evidence:", model.last_shape, model.last_parts, flush=True
                    )
                    if host == "copilot":
                        for path in (profile / "acceptance-logs").rglob("*.log"):
                            lines.extend(
                                line[:500]
                                for line in path.read_text(
                                    errors="replace"
                                ).splitlines()
                                if NAME in line
                                and any(
                                    key in line.lower()
                                    for key in (
                                        "spawn",
                                        "failed",
                                        "error",
                                        "stderr",
                                        "command",
                                    )
                                )
                            )
                    relevant = [
                        line
                        for line in lines
                        if "error" in line.lower() or "failed" in line.lower()
                    ]
                    print(
                        "\n".join(line[:600] for line in (relevant or lines)[-10:]),
                        flush=True,
                    )
                    raise
            print(
                f"PASS: {host} dispatched {model.count} tool calls; actual desktop directory and session variable verified."
            )
        finally:
            model.finish()
            if child and child.returncode is None:
                child.terminate()
                await child.wait()
            model.close()
            if gateway and gateway.returncode is None:
                gateway.terminate()
                try:
                    await asyncio.wait_for(gateway.wait(), 12)
                except TimeoutError:
                    gateway.kill()
                    await gateway.wait()
            if host == "hermes":
                # Both foreground and CLI-managed gateways remove their PID file on exit.
                async with asyncio.timeout(60):
                    while (profile / "gateway.pid").exists():
                        await asyncio.sleep(0.25)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "host",
        choices=[
            "claude",
            "copilot",
            "opencode",
            "qwen",
            "kimi",
            "workbuddy",
            "cline",
            "hermes",
            "junie",
        ],
    )
    parser.add_argument("binary")
    parser.add_argument("marketplace")
    parser.add_argument("--macos-fixture", type=Path)
    parser.add_argument("--windows-fixture", action="store_true")
    parser.add_argument(
        "--foreground-gateway",
        action="store_true",
        help="Start Hermes gateway run from the test terminal before sending the chat",
    )
    args = parser.parse_args()
    if args.foreground_gateway and args.host != "hermes":
        parser.error("--foreground-gateway applies to Hermes")
    asyncio.run(
        verify(
            args.host,
            args.binary,
            args.marketplace,
            args.macos_fixture,
            args.windows_fixture,
            args.foreground_gateway,
        )
    )
