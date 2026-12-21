"""Endpoint utilities for rendering templates and loading page content.

This module provides helpers to:
  - Render a Jinja template into a Starlette `Response`.
  - Load structured JSON or YAML content for a page, keyed by `page_id`.

Conventions:
  - Content files live under BASE_DIR/content/.
  - Templates are resolved via the app's Jinja2 environment.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import yaml
from starlette.datastructures import State
from starlette.templating import Jinja2Templates

import z8ter
from z8ter.requests import Request
from z8ter.responses import HTMLResponse, Response

logger = logging.getLogger("z8ter")


def _get_contents_path() -> Path:
    """Return the content directory path, resolved dynamically."""
    return z8ter.BASE_DIR / "content"


def _app_state(request: Request | None) -> State | None:
    """Look up the serving app, allowing standalone or mocked requests."""
    if isinstance(request, Request) and "app" in request.scope:
        return getattr(request.app, "state", None)
    return None


def render(
    template_name: str,
    context: dict[str, Any] | None = None,
    *,
    status_code: int = 200,
    headers: Mapping[str, str] | None = None,
) -> Response:
    """Render HTML with the serving application's Jinja environment.

    Args:
        template_name: Path to the Jinja template, relative to templates dir.
        context: Template context variables. May be None.
        status_code: HTTP status for the rendered page.
        headers: Additional HTTP response headers.

    Returns:
        A Starlette template response when a request is supplied, or an
        HTML response for standalone templates without request processors.

    """
    context = {} if context is None else context
    request = context.get("request")
    services = getattr(_app_state(request), "services", {})
    templates: Jinja2Templates = services.get("templates") or z8ter.get_templates()
    if request is None:
        html = templates.get_template(template_name).render(context)
        return HTMLResponse(html, status_code=status_code, headers=headers)
    return templates.TemplateResponse(
        request, template_name, context, status_code=status_code, headers=headers
    )


def load_props(page_id: str, base: Path | None = None) -> dict[str, Any]:
    """Load page props for a given page id from content files.

    - Supports .json, .yaml, .yml (first match wins).
    - `page_id` may use dots or slashes: "app.home" -> "app/home".

    Args:
        page_id: Identifier like "about" or "app.home".
        base: Optional override for the content root (defaults to content path).

    Returns:
        {"page_content": <mapping>}

    Raises:
        json.JSONDecodeError / yaml.YAMLError: If content is malformed.
        ValueError: If the top-level content is not a mapping.

    """
    root = base if base is not None else _get_contents_path()
    rel = page_id.replace(".", "/")

    candidates = [
        root / f"{rel}.json",
        root / f"{rel}.yaml",
        root / f"{rel}.yml",
    ]

    # Find existing content files
    found_files = [path for path in candidates if path.is_file()]

    if not found_files:
        logger.debug("No content found for '%s' under %s", page_id, root)
        return {"page_content": {}}

    # Warn if multiple content files exist
    if len(found_files) > 1:
        logger.warning(
            "Multiple content files found for '%s': %s. Using first match: %s",
            page_id,
            [str(f) for f in found_files],
            found_files[0],
        )

    # Use first match
    path = found_files[0]
    text = path.read_text(encoding="utf-8")
    if path.suffix == ".json":
        data = json.loads(text)
    else:
        data = yaml.safe_load(text)

    if data is None:
        return {"page_content": {}}
    if not isinstance(data, dict):
        raise ValueError(f"Expected a top-level mapping in {path}")
    return {"page_content": data}
