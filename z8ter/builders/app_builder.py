"""Application builder for Z8ter.

This module assembles a Starlette app plus Z8ter conveniences by queuing
discrete "builder steps" (config, templating, vite, auth, errors, etc.) and
executing them in dependency order. It also collects routes from file-based
pages and API classes.

Key ideas:
- FIFO queue of `BuilderStep`s with `requires` edges for dependency safety.
- Idempotent steps are skipped if scheduled more than once.
- Services are published into a shared `context` (e.g., config, repos).
- Routes are composed from explicit additions plus file/page/api discovery.

Public surface:
- `AppBuilder`: queue feature steps and produce a configured `Z8ter` app.

Notes:
- Keep steps lightweight and deterministic. Expensive work should be deferred
  to runtime or a separate build step.

"""

from __future__ import annotations

import asyncio
import logging
import os
from collections import deque
from collections.abc import Callable, Sequence
from contextlib import asynccontextmanager
from typing import Any

from starlette.applications import Starlette
from starlette.routing import Mount, Route

import z8ter
from z8ter.builders.builder_functions import (
    publish_auth_repos_builder,
    use_app_sessions_builder,
    use_authentication_builder,
    use_background_tasks_builder,
    use_config_builder,
    use_csrf_builder,
    use_email_builder,
    use_errors_builder,
    use_health_check_builder,
    use_rate_limiting_builder,
    use_security_headers_builder,
    use_service_builder,
    use_templating_builder,
    use_vite_builder,
)
from z8ter.builders.builder_step import BuilderStep
from z8ter.builders.helpers import service_key
from z8ter.core import Z8ter
from z8ter.route_builders import (
    build_file_route,
    build_routes_from_apis,
    build_routes_from_pages,
)

logger = logging.getLogger("z8ter")


class AppBuilder:
    """Composable application builder.

    Queue builder steps (config, templating, auth, etc.), optionally add custom
    routes, then call `build()` to produce a ready-to-run `Z8ter` app.

    Attributes:
        routes: Explicit routes added via `add_routes`.
        builder_queue: FIFO queue of `BuilderStep` instances to apply.

    """

    def __init__(self) -> None:
        """Initialize an empty builder."""
        self.routes: list[Route] = []
        self.builder_queue: deque[BuilderStep] = deque()

    def add_routes(self, path: str, func: Callable[..., Any]) -> None:
        """Add a single Starlette route.

        Args:
            path: URL path (e.g., "/health").
            func: ASGI handler or function compatible with Starlette `Route`.

        Notes:
            - This is a thin helper; more complex mounts should be added via the
              route builders or Starlette `Mount`.

        """
        self.routes.append(Route(path, func))

    def _assemble_routes(self) -> list[Route | Mount]:
        """Collect built-in and discovered routes into a single list.

        Returns:
            A list of Starlette `Route`/`Mount` objects to pass to Starlette.

        """
        routes: list[Route | Mount] = []
        routes += self.routes
        file_mt = build_file_route()
        if file_mt:
            routes.append(file_mt)
        pages = build_routes_from_pages()
        # Keep explicit and static pages first, then API mounts, before
        # parameterized views (including a site-wide catch-all).
        routes.extend(route for route in pages if not route.param_convertors)
        routes += build_routes_from_apis()
        routes.extend(route for route in pages if route.param_convertors)
        return routes

    def use_service(self, obj: object, *, replace: bool = False) -> None:
        """Publish a service instance into the build context.

        Services are accessible at `context["services"][key]` where `key` comes
        from `service_key(obj)`.

        Args:
            obj: Service instance to publish.
            replace: If True, replace existing service with same key.

        Notes:
            - Marked idempotent. Re-adding the same named service has no effect
              unless `replace=True`.

        """
        key = service_key(obj)
        self.builder_queue.append(
            BuilderStep(
                name=f"service:{key}",
                func=use_service_builder,
                requires=[],
                idempotent=True,
                kwargs={"obj": obj, "replace": replace},
            )
        )

    def use_config(self, envfile: str = ".env") -> None:
        """Load configuration and publish a `config` accessor service.

        Args:
            envfile: Path to an `.env` file to load (optional).

        """
        self.builder_queue.append(
            BuilderStep(
                name="config",
                func=use_config_builder,
                requires=[],
                idempotent=True,
                kwargs={"envfile": envfile},
            )
        )

    def use_templating(self) -> None:
        """Enable Jinja templating and template environment."""
        self.builder_queue.append(
            BuilderStep(
                name="templating",
                func=use_templating_builder,
                requires=[],
                idempotent=True,
            )
        )

    def use_vite(self) -> None:
        """Wire Vite dev server/build output for assets.

        Requires:
            - `templating` step to have been applied.
        """
        self.builder_queue.append(
            BuilderStep(
                name="vite",
                func=use_vite_builder,
                requires=["templating"],
                idempotent=True,
            )
        )

    def use_auth_repos(self, *, session_repo: object, user_repo: object) -> None:
        """Publish authentication repositories (session + user).

        Args:
            session_repo: Implementation of `SessionRepo`.
            user_repo: Implementation of `UserRepo`.

        """
        self.builder_queue.append(
            BuilderStep(
                name="auth_repos",
                func=publish_auth_repos_builder,
                requires=[],
                idempotent=True,
                kwargs={"session_repo": session_repo, "user_repo": user_repo},
            )
        )

    def use_app_sessions(self, *, secret_key: str | None = None) -> None:
        """Enable application-level session cookies (non-auth).

        Args:
            secret_key: Signing key for app sessions. When omitted, configure
                APP_SESSION_KEY with use_config() before this step.

        """
        self.builder_queue.append(
            BuilderStep(
                name="app_sessions",
                func=use_app_sessions_builder,
                requires=[],
                idempotent=True,
                kwargs={"secret_key": secret_key},
            )
        )

    def use_authentication(self) -> None:
        """Enable authentication (middleware, guards, helpers).

        Requires:
            - `auth_repos` to have been published.
        """
        self.builder_queue.append(
            BuilderStep(
                name="auth",
                func=use_authentication_builder,
                requires=["auth_repos"],
                idempotent=True,
            )
        )

    def use_errors(self) -> None:
        """Install error handlers (HTTPException views, fallbacks)."""
        self.builder_queue.append(
            BuilderStep(
                name="errors",
                func=use_errors_builder,
                requires=[],
                idempotent=True,
            )
        )

    def use_csrf(
        self,
        *,
        secret_key: str | None = None,
        exempt_paths: Sequence[str] | None = None,
        cookie_secure: bool = True,
        max_form_body_size: int = 8 * 1024 * 1024,
    ) -> None:
        """Enable CSRF protection middleware.

        Args:
            secret_key: Secret key for token signing. Defaults to APP_SESSION_KEY.
            exempt_paths: List of path prefixes to skip CSRF validation (e.g., ["/api/"]).
            cookie_secure: Set Secure flag on CSRF cookie (default: True).
            max_form_body_size: Maximum buffered form bytes (default: 8 MiB).
                Use the X-CSRF-Token header for larger streaming uploads.

        Notes:
            - CSRF tokens are validated on POST, PUT, DELETE, PATCH requests.
            - Token is available via request.state.csrf_token for templates.

        """
        self.builder_queue.append(
            BuilderStep(
                name="csrf",
                func=use_csrf_builder,
                requires=["config"],
                idempotent=True,
                kwargs={
                    "secret_key": secret_key,
                    "csrf_exempt_paths": list(exempt_paths or []),
                    "csrf_cookie_secure": cookie_secure,
                    "csrf_max_form_body_size": max_form_body_size,
                },
            )
        )

    def use_rate_limiting(
        self,
        *,
        requests_per_minute: int = 60,
        burst_size: int = 10,
        exempt_paths: Sequence[str] | None = None,
        rules: Sequence | None = None,
    ) -> None:
        """Enable rate limiting middleware.

        Args:
            requests_per_minute: Global rate limit (default: 60).
            burst_size: Additional burst allowance (default: 10).
            exempt_paths: List of path prefixes to skip rate limiting.
            rules: List of RateLimitConfig for path-specific limits.

        Notes:
            - Rate limiting is per-IP address.
            - For distributed systems, consider Redis-based rate limiting.

        """
        self.builder_queue.append(
            BuilderStep(
                name="rate_limiting",
                func=use_rate_limiting_builder,
                requires=[],
                idempotent=True,
                kwargs={
                    "rate_limit_requests": requests_per_minute,
                    "rate_limit_burst": burst_size,
                    "rate_limit_exempt_paths": list(exempt_paths or []),
                    "rate_limit_rules": list(rules or []),
                },
            )
        )

    def use_security_headers(
        self,
        *,
        enable_hsts: bool = False,
        hsts_max_age: int = 31536000,
        content_security_policy: str | None = None,
        x_frame_options: str = "DENY",
        referrer_policy: str = "strict-origin-when-cross-origin",
        permissions_policy: str | None = None,
    ) -> None:
        """Enable security headers middleware.

        Args:
            enable_hsts: Enable Strict-Transport-Security header (default: False).
            hsts_max_age: HSTS max-age in seconds (default: 1 year).
            content_security_policy: Custom CSP policy string.
            x_frame_options: X-Frame-Options value (default: "DENY").
            referrer_policy: Referrer-Policy value.
            permissions_policy: Permissions-Policy value.

        Notes:
            - HSTS should only be enabled in production with HTTPS.
            - CSP requires careful tuning to avoid breaking functionality.

        """
        self.builder_queue.append(
            BuilderStep(
                name="security_headers",
                func=use_security_headers_builder,
                requires=[],
                idempotent=True,
                kwargs={
                    "security_enable_hsts": enable_hsts,
                    "security_hsts_max_age": hsts_max_age,
                    "security_csp": content_security_policy,
                    "security_x_frame_options": x_frame_options,
                    "security_referrer_policy": referrer_policy,
                    "security_permissions_policy": permissions_policy,
                },
            )
        )

    def use_email(
        self,
        *,
        provider: object | None = None,
        default_from: str | None = None,
    ) -> None:
        """Enable transactional email (`services["email"]`, `state.email`).

        Args:
            provider: Explicit `EmailProvider` instance. When omitted, the
                provider is resolved from config: EMAIL_PROVIDER=console
                (default) or smtp (using SMTP_* keys).
            default_from: Default sender address (overrides EMAIL_FROM).

        Notes:
            - Handlers send via `request.app.state.email`
              (an `EmailService` with async `send_email`/`send_template`).
            - The console provider logs messages — ideal for development.

        """
        self.builder_queue.append(
            BuilderStep(
                name="email",
                func=use_email_builder,
                requires=["config"],
                idempotent=True,
                kwargs={
                    "email_provider": provider,
                    "email_default_from": default_from,
                },
            )
        )

    def use_background_tasks(
        self,
        *,
        task_manager: object | None = None,
        session_cleanup_interval: int | None = 3600,
    ) -> None:
        """Enable the in-process background task manager.

        Args:
            task_manager: Explicit `TaskManager` (e.g., one you registered
                interval tasks on). A fresh manager is created if omitted.
            session_cleanup_interval: Seconds between automatic
                `session_repo.cleanup_expired()` runs (default: 3600).
                Pass None to disable automatic session cleanup.

        Notes:
            - The manager is started on app startup and stopped on shutdown
              via the lifespan; access it at `request.app.state.task_manager`
              or `services["tasks"]`.
            - Tasks are in-process asyncio tasks: cheap and simple, but they
              die with the process. Use a real queue for durable work.

        """
        self.builder_queue.append(
            BuilderStep(
                name="background_tasks",
                func=use_background_tasks_builder,
                requires=[],
                idempotent=True,
                kwargs={
                    "task_manager": task_manager,
                    "session_cleanup_interval": session_cleanup_interval,
                },
            )
        )

    def use_health_check(
        self,
        *,
        path: str = "/health",
        include_details: bool = False,
    ) -> None:
        """Add a health check endpoint.

        Args:
            path: URL path for health endpoint (default: "/health").
            include_details: Include service status details in response.

        Notes:
            - Returns JSON: {"status": "healthy", "version": "..."}
            - Useful for container orchestration (Docker, Kubernetes).
            - Should be exempt from rate limiting.

        """
        self.builder_queue.append(
            BuilderStep(
                name="health_check",
                func=use_health_check_builder,
                requires=[],
                idempotent=True,
                kwargs={
                    "health_check_path": path,
                    "health_check_include_details": include_details,
                },
            )
        )

    def build(self, debug: bool | None = None) -> Z8ter:
        """Construct the Starlette app and apply all queued builder steps.

        Args:
            debug: Enable Starlette/Z8ter debug behavior. If None, defaults to
                False unless Z8TER_DEBUG environment variable is set to "true".

        Returns:
            Z8ter: A configured Z8ter application ready to run.

        Raises:
            RuntimeError: If a non-idempotent step is scheduled more than once or
                if required steps are missing when a step executes.

        """
        # Resolve debug mode: explicit > env var > False
        if debug is None:
            debug = os.getenv("Z8TER_DEBUG", "false").lower() == "true"

        @asynccontextmanager
        async def lifespan(app):
            logger.info("Z8ter application starting up")
            task_manager = getattr(app.state, "task_manager", None)
            if task_manager is not None:
                await task_manager.start()
            try:
                yield
            except asyncio.CancelledError:
                logger.info("Z8ter application cancelled")
            except KeyboardInterrupt:
                logger.info("Z8ter application interrupted by user")
            finally:
                if task_manager is not None:
                    await task_manager.stop()
                logger.info("Z8ter application shutting down")

        starlette_app = Starlette(
            debug=debug,
            routes=self._assemble_routes(),
            lifespan=lifespan,
        )
        app = Z8ter(
            debug=debug,
            starlette_app=starlette_app,
        )

        app.state.app_dir = z8ter.get_app_dir()
        context: dict[str, Any] = {
            "app": app,
            "services": {},
            "debug": debug,
        }

        applied: set[str] = set()

        while self.builder_queue:
            step = self.builder_queue.popleft()
            replacing = step.func is use_service_builder and step.kwargs.get("replace")
            if step.name in applied and not replacing:
                if step.idempotent:
                    continue
                raise RuntimeError(
                    f"Z8ter: step '{step.name}' scheduled more than once but is "
                    "not idempotent."
                )

            missing = [r for r in step.requires if r not in applied]
            if missing:
                need = ", ".join(missing)
                hint = ""
                if "auth_repos" in missing and step.name == "auth":
                    hint = (
                        " -> Call use_auth_repos(session_repo=..., user_repo=...) "
                        "before use_authentication()."
                    )
                raise RuntimeError(
                    f"Z8ter: step '{step.name}' requires [{need}].{hint}"
                )

            # Add step-specific kwargs to context, then remove after step executes
            # This prevents kwargs from leaking between steps while allowing
            # steps to add new keys to the shared context
            added_kwargs = []
            if step.kwargs:
                for key, value in step.kwargs.items():
                    if key not in context:
                        added_kwargs.append(key)
                    context[key] = value

            step.func(context)

            # Remove step-specific kwargs to prevent leakage
            for key in added_kwargs:
                context.pop(key, None)

            applied.add(step.name)

        if debug:
            print(f"[Z8ter] Build complete. Applied steps: {', '.join(applied)}")

        return app
