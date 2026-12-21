from __future__ import annotations

import z8ter
from z8ter.route_builders import (
    build_file_route,
    build_routes_from_apis,
    build_routes_from_pages,
)


def test_build_routes_from_pages_discovers_index_view() -> None:
    routes = build_routes_from_pages()
    assert any(route.endpoint.__name__ == "Index" for route in routes)
    assert any(route.path == "/" for route in routes)


def test_build_routes_from_apis_discovers_api_mounts() -> None:
    mounts = build_routes_from_apis()
    prefixes = {mount.path for mount in mounts}
    assert "/api/hello" in prefixes
    assert "/api/auth" in prefixes


def test_build_file_route_mounts_static_directory() -> None:
    mount = build_file_route()
    if z8ter.STATIC_PATH.exists():
        assert mount is not None
        assert mount.path == "/static"
    else:  # pragma: no cover - repository always ships static, but keep safety
        assert mount is None


def test_discovery_orders_specific_views_and_ignores_imports(tmp_path, monkeypatch):
    from starlette.testclient import TestClient

    from z8ter.builders import app_builder
    from z8ter.builders.app_builder import AppBuilder

    package = tmp_path / "book_views"
    package.mkdir()
    (package / "__init__.py").touch()
    (package / "a.py").write_text("""
from z8ter.endpoints.view import View
from z8ter.responses import PlainTextResponse

class Fallback(View):
    path = "/{rest:path}"
    async def get(self, request):
        return PlainTextResponse("fallback")

class Book(Fallback):
    path = "/books/{slug}"

class Numbered(Fallback):
    path = "/books/{id:int}"
""")
    (package / "index.py").write_text("""
from .a import Fallback
class First(Fallback):
    path = None
class Second(Fallback):
    path = None
""")
    (package / "new.py").write_text("""
from .a import Book
class New(Book):
    path = "/books/new"
""")
    monkeypatch.syspath_prepend(str(tmp_path))
    pages = build_routes_from_pages("book_views")
    assert [page.path for page in pages] == [
        "/",
        "/second",
        "/books/new",
        "/books/{id:int}",
        "/books/{slug}",
        "/{rest:path}",
    ]
    monkeypatch.setattr(app_builder, "build_routes_from_pages", lambda: pages)
    builder = AppBuilder()
    builder.use_health_check()
    with TestClient(builder.build()) as client:
        assert client.get("/health").json()["status"] == "healthy"
        assert client.get("/api/hello/").headers["content-type"] == "application/json"
        assert client.get("/other/path").text == "fallback"


def test_nested_apis_precede_parent_and_do_not_remount_imports(tmp_path, monkeypatch):
    package = tmp_path / "book_api"
    (package / "books").mkdir(parents=True)
    (package / "__init__.py").touch()
    (package / "catalog.py").write_text("""
from z8ter.endpoints.api import API
from starlette.routing import Mount
class Books(API):
    @classmethod
    def build_mount(cls):
        return Mount("/book_api/books", routes=[])
""")
    (package / "books" / "reports.py").write_text(
        "from z8ter.endpoints.api import API\nclass Reports(API): pass"
    )
    (package / "imports.py").write_text("from .catalog import Books")
    monkeypatch.syspath_prepend(str(tmp_path))
    mounts = build_routes_from_apis("book_api")
    assert [mount.path for mount in mounts] == [
        "/book_api/books/reports",
        "/book_api/books",
    ]
