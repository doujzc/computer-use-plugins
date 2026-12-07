"""Drive the released Codex CLI model loop using a test-owned Responses endpoint."""

import argparse
import asyncio
import json
import os
import queue
import threading
import time
from contextlib import nullcontext
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from field_write import check as check_field_write
from macos_window import check as check_macos
from model_endpoint import blocks
from windows_window import check as check_windows

CATALOG_PENDING = "Installed openJiuwen tool not yet in this model step's catalog"


def desktop_tool(body):
    definitions = list(body.get("tools", []))
    for message in body.get("input", []):
        if message.get("type") == "additional_tools":
            definitions.extend(message["tools"])
    for definition in definitions:
        name = definition.get("name", "")
        if "openjiuwen" not in name.lower():
            continue
        if definition["type"] == "function" and name.endswith("computer_use"):
            return {"name": name}
        if definition["type"] == "namespace" and any(
            tool.get("name") == "computer_use" for tool in definition.get("tools", [])
        ):
            return {"namespace": name, "name": "computer_use"}
    for definition in definitions:
        if definition.get("name") == "functions" and any(
            tool.get("name") == "exec" and tool.get("type") == "custom"
            for tool in definition.get("tools", [])
        ):
            return {"namespace": "functions", "name": "exec"}
    return None


def tool_result(inputs, call_id):
    for index, item in enumerate(inputs):
        if (
            item.get("type") in {"function_call_output", "custom_tool_call_output"}
            and item.get("call_id") == call_id
        ):
            result = blocks(item.get("output", []))
            # Codex can deliver tool images as a separate user message.
            for message in inputs[index + 1 :]:
                if message.get("role") == "user":
                    result.extend(
                        b
                        for b in blocks(message.get("content", []))
                        if b["type"] == "image"
                    )
            return result
    return None


def stream_output(item, model):
    response = {
        "id": "resp_" + uuid4().hex,
        "object": "response",
        "model": model,
        "created_at": 1,
        "status": "completed",
        "output": [item],
        "usage": {"input_tokens": 100, "output_tokens": 25, "total_tokens": 125},
    }
    position = {"output_index": 0, "item_id": item["id"]}
    field = {"function_call": "arguments", "custom_tool_call": "input"}.get(
        item["type"]
    )
    start = {
        **item,
        "status": "in_progress",
        **({field: ""} if field else {"content": []}),
    }
    events = [
        (
            "response.created",
            {"response": {**response, "status": "in_progress", "output": []}},
        ),
        ("response.output_item.added", {"output_index": 0, "item": start}),
    ]
    if field:
        event = (
            "response.function_call_arguments"
            if field == "arguments"
            else "response.custom_tool_call_input"
        )
        events.append(
            (
                event + ".delta",
                {**position, "delta": item[field]},
            )
        )
        events.append(
            (
                event + ".done",
                {**position, field: item[field]},
            )
        )
    else:
        part = item["content"][0]
        position["content_index"] = 0
        events.append(
            ("response.content_part.added", {**position, "part": {**part, "text": ""}})
        )
        events.append(
            ("response.output_text.delta", {**position, "delta": part["text"]})
        )
        events.append(("response.output_text.done", {**position, "text": part["text"]}))
        events.append(("response.content_part.done", {**position, "part": part}))
    events.extend(
        [
            ("response.output_item.done", {"output_index": 0, "item": item}),
            ("response.completed", {"response": response}),
        ]
    )
    return "".join(
        f"event: {kind}\ndata: {json.dumps(dict(type=kind, sequence_number=i, **params))}\n\n"
        for i, (kind, params) in enumerate(events)
    ).encode()


class Responses:
    def __init__(self):
        self.calls = queue.Queue()
        self.results = queue.Queue()
        self.pending = None
        self.count = 0
        self.directory_waits = 0
        self.last_step = None
        self.names = []
        self.first_request = {}
        owner = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                if self.path.rstrip("/") != "/v1/responses":
                    self.send_error(404)
                    return
                body = json.loads(self.rfile.read(int(self.headers["content-length"])))
                tools = body.get("tools", [])
                owner.names = [t.get("name", t["type"]) for t in tools]
                target = desktop_tool(body)
                captured = (
                    tool_result(body.get("input", []), owner.pending)
                    if owner.pending
                    else None
                )
                retry_lookup = None
                if captured is not None:
                    owner.pending = None
                    directory_only = any(
                        part["type"] == "text"
                        and part["text"].rstrip().endswith(CATALOG_PENDING)
                        for part in captured
                    )
                    if (
                        directory_only
                        and target is not None
                        and owner.count == 1
                        and owner.directory_waits < 3
                    ):
                        owner.directory_waits += 1
                        print(
                            f"Cold native tool directory, lookup {owner.directory_waits}; no SDK call.",
                            flush=True,
                        )
                        time.sleep(2)
                        retry_lookup = owner.last_step
                    else:
                        owner.results.put(captured)
                step = retry_lookup or (
                    owner.calls.get(timeout=80)
                    if target and not owner.pending
                    else None
                )
                if step is None:
                    item = {
                        "id": "msg_" + uuid4().hex,
                        "type": "message",
                        "role": "assistant",
                        "status": "completed",
                        "content": [
                            {
                                "type": "output_text",
                                "text": "Desktop check complete.",
                                "annotations": [],
                            }
                        ],
                    }
                else:
                    if not owner.count:
                        user_text = " ".join(
                            part.get("text", "")
                            for entry in body.get("input", [])
                            if entry.get("role") == "user"
                            and isinstance(entry.get("content"), list)
                            for part in entry["content"]
                            if part.get("type") in {"input_text", "text"}
                        )
                        owner.first_request = {
                            "tools": [t.get("name", t["type"]) for t in tools],
                            "route": target,
                            "plugin_mention": "plugin://openjiuwen-computer-use@desktop-plugins"
                            in user_text,
                            "desktop_task": "Use the plugin on the designated verification window."
                            in user_text,
                        }
                    owner.pending = "call_" + uuid4().hex
                    owner.last_step = step
                    if retry_lookup is None:
                        owner.count += 1
                    item = {
                        "id": "fc_" + uuid4().hex,
                        "type": "function_call",
                        "call_id": owner.pending,
                        **target,
                        "status": "completed",
                        "arguments": json.dumps(
                            {"code": step, "title": "Verify desktop integration"}
                        ),
                    }
                    if target == {"namespace": "functions", "name": "exec"}:
                        arguments = item.pop("arguments")
                        item["type"] = "custom_tool_call"
                        item["input"] = (
                            'const matches = ALL_TOOLS.filter(t => t.name.includes("openjiuwen") && t.name.endsWith("__computer_use"));\n'
                            f"if (matches.length === 0) {{ text({json.dumps(CATALOG_PENDING)}); }} else {{\n"
                            'if (matches.length !== 1) throw Error("Expected one openJiuwen tool, found " + matches.length + '
                            '" in " + ALL_TOOLS.length + " entries. Related tools: " + ALL_TOOLS.map(t => t.name)'
                            '.filter(n => ALL_TOOLS.length <= 20 || /openjiuwen|computer.use|mcp.*(list|search)/i.test(n)).join(", "));\n'
                            f"const receipt = await tools[matches[0].name]({arguments});\n"
                            'for (const part of receipt.content) { if (part.type === "image") image(part); else if (part.type === "text") text(part.text); }\n}'
                        )
                data = stream_output(item, body["model"])
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    async def execute(self, code):
        self.calls.put(code)
        try:
            result = await asyncio.to_thread(self.results.get, True, 35)
        except queue.Empty:
            raise RuntimeError(
                f"No model-facing Codex result, calls={self.count}, tools={self.names}"
            ) from None
        return "\n".join(b["text"] for b in result if b["type"] == "text"), result

    def close(self):
        self.calls.put(None)
        self.server.shutdown()
        self.server.server_close()


async def verify(args):
    provider = Responses()
    with TemporaryDirectory(
        prefix="codex-plugin-chat-", ignore_cleanup_errors=True
    ) as tmp:
        base = Path(tmp)
        profile = base / "profile"
        profile.mkdir()
        workspace = base / "project"
        workspace.mkdir()
        env = dict(os.environ, CODEX_HOME=str(profile))
        binary = ["node", args.binary] if args.binary.endswith(".js") else [args.binary]
        (profile / "config.toml").write_text(
            f"""mcp_optional_startup_grace_ms = 0
model_provider = "desktop-fixture"
model = "gpt-5.2"
analytics.enabled = false
[model_providers.desktop-fixture]
name = "Local desktop acceptance"
wire_api = "responses"
base_url = "http://127.0.0.1:{provider.server.server_port}/v1"
supports_websockets = false
request_max_retries = 1
stream_max_retries = 1
""",
            encoding="utf-8",
        )
        for install_args in (
            ["plugin", "marketplace", "add", str(args.market)],
            ["plugin", "add", "openjiuwen-computer-use@desktop-plugins"],
        ):
            installer = await asyncio.create_subprocess_exec(
                *binary,
                *install_args,
                cwd=workspace,
                env=env,
                stdout=asyncio.subprocess.DEVNULL,
            )
            if await installer.wait():
                raise RuntimeError("Codex plugin install failed")
        # Noninteractive exec cannot show an approval dialog. This disposable profile
        # authorizes just this installed tool for the deterministic loopback fixture.
        with (profile / "config.toml").open("a", encoding="utf-8") as setup:
            setup.write(
                '\n[plugins."openjiuwen-computer-use@desktop-plugins".mcp_servers.openjiuwen-computer-use.tools.computer_use]\napproval_mode = "approve"\n'
            )
        log = base / "codex.log"
        with log.open("wb") as output:
            child = await asyncio.create_subprocess_exec(
                *binary,
                "exec",
                "--ephemeral",
                "--skip-git-repo-check",
                "--sandbox",
                "read-only",
                "--json",
                "Use the installed openJiuwen computer_use plugin to observe and operate the verification window.",
                cwd=workspace,
                env=env,
                stdin=asyncio.subprocess.DEVNULL,
                stdout=output,
                stderr=output,
            )
        try:
            first, _ = await provider.execute(
                "marker=42\nprint('directory',isinstance(computer.list_apps(),list))"
            )
            assert "directory True" in first, first
            second, _ = await provider.execute("print('retained',marker)")
            assert "retained 42" in second, second
            if args.macos_fixture:
                await check_macos(args.macos_fixture, lambda: nullcontext(provider))
            elif args.windows_fixture:
                await check_windows(lambda: nullcontext(provider))
            if args.macos_fixture or args.windows_fixture:
                await check_field_write(provider)
            provider.calls.put(None)
            if await asyncio.wait_for(child.wait(), 40):
                raise RuntimeError("Codex exited with failure")
            text = log.read_text(errors="replace")
            if '"type":"turn.completed"' not in text:
                raise RuntimeError("Missing native turn.completed event")
            print(
                "PASS genuine Codex CLI model turn,",
                provider.count,
                "installed MCP operations",
            )
        except Exception:
            for line in log.read_text(errors="replace").splitlines()[-12:]:
                if len(line) < 1800 and "base64" not in line:
                    print(line[:300])
            raise
        finally:
            provider.close()
            if child.returncode is None:
                child.terminate()
                await child.wait()


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("binary")
    p.add_argument("market", type=Path)
    p.add_argument("--macos-fixture", type=Path)
    p.add_argument("--windows-fixture", action="store_true")
    asyncio.run(verify(p.parse_args()))
