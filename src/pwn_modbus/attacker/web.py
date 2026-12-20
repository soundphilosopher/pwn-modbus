"""The attacker's terminal — a browser front-end that runs *real* attacks.

A deliberately theatrical hacker console (ASCII banner, fake ``nmap``/Shodan recon, a
``pwn-modbus <ip>`` "framework" boot) whose ``run <device> <command>`` actually executes the
existing :mod:`pwn_modbus.attacker` scenarios over Modbus — so the HMI reacts live. It is the
browser-driven replacement for the old ``tools/attack.py`` wrapper.

It belongs on the attacker side of the lab: served from the attacker container, which can
reach the PLCs only when the ``docker-compose.exposed.yml`` overlay is applied. Without the
overlay a ``run`` simply fails to connect — the segmentation lesson, demonstrated live.

Everything here targets this lab's own simulated PLCs. Using it against hardware you do not
own and have permission to test is illegal.
"""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import AsyncIterator
from pathlib import Path

import uvicorn
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.responses import Response
from starlette.types import Scope

from .. import config
from . import catalog

log = logging.getLogger("pwn_modbus.attacker.web")

STATIC_DIR = Path(__file__).parent / "static"
NO_CACHE = "no-cache"

# Numeric flags the per-scenario argparsers accept. Browser-supplied extras must be one of
# these (immediately followed by a number) or a bare number — nothing else reaches argv.
# argv is passed straight to execvp (never a shell), so this is defence in depth, not the
# only thing standing between input and a shell.
ALLOWED_FLAGS = frozenset(
    {"--pct", "--vmax", "--temp", "--export-w", "--factor", "--level", "--freq", "--amps"}
)


class RevalidatingStaticFiles(StaticFiles):
    """Static files that must be revalidated against the server before reuse."""

    async def get_response(self, path: str, scope: Scope) -> Response:
        response = await super().get_response(path, scope)
        response.headers["Cache-Control"] = NO_CACHE
        return response


app = FastAPI(title="pwn-modbus attacker terminal")
app.mount("/static", RevalidatingStaticFiles(directory=STATIC_DIR), name="static")


@app.get("/")
async def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html", headers={"Cache-Control": NO_CACHE})


@app.get("/devices")
async def devices() -> dict:
    """The target catalogue, with the fabricated recon IPs the terminal narrates."""
    return {
        "exposed_ip": catalog.EXPOSED_HOST_IP,
        "aliases": catalog.ALIASES,
        "devices": [
            {
                "name": name,
                "service": service,
                "ip": catalog.FAKE_IPS.get(name, ""),
                "blurb": blurb,
                "scenarios": catalog.PATHS[name],
            }
            for name, (service, blurb) in catalog.DEVICES.items()
        ],
    }


@app.get("/commands")
async def commands() -> dict:
    """Every scenario, grouped by device, with its friendly blurb."""
    return {
        "commands": [
            {"scenario": s, "device": catalog.SCENARIO_DEVICE[s], "blurb": catalog.BLURBS.get(s, "")}
            for s in catalog.SCENARIO_DEVICE
        ]
    }


def _clean_extra(extra: list[str]) -> list[str] | None:
    """Return a safe extra-args list, or None if anything is not a known flag or a number."""
    out: list[str] = []
    for tok in extra:
        if tok in ALLOWED_FLAGS:
            out.append(tok)
            continue
        try:
            float(tok)
        except ValueError:
            return None
        out.append(tok)
    return out


async def run_scenario(argv: list[str]) -> AsyncIterator[dict]:
    """Spawn ``pwn-attacker`` and yield line/end/error events as it runs.

    Isolated so tests can monkeypatch it with a canned async generator (no real Modbus).
    """
    try:
        proc = await asyncio.create_subprocess_exec(
            *argv,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
        )
    except OSError as exc:
        yield {"type": "error", "text": f"could not launch attacker: {exc}"}
        return
    assert proc.stdout is not None
    async for raw in proc.stdout:
        yield {"type": "line", "text": raw.decode("utf-8", "replace").rstrip("\n")}
    code = await proc.wait()
    yield {"type": "end", "code": code}


@app.websocket("/run")
async def ws_run(socket: WebSocket) -> None:
    await socket.accept()
    try:
        while True:
            req = json.loads(await socket.receive_text())
            device = catalog.resolve_device(str(req.get("device", "")))
            scenario = str(req.get("scenario", ""))
            extra_raw = req.get("extra") or []
            extra = _clean_extra([str(x) for x in extra_raw])

            if scenario not in catalog.SCENARIO_DEVICE:
                await socket.send_text(json.dumps(
                    {"type": "error", "text": f"unknown command: {scenario!r}"}))
                continue
            if device is None or catalog.SCENARIO_DEVICE[scenario] != device:
                await socket.send_text(json.dumps(
                    {"type": "error",
                     "text": f"{scenario!r} does not target device {req.get('device')!r}"}))
                continue
            if extra is None:
                await socket.send_text(json.dumps(
                    {"type": "error", "text": "arguments must be numeric flags or values"}))
                continue

            argv = catalog.build_argv(scenario, extra, mode=config.ATTACKER_MODE)
            await socket.send_text(json.dumps({"type": "start", "argv": argv}))
            async for event in run_scenario(argv):
                await socket.send_text(json.dumps(event))
    except WebSocketDisconnect:
        return


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    uvicorn.run(app, host=config.ATTACKER_WEB_BIND, port=config.ATTACKER_WEB_PORT)


if __name__ == "__main__":
    main()
