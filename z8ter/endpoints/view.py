"""Base class for SSR views.

`View` extends Starlette's `HTTPEndpoint` and adds a convenience `render()`
method that:
  - Injects `request` and a stable `page_id` into the template context.
  - Loads page-scoped JSON or YAML content via `load_props(page_id)`.

`page_id` derivation:
- If the subclass lives under `endpoints.views.<pkg>.<module>`, the prefix
  `endpoints.views.` is stripped. Otherwise, the full module path is used.
- The resulting dot-path (e.g., "about" or "app.home") is exposed as `page_id`.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, ClassVar

from starlette.endpoints import HTTPEndpoint
from starlette.types import Receive, Scope, Send

from z8ter.endpoints.helpers import _app_state, load_props, render
from z8ter.requests import Request
from z8ter.responses import Response


class View(HTTPEndpoint):
    """HTTPEndpoint with a small `render()` helper for templates.

    Class Attributes:
        _page_id: Stable identifier derived from the module path. Used by the
            templating layer and client-side "islands" contract.
    """

    _page_id: ClassVar[str]

    def __init_subclass__(cls, **kwargs: Any) -> None:
        """Derive and cache a stable `page_id` for the subclass.

        Rules:
            - If module starts with "endpoints.views.", strip that prefix.
            - Otherwise, use the module path as-is.

        The value is a dot-separated string (e.g., "about", "app.home").
        """
        super().__init_subclass__(**kwargs)
        mod: str = cls.__module__
        if mod.startswith("endpoints.views."):
            pid = mod.removeprefix("endpoints.views.")
        else:
            pid = mod
        cls._page_id = pid

    def __init__(
        self,
        scope: Scope | None = None,
        receive: Receive | None = None,
        send: Send | None = None,
    ) -> None:
        """Initialize the View endpoint.

        This supports two instantiation patterns:

        1. **Runtime (by Starlette)**: Called with all three ASGI parameters.
           The parent `HTTPEndpoint.__init__` is invoked to set up the request
           lifecycle.

        2. **Testing**: Called with no arguments (or None values). The parent
           constructor is skipped, allowing you to test view methods without
           a full ASGI context. Example:
           ```python
           view = MyView()
           response = await view.get(mock_request)
           ```

        Args:
            scope: ASGI connection scope (provided by Starlette at runtime)
            receive: ASGI receive callable (provided by Starlette at runtime)
            send: ASGI send callable (provided by Starlette at runtime)

        """
        if scope is not None and receive is not None and send is not None:
            super().__init__(scope, receive, send)

    def render(
        self,
        request: Request,
        template_name: str,
        context: dict[str, Any] | None = None,
        *,
        status_code: int = 200,
        headers: Mapping[str, str] | None = None,
    ) -> Response:
        """Render a template with standard SSR context.

        Injects:
            - `page_id`: Derived from the subclass module path.
            - `request`: The current request object (for Jinja/Starlette usage).
            - `page_content`: JSON or YAML loaded via `load_props(page_id)`.
            - `csrf_token`: Token from request state when CSRF is enabled.

        Args:
            request: Current HTTP request.
            template_name: Template path relative to the templates directory.
            context: Additional context values to merge (optional).
            status_code: HTTP status for the rendered page.
            headers: Additional HTTP response headers.

        Returns:
            Response: Starlette `TemplateResponse`.

        Notes:
            Page content is optional. Missing files give an empty mapping,
            while malformed content raises an error.

        """
        page_id: str = getattr(self.__class__, "_page_id", "")
        ctx: dict[str, Any] = {"page_id": page_id, "request": request}

        # Inject CSRF token if available from middleware
        csrf_token = getattr(request.state, "csrf_token", None)
        if csrf_token:
            ctx["csrf_token"] = csrf_token

        if context:
            ctx.update(context)
        app_dir = getattr(_app_state(request), "app_dir", None)
        base = app_dir / "content" if app_dir is not None else None
        ctx.update(load_props(page_id, base=base))
        return render(template_name, ctx, status_code=status_code, headers=headers)
