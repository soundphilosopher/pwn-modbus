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

from .. import config

log = logging.getLogger("pwn_modbus.hmi")

STATIC_DIR = Path(__file__).parent / "static"

app = FastAPI(title="pwn-modbus HMI")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/")
async def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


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
