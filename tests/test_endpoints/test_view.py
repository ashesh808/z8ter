from __future__ import annotations

from pathlib import Path

import pytest
from starlette.testclient import TestClient

import z8ter
from z8ter.builders.app_builder import AppBuilder
from z8ter.endpoints.helpers import load_props, render
from z8ter.endpoints.view import View
from z8ter.requests import Request
from z8ter.responses import Response


class Derived(View):
    pass


def test_view_derives_page_id_from_module_name() -> None:
    assert Derived._page_id == Derived.__module__


def test_view_render_injects_context_and_content() -> None:
    builder = AppBuilder()
    builder.use_config(".env")
    builder.use_templating()
    builder.use_vite()
    builder.use_errors()
    app = builder.build(debug=False)

    client = TestClient(app.starlette_app)
    response = client.get("/")

    assert response.status_code == 200
    assert "Z8ter" in response.text
    assert response.context["page_id"] == "index"
    assert "page_content" in response.context


def test_render_uses_the_serving_apps_templates_and_content(tmp_path: Path) -> None:
    class Preview(View):
        __module__ = "endpoints.views.preview"

        async def get(self, request: Request) -> Response:
            return self.render(
                request,
                "preview.jinja",
                status_code=202,
                headers={"Cache-Control": "no-store"},
            )

    def build_client(name: str) -> TestClient:
        root = tmp_path / name
        (root / "templates").mkdir(parents=True)
        (root / "templates" / "preview.jinja").write_text(
            name + " {{ url_for('Preview') }} {{ page_content.title }}"
        )
        (root / "content").mkdir()
        (root / "content" / "preview.yaml").write_text(f"title: {name} content")
        z8ter.set_app_dir(root)
        builder = AppBuilder()
        builder.add_routes(f"/{name}", Preview)
        builder.use_templating()
        return TestClient(builder.build())

    first = build_client("first")
    second = build_client("second")
    response = first.get("/first")
    assert response.status_code == 202
    assert response.headers["cache-control"] == "no-store"
    assert response.text == "first /first first content"
    assert second.get("/second").text == "second /second second content"


def test_render_without_a_request(tmp_path: Path) -> None:
    (tmp_path / "templates").mkdir()
    (tmp_path / "templates" / "note.jinja").write_text("Hello {{ name }}")
    z8ter.set_app_dir(tmp_path)
    response = render("note.jinja", {"name": "Z8ter"})
    assert response.body == b"Hello Z8ter"
    assert response.headers["content-type"].startswith("text/html")


@pytest.mark.parametrize("content", ["false", "[]", '[["title", "text"]]'])
def test_load_props_rejects_non_mapping_content(tmp_path: Path, content: str) -> None:
    (tmp_path / "page.json").write_text(content)
    with pytest.raises(ValueError, match=r"mapping.*page\.json"):
        load_props("page", base=tmp_path)
