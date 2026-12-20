"""Tests for the HMI web app — static-asset cache behaviour."""

from __future__ import annotations

from fastapi.testclient import TestClient

from pwn_modbus.hmi.app import app

client = TestClient(app)


def test_static_assets_must_revalidate():
    # app.js, gauge.js (imported as a module) and style.css must not be served stale
    # after a rebuild — the browser is told to revalidate every load.
    for asset in ("app.js", "gauge.js", "style.css"):
        r = client.get(f"/static/{asset}")
        assert r.status_code == 200, asset
        assert "no-cache" in r.headers.get("cache-control", ""), asset


def test_index_must_revalidate():
    r = client.get("/")
    assert r.status_code == 200
    assert "no-cache" in r.headers.get("cache-control", "")


def test_unchanged_asset_returns_304():
    # With a matching ETag the server should answer 304, so revalidation stays cheap.
    first = client.get("/static/app.js")
    etag = first.headers.get("etag")
    assert etag
    second = client.get("/static/app.js", headers={"If-None-Match": etag})
    assert second.status_code == 304
