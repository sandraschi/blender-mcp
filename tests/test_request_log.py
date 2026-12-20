"""GET /api/v1/request-log: the CUA smoke test's backend-receipt oracle."""

from starlette.applications import Starlette
from starlette.responses import PlainTextResponse
from starlette.routing import Route
from starlette.testclient import TestClient

from blender_mcp import request_log
from blender_mcp.request_log import RequestLogMiddleware, request_log_endpoint


def _client() -> TestClient:
    app = Starlette(
        routes=[
            Route("/ping", lambda r: PlainTextResponse("pong")),
            Route("/api/v1/request-log", request_log_endpoint),
        ]
    )
    app.add_middleware(RequestLogMiddleware)
    return TestClient(app)


def test_records_requests_with_status_and_origin():
    c = _client()
    before = c.get("/api/v1/request-log").json()["count"]
    c.get("/ping", headers={"Origin": "http://tauri.localhost"})
    c.get("/missing")
    data = c.get("/api/v1/request-log").json()
    assert data["count"] == before + 3  # the first log read is counted too
    last = data["requests"][-3:]
    assert [e["path"] for e in last] == ["/api/v1/request-log", "/ping", "/missing"]
    assert last[1]["status"] == 200 and last[1]["origin"] == "http://tauri.localhost"
    assert last[2]["status"] == 404


def test_count_keeps_growing_after_ring_buffer_wraps():
    c = _client()
    for _ in range(request_log._REQUEST_LOG.maxlen + 5):
        c.get("/ping")
    first = c.get("/api/v1/request-log").json()
    c.get("/ping")
    second = c.get("/api/v1/request-log").json()
    assert len(second["requests"]) == request_log._REQUEST_LOG.maxlen
    assert second["count"] - first["count"] == 2


def test_origin_filter():
    c = _client()
    c.get("/ping", headers={"Origin": "http://tauri.localhost"})
    data = c.get("/api/v1/request-log", params={"origin_contains": "TAURI"}).json()
    assert data["count"] == len(data["requests"]) >= 1
    assert all("tauri" in e["origin"] for e in data["requests"])


def test_registered_on_the_server_app():
    from blender_mcp.server import asgi_app

    c = TestClient(asgi_app)
    assert c.get("/api/v1/request-log").status_code == 200
