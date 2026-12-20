"""Tests for the attacker terminal backend — catalogue endpoints and the /run stream.

The WebSocket test monkeypatches the subprocess runner with a canned async generator, so
nothing here touches Modbus or spawns a real process.
"""

from __future__ import annotations

from collections.abc import AsyncIterator

from fastapi.testclient import TestClient

from pwn_modbus.attacker import web

client = TestClient(web.app)


def test_devices_endpoint_lists_the_catalogue():
    body = client.get("/devices").json()
    names = {d["name"] for d in body["devices"]}
    assert "ev-charger" in names
    assert body["exposed_ip"]
    assert body["aliases"]["evse"] == "ev-charger"
    ev = next(d for d in body["devices"] if d["name"] == "ev-charger")
    assert "evse-overload" in ev["scenarios"]
    assert ev["ip"]


def test_commands_endpoint_lists_every_scenario_with_a_device():
    body = client.get("/commands").json()
    scenarios = {c["scenario"] for c in body["commands"]}
    assert "evse-overload" in scenarios
    for c in body["commands"]:
        assert c["device"]


def test_clean_extra_accepts_flags_and_numbers_rejects_junk():
    assert web._clean_extra(["--amps", "10"]) == ["--amps", "10"]
    assert web._clean_extra(["6"]) == ["6"]
    assert web._clean_extra(["; rm -rf /"]) is None
    assert web._clean_extra(["--sneaky"]) is None


def _fake_run(*events):
    async def runner(argv: list[str]) -> AsyncIterator[dict]:
        for ev in events:
            yield ev

    return runner


def test_run_streams_backend_output(monkeypatch):
    monkeypatch.setattr(
        web,
        "run_scenario",
        _fake_run({"type": "line", "text": "pwned"}, {"type": "end", "code": 0}),
    )
    with client.websocket_connect("/run") as ws:
        ws.send_json({"device": "ev-charger", "scenario": "evse-overload", "extra": []})
        assert ws.receive_json() == {"type": "start", "argv": web.catalog.build_argv(
            "evse-overload", [], mode=web.config.ATTACKER_MODE)}
        assert ws.receive_json() == {"type": "line", "text": "pwned"}
        assert ws.receive_json() == {"type": "end", "code": 0}


def test_run_rejects_unknown_scenario():
    with client.websocket_connect("/run") as ws:
        ws.send_json({"device": "ev-charger", "scenario": "nope", "extra": []})
        msg = ws.receive_json()
        assert msg["type"] == "error"


def test_run_rejects_scenario_device_mismatch():
    with client.websocket_connect("/run") as ws:
        # freeze is a heat-pump scenario, not an EV-charger one.
        ws.send_json({"device": "ev-charger", "scenario": "freeze", "extra": []})
        msg = ws.receive_json()
        assert msg["type"] == "error"


def test_run_rejects_non_numeric_extra(monkeypatch):
    with client.websocket_connect("/run") as ws:
        ws.send_json({"device": "ev-charger", "scenario": "evse-throttle", "extra": ["evil"]})
        msg = ws.receive_json()
        assert msg["type"] == "error"
