# Changelog

## 0.3.2 — 2026-12-21

- Upgrade the starter to Solid 2 with `@solidjs/element`, `@solidjs/web` and
  `@solidjs/vite-plugin`. The clock and online indicator release their timers
  and listeners when removed. The API example supports retry after an error.
- Ship the compiled starter CSS and JavaScript, use `npm ci` for reproducible
  installs and check peer dependencies strictly in CI. The separate React
  example now uses React 19.
- For existing projects, follow the [upgrade guide](docs/getting-started.md#updating-an-existing-project)
  and [Solid migration instructions](docs/react-components.md).

- Discover routes in a stable order. Ignore imported endpoint classes, match
  literal pages ahead of dynamic ones, and keep API mounts and the health
  check reachable alongside catch-all views.
- Honor explicit HEAD handlers, report the allowed methods for an API path,
  and keep HTTP exception headers and empty 204/304 responses intact.
- Set response status and headers on rendered views. Reject non-mapping page
  content and resolve templates, page content and Vite manifests per app.
- **Check your templates when upgrading.** Z8ter now escapes values in
  `.jinja`, `.jinja2` and `.j2` templates as well as HTML and XML. Pass plain
  text for ordinary fields. Configure custom filters on the built app's
  `app.state.services["templates"].env`.
- Honor explicit service replacement and publish auth repositories even
  when no other services are registered.
- Prevent duplicate interval launches during task startup, preserve context
  in worker threads, clean up cancelled startup and track unfinished jobs
  after the shutdown timeout.
- Generated applications default to debug off for direct ASGI imports.
  `z8 run dev` still enables debug by default. The frontend toolchain now
  uses Vite 8 and TypeScript 7 and requires Node.js 22.12 or newer.
- Exclude local dependency folders and environment files from scaffolding.
  CI installs the wheel, generates an app and checks its routes outside the
  repository on each supported Python version.

## 0.3.1 — 2026-09-06

### Fixes

- Preserve form fields and multipart uploads after CSRF token validation so
  endpoint handlers can read the submitted data.
- Bound CSRF form-token buffering to 8 MiB, including requests without a
  `Content-Length` header. Return HTTP 413 when the limit is exceeded and keep
  stricter application body limits in effect. Configure the limit with
  `AppBuilder.use_csrf(max_form_body_size=...)`.
- Keep uploads using `X-CSRF-Token` streaming through the CSRF middleware,
  subject to application and proxy limits.
- Reuse the application's configured ASGI instance when starting it with
  `z8 run`, preserving templates, security middleware, and health checks.
  Continue to support builder-only projects and `Z8TER_APP_FACTORY` overrides.
- Include the missing About template and page module in generated projects,
  refresh bundled frontend assets, and correct setup commands to build assets
  before starting the development watchers.
- Exclude local `.env` files from source and wheel distributions.

### Maintenance

- Update runtime and frontend dependencies, require a patched Jinja2 release,
  and declare the multipart parser used by form handling.
- Add frontend install, typecheck, build, and dependency-audit checks to CI;
  test Python 3.10–3.14 and check installed dependency compatibility.
- Correct the guides to describe the shipped Solid custom elements, explicit
  feature configuration, actual CLI behavior, and frontend build/watch setup.

### Upgrade notes

- **Starlette 1.6 or newer, below 2.0, is now required.** The PyPI 0.3.0 release
  allowed Starlette below 1.0. Update conflicting dependency pins and review
  application code or extensions that rely on removed Starlette APIs. This
  release does not promise compatibility with Starlette 0.x integrations.
- Jinja2 must be at least 3.1.6 and `python-multipart` at least 0.0.32.
- Form-token uploads over 8 MiB now receive HTTP 413 by default. Increase
  `max_form_body_size`, or provide the CSRF token in `X-CSRF-Token` when the
  endpoint should stream the upload. Other configured limits still apply.
- Use Node.js 22.12+ for the documented frontend workflow. The starter's Vite
  7 toolchain also accepts Node.js 20.19+.
- For a generated app, run `uv sync`, `npm install`, `npm run build`, then
  `uv run npm run dev`. With pip, activate your environment before running
  the equivalent install/build commands and `npm run dev`.
- Existing applications are not rewritten by installing a package update.
  Apply desired starter and configuration changes to your own application.

Z8ter remains a public alpha.
