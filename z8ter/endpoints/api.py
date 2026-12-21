"""Lightweight API base class with a decorator-based endpoint registry.

Usage:
    # endpoints/api/hello.py
    from z8ter.endpoints.api import API
    from z8ter.responses import JSONResponse

    class Hello(API):
        @API.endpoint("GET", "/")
        async def hello(self, request):
            return JSONResponse({"ok": True})

Discovery & mounting:
- Subclasses defined under modules starting with `api.` derive an API id from
  their module path: `api.billing.invoices -> "billing/invoices"`.
- `build_mount()` returns a Starlette `Mount` with the class's registered routes.
- The default `endpoints.api.hello` layout mounts at `/api/hello`.

Contract:
- Decorate instance methods with `@API.endpoint(method, path)`.
- Methods are invoked on a shared instance created by `build_mount()`.

Important limitations:
- A single instance is shared across all routes. Do NOT store request-specific
  state on `self` as it will leak between requests. Use `request.state` instead.
- For per-request isolation, create dependencies via constructor arguments rather
  than storing state on the instance.

Caveats:
- `build_mount()` adds a leading slash to the mount prefix if missing.
- A leading `"endpoints"` segment is trimmed from the derived id.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, ClassVar

from starlette.exceptions import HTTPException
from starlette.routing import Mount, Route
from starlette.types import Receive, Scope, Send

from z8ter.responses import PlainTextResponse


class _APIRoute(Route):
    """Keep per-method route names while sharing a path's HTTP semantics."""

    def __init__(
        self,
        path: str,
        endpoint: Callable[..., Any],
        method: str,
        declared: set[str],
    ) -> None:
        super().__init__(path, endpoint, methods=[method])
        # Starlette adds HEAD to every GET. An explicit HEAD handler must
        # win even when the GET handler was declared first.
        if method == "GET" and "HEAD" in declared:
            self.methods = {"GET"}
        allowed = declared | {"HEAD"} if "GET" in declared else declared
        self._allow = ", ".join(sorted(allowed))

    async def handle(self, scope: Scope, receive: Receive, send: Send) -> None:
        # On a partial match Starlette asks only the first matching route
        # for a 405, so include the other methods declared for this path.
        if self.methods and scope["method"] not in self.methods:
            headers = {"Allow": self._allow}
            if "app" in scope:
                raise HTTPException(status_code=405, headers=headers)
            response = PlainTextResponse("Method Not Allowed", 405, headers)
            await response(scope, receive, send)
            return
        await super().handle(scope, receive, send)


class API:
    """Base class for decorator-driven API endpoint registration.

    Subclass this in `endpoints/api/...` and decorate methods with `@API.endpoint`
    to expose HTTP routes. A subclass's endpoints are collected at import time
    via `__init_subclass__` and later turned into a `Mount` by `build_mount()`.

    Class Attributes:
        _api_id: Derived from the module path (e.g., "billing/invoices").
        _endpoints: Collected list of (method, subpath, func_name) tuples.

    Important:
        All routes share a single instance of the API class. Do NOT store
        request-specific state on `self` - it will leak between requests.
        Use `request.state` for per-request data instead.

    """

    _api_id: ClassVar[str]
    _endpoints: ClassVar[list[tuple[str, str, str]]]

    def __init_subclass__(cls: type[API], **kwargs: Any) -> None:
        """Collect endpoint metadata and derive a stable API id.

        Derivation rules:
            - If module starts with "api.", strip that prefix and replace dots
              with slashes to form the id.
            - Otherwise, use the module as-is and replace dots with slashes.

        Also scans class dict for attributes tagged by `@API.endpoint` and
        records them in `_endpoints`.
        """
        super().__init_subclass__(**kwargs)
        mod: str = cls.__module__
        if mod.startswith("api."):
            api_id = mod.removeprefix("api.")
        else:
            api_id = mod
        cls._api_id = api_id.replace(".", "/")
        cls._endpoints = []
        for name, obj in cls.__dict__.items():
            meta: tuple[str, str] | None = getattr(obj, "_z8_endpoint", None)
            if meta:
                http_method, subpath = meta
                cls._endpoints.append((http_method, subpath, name))

    @classmethod
    def build_mount(cls: type[API]) -> Mount:
        """Create a Starlette `Mount` containing all registered routes.

        The mount prefix is the derived `_api_id`, with a defensive leading `/`
        added if missing.

        Returns:
            starlette.routing.Mount: mount wrapping each declared endpoint.

        Notes:
            - A leading "endpoints" segment is trimmed from the prefix.
            - All routes share a single instance. Do not store request state on self.
            - GET includes HEAD unless a HEAD handler is declared at that path.
            - A 405 response lists all registered methods for that path.

        """
        prefix = cls._api_id.removeprefix("endpoints/")
        if not prefix.startswith("/"):
            prefix = f"/{prefix}"

        # Create a single instance shared across all routes
        # WARNING: Do not store request-specific state on self
        inst: API = cls()
        methods_by_path: dict[str, set[str]] = {}
        for method, subpath, _ in cls._endpoints:
            methods_by_path.setdefault(subpath, set()).add(method)
        routes: list[Route] = [
            _APIRoute(
                subpath, getattr(inst, func_name), method, methods_by_path[subpath]
            )
            for method, subpath, func_name in cls._endpoints
        ]
        return Mount(prefix, routes=routes)

    @staticmethod
    def endpoint(
        method: str, path: str
    ) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
        """Register a handler as an HTTP endpoint.

        Args:
            method: HTTP verb (e.g., "GET", "POST").
            path: Subpath for this endpoint (e.g., "/hello").

        Returns:
            The original function, tagged with endpoint metadata.

        Example:
            @API.endpoint("GET", "/ping")
            async def ping(self, request): return JSONResponse({"ok": True})

        """

        def deco(fn: Callable[..., Any]) -> Callable[..., Any]:
            fn._z8_endpoint = method.upper(), path  # type: ignore[attr-defined]
            return fn

        return deco
