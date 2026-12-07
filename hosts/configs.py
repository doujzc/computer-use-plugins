"""Render each host's native configuration from one local stdio command."""

import base64
import html
import json
import os
import shutil
from pathlib import Path
from urllib.parse import quote, urlencode

NAME = "openjiuwen-computer-use"


def write_json(path, data):
    path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def render(directory, command, script):
    directory.mkdir(parents=True, exist_ok=True)
    run_script = ["run", "--no-config", "--no-project", "--script"]
    args = [*run_script, script]
    server = {"command": command, "args": args}
    wrapped = {"mcpServers": {NAME: server}}
    write_json(directory / "mcp.json", wrapped)
    write_json(
        directory / "workbuddy-web.json",
        {"mcpServers": {NAME: {**server, "args": [*args, "mcp-app-view"]}}},
    )
    write_json(
        directory / "cline.json",
        {
            "mcpServers": {
                NAME: {
                    # Cline uses cmd.exe on Windows. Keep installation paths
                    # in cwd so spaces and shell syntax never enter its command.
                    "cwd": str(Path(command).parent),
                    "command": os.path.join(".", Path(command).name),
                    "args": [
                        *run_script,
                        Path(script).name,
                        "local-image-reader",
                        "read_files",
                    ],
                }
            }
        },
    )
    write_json(
        directory / "vscode.json",
        {"servers": {NAME: {"type": "stdio", **server}}},
    )
    write_json(
        directory / "copilot-cli.json",
        {"mcpServers": {NAME: {"type": "local", **server, "tools": ["*"]}}},
    )
    write_json(
        directory / "opencode.json",
        {
            "$schema": "https://opencode.ai/config.json",
            "mcp": {
                NAME: {
                    "type": "local",
                    "command": [command, *args],
                    "enabled": True,
                    "timeout": 60000,
                }
            },
        },
    )
    write_json(
        directory / "openclaw-node.json",
        {"nodeHost": {"mcp": {"servers": {NAME: server}}}},
    )
    # JSON strings and flow arrays are valid in YAML, including paths containing backslashes or spaces.
    exe = json.dumps(command, ensure_ascii=False)
    argv = json.dumps(args, ensure_ascii=False)
    (directory / "hermes.yaml").write_text(
        f"mcp_servers:\n  {NAME}:\n    command: {exe}\n    args: {argv}\n",
        encoding="utf-8",
    )
    swarm_args = [*args, "local-image-reader", "read_file"]
    write_json(
        directory / "workswarm.json",
        {"mcpServers": {NAME: {"type": "stdio", **server, "args": swarm_args}}},
    )
    (directory / "jiuwenswarm.yaml").write_text(
        f"mcp:\n  servers:\n    - name: {NAME}\n      enabled: true\n      transport: stdio\n"
        f"      command: {exe}\n      args: {json.dumps(swarm_args, ensure_ascii=False)}\n",
        encoding="utf-8",
    )
    compact = json.dumps(server, separators=(",", ":"), ensure_ascii=False)
    b64 = base64.b64encode(compact.encode()).decode()
    vscode = "vscode:mcp/install?" + quote(
        json.dumps({"name": NAME, **server}, separators=(",", ":")), safe=""
    )
    urls = {
        "VS Code": vscode,
        "Cursor": "cursor://anysphere.cursor-deeplink/mcp/install?"
        + urlencode({"name": NAME, "config": b64}),
        "TRAE 中国版": "trae-cn://trae.ai-ide/mcp-import?"
        + urlencode({"type": "stdio", "name": NAME, "config": b64}),
    }
    items = "".join(
        f'<li><a href="{html.escape(url, quote=True)}">{label}</a></li>'
        for label, url in urls.items()
    )
    docs = "https://github.com/doujzc/computer-use-plugins/blob/main/hosts/README.md"
    (directory / "install.html").write_text(
        '<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>openJiuwen Computer Use</title>'
        "<style>body{font:16px/1.6 system-ui;max-width:44rem;margin:4rem auto;padding:0 1rem}</style>"
        f"<main><h1>openJiuwen Computer Use</h1><p>选择宿主，在打开的应用内确认安装。</p><ul>{items}</ul>"
        f'<p><a href="{docs}">其他宿主的安装说明</a> · <a href="mcp.json">本机 MCP 配置</a></p></main></html>',
        encoding="utf-8",
    )
    return wrapped


def configure_marketplace(root, wrapped, launcher):
    plugin = Path(root) / "plugins" / NAME
    server = wrapped["mcpServers"][NAME]
    # Agent Plugins accepts a PATH command or an executable contained in the plugin.
    # A host can copy the plugin to its own cache during installation.
    launcher = Path(launcher)
    local_launcher = plugin / ("uv.exe" if launcher.suffix == ".exe" else "uv")
    try:
        os.link(launcher.resolve(), local_launcher)
    except OSError:
        shutil.copy2(launcher, local_launcher)
    write_json(plugin / ".mcp.json", wrapped)
    write_json(
        plugin / "mcp.json",
        {
            "$schema": "https://agent-plugins.org/schemas/1.0.0/mcp.schema.json",
            "mcpServers": {
                NAME: {"type": "stdio", **server, "command": "./" + local_launcher.name}
            },
        },
    )
    write_json(plugin / "mcp_config.json", {"mcpServers": {"desktop": server}})
    write_json(
        plugin / "qwen-extension.json",
        {
            "name": NAME,
            "version": json.loads((plugin / "plugin.json").read_bytes())["version"],
            "mcpServers": {NAME: server},
        },
    )
