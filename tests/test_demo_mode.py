"""The public demo mode: configuration checks, the public-origin boundary, limits and short retention."""

import asyncio
import time
from http.client import HTTPConnection

import pytest
from conftest import StubModels, serve

from backend.api.app import Runtime, create_app
from backend.api.limits import VisitorLimiter
from backend.settings import ROOT, ServiceConfig, load_config
from backend.store.store import Store, StoreError


def test_only_demo_mode_may_listen_publicly_and_it_needs_an_https_origin():
    assert load_config({}).mode == "local"
    with pytest.raises(RuntimeError, match="demo"):
        load_config({"SHELF_HOST": "0.0.0.0"})
    with pytest.raises(RuntimeError, match="SHELF_PUBLIC_ORIGIN"):
        load_config({"SHELF_MODE": "demo"})
    with pytest.raises(RuntimeError, match="https"):
        load_config({"SHELF_MODE": "demo", "SHELF_PUBLIC_ORIGIN": "http://shelf.example.org"})
    with pytest.raises(RuntimeError, match="scheme and host"):
        load_config({"SHELF_MODE": "demo", "SHELF_PUBLIC_ORIGIN": "https://shelf.example.org/app"})
    with pytest.raises(RuntimeError, match="local or demo"):
        load_config({"SHELF_MODE": "staging"})
    demo = load_config({"SHELF_MODE": "demo", "SHELF_HOST": "0.0.0.0",
                        "SHELF_PUBLIC_ORIGIN": "https://shelf.example.org/"})
    assert (demo.public_origin, demo.public_host, demo.record_ttl, demo.detector_profile) == (
        "https://shelf.example.org", "shelf.example.org", 1800, "fast")


def test_the_visitor_limiter_counts_per_address_within_its_window():
    limiter = VisitorLimiter(limit=2, window=600, max_clients=2)
    limiter.admit("a", now=0)
    limiter.admit("a", now=10)
    with pytest.raises(StoreError) as refused:
        limiter.admit("a", now=20)
    assert (refused.value.status, refused.value.retry_after) == (429, 580)
    limiter.admit("a", now=601)  # the first start has left the window
    limiter.admit("b", now=0)
    limiter.admit("c", now=0)
    assert list(limiter.starts) == ["b", "c"]  # oldest address forgotten to bound memory


def call(port, path, host, method="GET", body=None, headers=None):
    connection = HTTPConnection("127.0.0.1", port, timeout=10)
    try:
        connection.request(method, path, body=body, headers={"Host": host, **(headers or {})})
        response = connection.getresponse()
        return response.status, dict(response.getheaders()), response.read()
    finally:
        connection.close()


def test_the_demo_serves_only_its_public_origin_with_secure_cookies_and_limits(tmp_path):
    config = ServiceConfig(mode="demo", public_origin="https://shelf.example.org", state_dir=tmp_path,
                           preview_ttl=1800, record_ttl=1800, starts_per_visitor=1, sweep_seconds=60)
    app = create_app(tmp_path / "demo.sqlite3", StubModels(ROOT / "models", 1, "fast"), config)
    server, thread, listener = serve(app)
    port = listener.getsockname()[1]
    try:
        assert call(port, "/health/live", "127.0.0.1:8030")[0] == 200  # the container's own health check
        assert call(port, "/api/v1/catalog", "127.0.0.1:8030")[0] == 403
        status, headers, _ = call(port, "/api/v1/session", "shelf.example.org")
        assert status == 204
        assert "Secure" in headers["set-cookie"]
        assert headers["strict-transport-security"].startswith("max-age=")
        cookie = headers["set-cookie"].split(";")[0]
        start = '{"detector": "brightness-v1", "sample": "glare"}'
        json_headers = {"Content-Type": "application/json", "Cookie": cookie, "Origin": "https://shelf.example.org"}
        assert call(port, "/api/v1/shelf-inspections", "shelf.example.org", "POST", start, json_headers)[0] == 202
        status, headers, body = call(port, "/api/v1/shelf-inspections", "shelf.example.org", "POST", start,
                                     json_headers)
        assert (status, b"visitor-limit" in body) == (429, True)
        assert int(headers["retry-after"]) > 0
        foreign = {**json_headers, "Origin": "https://attacker.example"}
        assert call(port, "/api/v1/shelf-inspections", "shelf.example.org", "POST", start, foreign)[0] == 403
    finally:
        server.should_exit = True
        thread.join(5)
        listener.close()


def test_an_analysis_that_runs_too_long_is_failed_and_blocks_new_work_until_it_stops(tmp_path, monkeypatch):
    store = Store(tmp_path / "state.sqlite3", 1800, 1800)
    store.initialize()
    runtime = Runtime(store, StubModels(ROOT / "models", 1, "fast"), ServiceConfig(analysis_timeout=0.05))

    def slow(*_args, **_kwargs):
        time.sleep(0.3)
        return {"frames": []}, {}

    monkeypatch.setattr("backend.api.app.analyze", slow)
    inspection_id = store.create("t" * 43)
    runtime.busy = True
    asyncio.run(runtime.finish(inspection_id, [], "brightness-v1", "glare"))
    assert store.read("t" * 43, inspection_id)["error"] == "analysis-timeout"
    assert runtime.busy is False


def test_demo_records_and_previews_expire_at_thirty_minutes(tmp_path, monkeypatch):
    config = load_config({"SHELF_MODE": "demo", "SHELF_PUBLIC_ORIGIN": "https://shelf.example.org"})
    app = create_app(tmp_path / "demo.sqlite3", config=config)
    store = app.state.runtime.store
    owner = "a" * 43
    store.initialize()
    monkeypatch.setattr("backend.store.store.time", lambda: 10_000)
    inspection_id = store.create(owner)
    store.ready(inspection_id, {"frames": []}, {("before", "source"): b"preview"})
    monkeypatch.setattr("backend.store.store.time", lambda: 11_799)
    assert store.read(owner, inspection_id)["status"] == "ready"
    assert store.image(owner, inspection_id, "before", "source") == b"preview"
    monkeypatch.setattr("backend.store.store.time", lambda: 11_800)
    with pytest.raises(StoreError) as expired:
        store.read(owner, inspection_id)
    assert expired.value.status == 404
    with pytest.raises(StoreError) as preview:
        store.image(owner, inspection_id, "before", "source")
    assert preview.value.status == 404
    store.purge()
    with store.connect() as database:
        assert database.execute("SELECT count(*) FROM inspection").fetchone()[0] == 0
        assert database.execute("SELECT count(*) FROM preview").fetchone()[0] == 0
