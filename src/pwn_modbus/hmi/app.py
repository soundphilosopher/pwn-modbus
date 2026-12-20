"""The HMI (control-management) web app.

A FastAPI app that serves a dark SCADA-style dashboard. It talks only to the ICS
gateway over HTTP/JSON (never Modbus): a WebSocket pushes live telemetry to the
browser, and config changes are forwarded to the gateway, which translates them into
Modbus writes to the PLC.
"""

from __future__ import annotations

import asyncio
import json
import logging
from pathlib import Path

import httpx
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.responses import Response
from starlette.types import Scope

from .. import config

log = logging.getLogger("pwn_modbus.hmi")

STATIC_DIR = Path(__file__).parent / "static"

# Browsers cache /static/app.js, gauge.js and style.css by default, so a rebuilt asset
# can keep serving stale after an update (e.g. a new device panel that doesn't appear
# until a hard refresh). "no-cache" doesn't forbid caching — it forces the browser to
# revalidate on every load; Starlette answers with 304 when the file is unchanged
# (ETag/Last-Modified) and 200 with the new bytes the moment it changes. This busts the
# ES-module import of gauge.js too, which a versioned query string on the <script> tag
# would miss.
NO_CACHE = "no-cache"


class RevalidatingStaticFiles(StaticFiles):
    """Static files that must be revalidated against the server before reuse."""

    async def get_response(self, path: str, scope: Scope) -> Response:
        response = await super().get_response(path, scope)
        response.headers["Cache-Control"] = NO_CACHE
        return response


app = FastAPI(title="pwn-modbus HMI")
app.mount("/static", RevalidatingStaticFiles(directory=STATIC_DIR), name="static")


@app.get("/")
async def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html", headers={"Cache-Control": NO_CACHE})


@app.post("/config")
async def set_config(payload: dict) -> dict:
    async with httpx.AsyncClient(timeout=5.0) as client:
        resp = await client.post(f"{config.GATEWAY_URL}/config", json=payload)
        return {"status": resp.status_code, "body": resp.json()}


@app.websocket("/ws")
async def ws(socket: WebSocket) -> None:
    await socket.accept()
    async with httpx.AsyncClient(timeout=5.0) as client:
        try:
            while True:
                try:
                    resp = await client.get(f"{config.GATEWAY_URL}/telemetry")
                    data = resp.json() if resp.status_code == 200 else {"error": resp.text}
                except httpx.HTTPError as exc:
                    data = {"error": f"gateway unreachable: {exc}"}
                await socket.send_text(json.dumps(data))
                await asyncio.sleep(config.HMI_PUSH_S)
        except WebSocketDisconnect:
            return
