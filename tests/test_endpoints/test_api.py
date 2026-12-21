from __future__ import annotations

import asyncio
from typing import Any

from starlette.applications import Starlette
from starlette.routing import Router
from starlette.testclient import TestClient

from z8ter.endpoints.api import API
from z8ter.requests import Request
from z8ter.responses import JSONResponse, Response


class SampleAPI(API):
    def __init__(self) -> None:
        super().__init__()

    calls: list[str] = []

    @API.endpoint("GET", "/hello")
    async def hello(self, request: Any):
        self.calls.append("hello")
        return {"message": "hi"}

    @API.endpoint("POST", "/echo")
    async def echo(self, request: Any):
        data = await request.json()
        return {"data": data}


def test_api_collects_and_mounts_routes() -> None:
    mount = SampleAPI.build_mount()
    assert mount.path.startswith("/")
    assert len(mount.routes) == 2

    paths = {route.path: route for route in mount.routes}
    assert "/hello" in paths
    assert "GET" in paths["/hello"].methods
    assert "/echo" in paths
    assert "POST" in paths["/echo"].methods


def test_api_endpoints_execute() -> None:
    api = SampleAPI()

    result = asyncio.run(api.hello(None))  # type: ignore[arg-type]
    assert result == {"message": "hi"}

    class Request:
        async def json(self):
            return {"value": 42}

    result = asyncio.run(api.echo(Request()))  # type: ignore[arg-type]
    assert result == {"data": {"value": 42}}


class Items(API):
    __module__ = "endpoints.api.items"

    @API.endpoint("GET", "/")
    async def list_items(self, request: Request) -> JSONResponse:
        return JSONResponse({"items": []})

    @API.endpoint("POST", "/")
    async def create_item(self, request: Request) -> JSONResponse:
        return JSONResponse(await request.json(), status_code=201)

    @API.endpoint("GET", "/{item_id:int}")
    async def detail(self, request: Request) -> JSONResponse:
        return JSONResponse(request.path_params)

    @API.endpoint("HEAD", "/{item_id:int}")
    async def check(self, request: Request) -> Response:
        return Response(headers={"X-Item": str(request.path_params["item_id"])})


def test_mounted_api_dispatch_and_method_headers() -> None:
    app = Starlette(routes=[Items.build_mount()])
    assert str(app.url_path_for("detail", item_id=3)) == "/api/items/3"
    with TestClient(app) as client:
        assert client.get("/api/items/3").json() == {"item_id": 3}
        assert client.head("/api/items/3").headers["x-item"] == "3"
        assert client.head("/api/items/").headers["content-type"] == "application/json"
        created = client.post("/api/items/", json={"title": "paper"})
        assert created.status_code == 201
        assert created.json() == {"title": "paper"}

        rejected = client.put("/api/items/")
        assert rejected.status_code == 405
        assert rejected.headers["allow"] == "GET, HEAD, POST"
        assert client.put("/api/items/3").headers["allow"] == "GET, HEAD"


def test_method_headers_when_mounted_without_an_application() -> None:
    with TestClient(Router(routes=[Items.build_mount()])) as client:
        response = client.delete("/api/items/")
        assert response.status_code == 405
        assert response.headers["allow"] == "GET, HEAD, POST"


def test_mount_only_trims_the_exact_endpoints_segment() -> None:
    class Catalog(API):
        __module__ = "endpoints_v2.catalog"

    assert Catalog.build_mount().path == "/endpoints_v2/catalog"
