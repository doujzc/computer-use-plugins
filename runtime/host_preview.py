"""Offer a host-managed PiP view to an MCP Apps Web host that omits capability lists."""

from importlib.resources import files
from pathlib import Path

from computer_use_mcp.preview.resources import UI_URI
from mcp import types


def configure(host):
    handlers = host.server.request_handlers
    list_tools = handlers[types.ListToolsRequest]
    read_resource = handlers[types.ReadResourceRequest]
    player = files("computer_use_mcp.preview").joinpath("player.js").read_text("utf-8")
    bridge = Path(__file__).with_suffix(".js").read_text("utf-8")
    page = (
        '<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" '
        'content="width=device-width,initial-scale=1"><style>body{margin:0}</style></head>'
        f'<body><script type="module">{player}\n{bridge}</script></body></html>'
    )

    async def catalog(request):
        response = await list_tools(request)
        for tool in response.root.tools:
            if tool.name == "computer_use":
                meta = tool.meta or {}
                tool.meta = {
                    **meta,
                    "ui": {**meta.get("ui", {}), "resourceUri": UI_URI},
                }
        return response

    async def resource(request):
        response = await read_resource(request)
        if str(request.params.uri) == UI_URI:
            for item in response.root.contents:
                if (
                    isinstance(item, types.TextResourceContents)
                    and str(item.uri) == UI_URI
                ):
                    item.text = page
        return response

    handlers[types.ListToolsRequest] = catalog
    handlers[types.ReadResourceRequest] = resource
