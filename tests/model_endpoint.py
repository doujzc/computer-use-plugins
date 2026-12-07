"""A loopback model for exercising a host's real tool loop without a cloud account.

The host supplies its installed tool name, executes the request and returns the result.
Only messages associated with this test's tool-call IDs are retained.
"""

import asyncio
import json
import queue
import re
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from uuid import uuid4


def blocks(value):
    if isinstance(value, str):
        return [{"type": "text", "text": value}]
    result = []
    for item in value or []:
        kind = item.get("type")
        if kind in ("text", "input_text", "output_text"):
            result.append({"type": "text", "text": item["text"]})
        elif kind == "image" and item.get("source", {}).get("type") == "base64":
            src = item["source"]
            result.append(
                {"type": "image", "mimeType": src["media_type"], "data": src["data"]}
            )
        elif kind in ("image_url", "input_image"):
            url = item.get("image_url", "")
            url = url.get("url", "") if isinstance(url, dict) else url
            if url.startswith("data:") and ";base64," in url:
                mime, data = url[5:].split(";base64,", 1)
                result.append({"type": "image", "mimeType": mime, "data": data})
    return result


OPENCODE_TOOL = 'tools["openjiuwen-computer-use"].computer_use'
OPENCODE_SEARCH = 'return (await search({namespace:"openjiuwen-computer-use"})).items.map(x => x.path)'


def replayed_call_id(messages, pending):
    """A provider can re-key the assistant call and its result together on replay."""
    last = next((m for m in reversed(messages) if m.get("role") == "assistant"), {})
    candidates = []
    for call in last.get("tool_calls") or []:
        func = call.get("function", {})
        args = func.get("arguments")
        if isinstance(args, str):
            try:
                args = json.loads(args)
            except ValueError:
                continue
        if (func.get("name"), args) == pending and call.get("id"):
            candidates.append(call["id"])
    return candidates[0] if len(candidates) == 1 else None


class Model:
    def desktop_tool(self, name, definition):
        return name.endswith("computer_use") and "openjiuwen" in name.lower()

    def __init__(self, *, single_desktop_mcp=False):
        self.steps = queue.Queue()
        self.results = queue.Queue()
        self.waiting = None
        self.waiting_call = None
        self.received_ids = set()
        self.last_tools = []
        self.desktop_catalog = {}
        self.last_shape = []
        self.last_parts = []
        self.count = 0
        self.discoveries = 0
        self.opencode_search_id = None
        self.opencode_tool_found = False
        self.finished = False
        self.completed_with_tool = False
        self.verified = False
        model = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def reply(self, data, mime="application/json"):
                content = (
                    data.encode()
                    if isinstance(data, str)
                    else json.dumps(data).encode()
                )
                self.send_response(200)
                self.send_header("Content-Type", mime)
                self.send_header("Content-Length", str(len(content)))
                self.end_headers()
                self.wfile.write(content)

            def do_GET(self):
                self.reply(
                    {
                        "object": "list",
                        "data": [{"id": "desktop-test", "object": "model"}],
                    }
                )

            def do_POST(self):
                body = json.loads(
                    self.rfile.read(int(self.headers.get("Content-Length", "0")))
                    or b"{}"
                )
                if "count_tokens" in self.path:
                    return self.reply({"input_tokens": 1000})
                anthropic = "/messages" in self.path
                definitions = {
                    f["name"]: f
                    for t in body.get("tools", [])
                    if (f := t.get("function", t)).get("name")
                }
                names = list(definitions)
                desktop = [n for n in names if model.desktop_tool(n, definitions[n])]
                if not desktop:
                    desktop = [n for n in names if n == "computer_use"]
                if not desktop and single_desktop_mcp:
                    # VS Code can shorten the single registered server's name on the wire.
                    candidates = [
                        name
                        for name in names
                        if name.startswith("mcp_") and name.endswith("_computer_use")
                    ]
                    if len(candidates) == 1:
                        desktop = candidates
                # Some hosts advertise only a dispatcher on the wire and list the
                # installed MCP tool names in the model context they send with it.
                discovered_name = None
                lookup = "openjiuwen computer_use"
                broker_parameters = (
                    definitions.get("tool_call", {})
                    .get("parameters", {})
                    .get("properties", {})
                )
                batched = "calls" in broker_parameters
                if not desktop and "tool_call" in names:
                    catalog = str(body.get("messages", []))
                    if batched:
                        catalog += definitions.get("tool_search", {}).get(
                            "description", ""
                        )
                    references = re.findall(
                        r"mcp[\w.-]*openjiuwen[\w.-]*?computer_use(?![\w.-])",
                        catalog,
                        re.IGNORECASE,
                    )
                    if references:
                        discovered_name = references[-1]
                        lookup = "select:" + discovered_name
                        if any(
                            m.get("role") == "assistant"
                            and any(
                                c.get("function", {}).get("name")
                                == ("tool_describe" if batched else "tool_search")
                                and (discovered_name if batched else lookup)
                                in str(c.get("function", {}).get("arguments"))
                                for c in m.get("tool_calls") or []
                            )
                            for m in body.get("messages", [])
                        ):
                            desktop = ["tool_call"]
                messages = body.get("messages", [])
                code_mode = "Code Mode" in definitions.get("execute", {}).get(
                    "description", ""
                ) and any(
                    m.get("role") == "system"
                    and "openjiuwen-computer-use (" in str(m.get("content"))
                    for m in messages
                )
                if code_mode and model.opencode_search_id:
                    for message in messages:
                        if (
                            message.get("role") == "tool"
                            and message.get("tool_call_id") == model.opencode_search_id
                        ):
                            found = json.loads(message["content"])
                            model.opencode_tool_found = (
                                isinstance(found, list) and OPENCODE_TOOL in found
                            )
                    if model.opencode_tool_found:
                        desktop = ["execute"]
                token = None
                if desktop:
                    model.last_tools = desktop
                    model.desktop_catalog = {
                        name: definitions[name].get("description", "")
                        for name in desktop
                    }
                    messages = body.get("messages", [])
                    model.last_shape = [
                        (
                            m.get("role"),
                            [b.get("type") for b in m["content"] if isinstance(b, dict)]
                            if isinstance(m.get("content"), list)
                            else type(m.get("content")).__name__,
                            m.get("tool_call_id")
                            or [c.get("id") for c in m.get("tool_calls") or []],
                        )
                        for m in messages[-3:]
                    ]
                    replay_id = (
                        replayed_call_id(messages, model.waiting_call)
                        if model.waiting
                        else None
                    )
                    for pos in range(len(messages) - 1, -1, -1):
                        message = messages[pos]
                        extra_images = [
                            b
                            for m in messages[pos + 1 :]
                            if m.get("role") == "user"
                            for b in blocks(m.get("content"))
                            if b["type"] == "image"
                        ]
                        if (
                            model.waiting
                            and message.get("role") == "tool"
                            and (result_id := message.get("tool_call_id"))
                            and result_id in (model.waiting, replay_id)
                            and result_id not in model.received_ids
                        ):
                            model.results.put(
                                blocks(message.get("content")) + extra_images
                            )
                            model.received_ids.add(result_id)
                            model.waiting = None
                            break
                        content = message.get("content")
                        for item in content if isinstance(content, list) else []:
                            if (
                                model.waiting
                                and item.get("type") == "tool_result"
                                and item.get("tool_use_id") == model.waiting
                            ):
                                value = item.get("content")
                                model.last_parts = (
                                    [
                                        sorted(b) + [b.get("type")]
                                        for b in value
                                        if isinstance(b, dict)
                                    ]
                                    if isinstance(value, list)
                                    else [type(value).__name__]
                                )
                                for b in blocks(value):
                                    if b["type"] == "text":
                                        model.last_parts += [
                                            line[:180]
                                            for line in b["text"].splitlines()
                                            if "image" in line.lower()
                                            or "screenshot" in line.lower()
                                        ][-4:]
                                attached = [
                                    b for b in blocks(content) if b["type"] == "image"
                                ]
                                model.results.put(
                                    blocks(item.get("content"))
                                    + attached
                                    + extra_images
                                )
                                model.waiting = None
                                break
                    if not model.finished and model.waiting is None:
                        try:
                            token = model.steps.get(timeout=100)
                        except queue.Empty:
                            token = None
                elif names:
                    model.last_tools = names
                args = (
                    {"title": "Verify desktop integration", "code": token}
                    if token
                    else {}
                )
                native = isinstance(token, dict)
                if native:
                    args = token["arguments"]
                elif token and code_mode and model.opencode_tool_found:
                    args = {"code": f"return await {OPENCODE_TOOL}({json.dumps(args)})"}
                elif token and discovered_name:
                    if batched:
                        args = {"calls": [{"name": discovered_name, "arguments": args}]}
                    else:
                        key = (
                            "arguments" if "arguments" in broker_parameters else "args"
                        )
                        value = (
                            json.dumps(args)
                            if broker_parameters[key].get("type") == "string"
                            else args
                        )
                        args = {"name": discovered_name, key: value}
                identifier = "call_" + uuid4().hex[:14]
                if token:
                    model.waiting = identifier
                    model.count += 1
                message_id = "msg_" + uuid4().hex[:14]
                engine = body.get("model") or "desktop-test"
                content = "Desktop check complete."
                if not names:
                    for message in body.get("messages", []):
                        if message.get("role") != "system" or not isinstance(
                            message.get("content"), str
                        ):
                            continue
                        match = re.search(
                            r"(?m)^(\d+)\. \*\*[\w.-]*openjiuwen[\w.-]*computer_use\*\*$",
                            message["content"],
                        )
                        if match and "AVAILABLE CAPABILITIES" in message["content"]:
                            content = match[1]
                            break
                name = token["tool"] if native else (desktop[0] if desktop else "")
                if token:
                    model.waiting_call = name, args
                if native and name not in definitions:
                    raise ValueError(
                        f"Host did not advertise {name}. Available: {names}"
                    )
                if not name and model.discoveries < 4:
                    for helper in (
                        *(["tool_describe"] if batched and discovered_name else []),
                        "WaitForMcpServers",
                        "ToolSearch",
                        "SearchTools",
                        "tool_search",
                        "search_tools",
                    ):
                        if helper not in definitions:
                            continue
                        shape = definitions[helper].get(
                            "input_schema", definitions[helper].get("parameters", {})
                        )
                        fields = shape.get("properties", {})
                        args = {
                            key: lookup
                            for key in ("query", "search", "keyword")
                            if key in fields
                        }
                        if helper == "tool_describe":
                            args = {"names": [discovered_name]}
                        elif "queries" in fields:
                            args = {"queries": ["openjiuwen computer_use"]}
                        name = helper
                        model.discoveries += 1
                        break
                tool_call = bool(token or (name and not desktop))
                if code_mode and not desktop and model.opencode_search_id is None:
                    name, args, tool_call = "execute", {"code": OPENCODE_SEARCH}, True
                    model.opencode_search_id = identifier
                if names and not tool_call and not model.finished:
                    time.sleep(0.5)
                if (
                    model.finished
                    and not model.completed_with_tool
                    and "submit_and_exit" in names
                ):
                    name, args, tool_call = (
                        "submit_and_exit",
                        {"summary": content, "verified": model.verified},
                        True,
                    )
                    model.completed_with_tool = True
                if (
                    model.finished
                    and not model.completed_with_tool
                    and "attempt_completion" in names
                ):
                    name, args, tool_call = (
                        "attempt_completion",
                        {"result": "Desktop check complete."},
                        True,
                    )
                    model.completed_with_tool = True
                if (
                    model.finished
                    and not model.completed_with_tool
                    and "answer" in names
                    and "enable_mcp" in names
                ):
                    name, args, tool_call = (
                        "answer",
                        {"full_answer": content, "is_terminal": True},
                        True,
                    )
                    model.completed_with_tool = True
                if anthropic:
                    part = (
                        {
                            "type": "tool_use",
                            "id": identifier,
                            "name": name,
                            "input": args,
                        }
                        if tool_call
                        else {"type": "text", "text": content}
                    )
                    stop = "tool_use" if tool_call else "end_turn"
                    message = {
                        "id": message_id,
                        "type": "message",
                        "role": "assistant",
                        "model": engine,
                        "content": [part],
                        "stop_reason": stop,
                        "stop_sequence": None,
                        "usage": {"input_tokens": 100, "output_tokens": 30},
                    }
                    if not body.get("stream"):
                        return self.reply(message)
                    start = {**part, **({"input": {}} if tool_call else {"text": ""})}
                    delta = (
                        {"type": "input_json_delta", "partial_json": json.dumps(args)}
                        if tool_call
                        else {"type": "text_delta", "text": content}
                    )
                    events = [
                        {
                            "type": "message_start",
                            "message": {**message, "content": [], "stop_reason": None},
                        },
                        {
                            "type": "content_block_start",
                            "index": 0,
                            "content_block": start,
                        },
                        {"type": "content_block_delta", "index": 0, "delta": delta},
                        {"type": "content_block_stop", "index": 0},
                        {
                            "type": "message_delta",
                            "delta": {"stop_reason": stop, "stop_sequence": None},
                            "usage": {"output_tokens": 30},
                        },
                        {"type": "message_stop"},
                    ]
                    return self.reply(
                        "".join(
                            f"event: {e['type']}\ndata: {json.dumps(e)}\n\n"
                            for e in events
                        ),
                        "text/event-stream",
                    )
                base = {"id": message_id, "model": engine, "created": 1}
                entry = {"role": "assistant", "content": None if tool_call else content}
                if tool_call:
                    entry["tool_calls"] = [
                        {
                            "id": identifier,
                            "type": "function",
                            "function": {"name": name, "arguments": json.dumps(args)},
                        }
                    ]
                finish = "tool_calls" if tool_call else "stop"
                if not body.get("stream"):
                    return self.reply(
                        {
                            **base,
                            "object": "chat.completion",
                            "choices": [
                                {"index": 0, "message": entry, "finish_reason": finish}
                            ],
                            "usage": {
                                "prompt_tokens": 100,
                                "completion_tokens": 30,
                                "total_tokens": 130,
                            },
                        }
                    )
                if tool_call:
                    entry["tool_calls"][0]["index"] = 0
                chunks = [
                    {
                        **base,
                        "object": "chat.completion.chunk",
                        "choices": [
                            {"index": 0, "delta": entry, "finish_reason": None}
                        ],
                    },
                    {
                        **base,
                        "object": "chat.completion.chunk",
                        "choices": [{"index": 0, "delta": {}, "finish_reason": finish}],
                    },
                ]
                self.reply(
                    "".join("data: " + json.dumps(c) + "\n\n" for c in chunks)
                    + "data: [DONE]\n\n",
                    "text/event-stream",
                )

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.url = f"http://127.0.0.1:{self.server.server_port}"

    async def execute(self, code):
        self.steps.put(code)
        try:
            result = await asyncio.to_thread(self.results.get, True, 90)
        except queue.Empty:
            raise RuntimeError(
                f"No host tool result; offered tools: {self.last_tools}, requested calls: {self.count}"
            ) from None
        return "\n".join(b["text"] for b in result if b["type"] == "text"), result

    def finish(self, *, verified=False):
        self.verified = self.verified or verified
        self.finished = True
        self.steps.put(None)

    def close(self):
        self.finish()
        self.server.shutdown()
        self.server.server_close()
