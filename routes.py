from __future__ import annotations

from aiohttp import web
from server import PromptServer

from .credentials import credential_health

_LOOPBACK_REMOTES = frozenset({"127.0.0.1", "::1"})


@PromptServer.instance.routes.get("/minimax_h3/health")
async def minimax_h3_health(request: web.Request) -> web.Response:
    if request.remote not in _LOOPBACK_REMOTES:
        return web.json_response(
            {"type": "/errors/forbidden", "title": "Loopback access only"},
            status=403,
            headers={"Cache-Control": "no-store"},
        )
    return web.json_response(
        credential_health(),
        headers={"Cache-Control": "no-store"},
    )
