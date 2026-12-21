from __future__ import annotations

from starlette.applications import Starlette
from starlette.exceptions import HTTPException
from starlette.routing import Route
from starlette.testclient import TestClient

from z8ter.core import Z8ter
from z8ter.errors import register_exception_handlers


async def _trigger_http(request):
    raise HTTPException(status_code=418, detail="teapot")


async def _trigger_server(request):
    raise RuntimeError("boom")


def test_error_handlers_return_json_payloads() -> None:
    routes = [
        Route("/http", _trigger_http),
        Route("/server", _trigger_server),
    ]
    starlette_app = Starlette(routes=routes)

    register_exception_handlers(Z8ter(starlette_app=starlette_app, debug=False))
    client = TestClient(starlette_app, raise_server_exceptions=False)

    resp = client.get("/http")
    assert resp.status_code == 418
    assert resp.json() == {"ok": False, "error": {"message": "teapot"}}

    resp = client.get("/server")
    assert resp.status_code == 500
    assert resp.json() == {"ok": False, "error": {"message": "Internal server error"}}


def test_http_exception_preserves_headers_and_escapes_html() -> None:
    async def restricted(request):
        raise HTTPException(401, "A & B", headers={"WWW-Authenticate": "Bearer"})

    app = Starlette(routes=[Route("/", restricted)])
    register_exception_handlers(Z8ter(starlette_app=app))
    with TestClient(app) as client:
        response = client.get("/", headers={"Accept": "text/html"})
        assert response.headers["WWW-Authenticate"] == "Bearer"
        assert "A &amp; B" in response.text
        response = client.get("/")
        assert response.headers["WWW-Authenticate"] == "Bearer"
        assert response.json()["error"]["message"] == "A & B"
        assert "GET" in client.post("/").headers["Allow"]


def test_empty_statuses_do_not_receive_an_error_body() -> None:
    async def empty(request):
        raise HTTPException(request.path_params["code"], headers={"ETag": '"v1"'})

    app = Starlette(routes=[Route("/{code:int}", empty)])
    register_exception_handlers(Z8ter(starlette_app=app))
    with TestClient(app) as client:
        for code in (204, 304):
            response = client.get(f"/{code}")
            assert response.status_code == code
            assert response.headers["ETag"] == '"v1"'
            assert response.content == b""
