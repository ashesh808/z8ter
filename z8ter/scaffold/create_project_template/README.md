# Z8ter Starter

A Z8ter 0.3.2 app scaffold with SSR views, decorator-based APIs, Vite,
Tailwind, and TypeScript already wired together.

## Quickstart

Use Python 3.10+, Node.js 22.12+ and npm for the frontend toolchain.

```bash
uv sync
npm ci
npm run build
uv run npm run dev
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000).

If you prefer `pip`:

```bash
python3 -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
npm ci
npm run build
npm run dev
```

## Project Layout

```text
main.py
endpoints/
  views/
    index.py
    about.py
  api/
    hello.py
templates/
  base.jinja
  pages/
content/
src/
  css/
  ts/
static/
```

`npm run dev` runs three watchers together:

- Tailwind output to `static/css/output.css`
- Vite build/watch for TypeScript assets under `static/js/`
- `z8 run dev` for the backend

## Useful Commands

```bash
uv run z8 create_page products
uv run z8 create_api users
npm run typecheck
npm run build
uv run z8 run prod
uv run uvicorn main:asgi_app --host 0.0.0.0 --port 8000
```

`npm run typecheck` checks TypeScript once; use `npm run typecheck:watch`
for continuous checks while developing.

## Notes

- `main.py` exposes `asgi_app` for ASGI servers and the configured `app` and `app_builder`.
- Views live under `endpoints/views/` and map to routes automatically.
- APIs live under `endpoints/api/` and mount under `/api/<name>`.

The starter uses Solid 2 custom elements for optional interactivity. Database and
authentication setup are optional. Frontend watchers rebuild assets; reload your
browser to see the changes.

Direct ASGI imports and `z8 run prod` default to debug off. Use `z8 run dev`
for development. See [Interactive Islands](https://z8ter.dev/docs/react-components)
for the Solid 2 component API and migration steps.
