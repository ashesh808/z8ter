# z8ter/vite.py
"""Integration helpers for Vite-compiled frontend assets.

Supports two modes:
- Development: if VITE_DEV_SERVER env var is set, script tags load from dev server.
- Production: reads `manifest.json` from `static/js/.vite` to resolve asset URLs.

Caching:
- The manifest is cached in memory and reloaded if its mtime or size changes.
- Each app resolves assets relative to its own manifest directory.

Environment variables:
- VITE_DEV_SERVER: Base URL for Vite dev server (e.g., "http://localhost:5173")
- VITE_ALWAYS_RELOAD_MANIFEST: If "true", skip caching in prod (for debugging)
"""

import json
import logging
import os
from functools import lru_cache
from pathlib import Path

from markupsafe import Markup, escape

import z8ter

logger = logging.getLogger("z8ter.vite")

# Optional dev server base URL, e.g., "http://localhost:5173".
VITE_DEV_SERVER = os.getenv("VITE_DEV_SERVER", "").rstrip("/")

# Debug option to always reload manifest
ALWAYS_RELOAD_MANIFEST = os.getenv("VITE_ALWAYS_RELOAD_MANIFEST", "").lower() == "true"


def _get_dist_path() -> Path:
    """Return the Vite dist directory path, resolved dynamically."""
    return z8ter.STATIC_PATH / "js" / ".vite"


@lru_cache(maxsize=16)
def _cached_manifest(path: Path, mtime_ns: int, size: int, inode: int) -> dict:
    """Cache parsed manifests by path and file identity, including atomic swaps."""
    return json.loads(path.read_text(encoding="utf-8"))


def _load_manifest(directory: Path) -> dict:
    path = directory / "manifest.json"
    if ALWAYS_RELOAD_MANIFEST:
        return json.loads(path.read_text(encoding="utf-8"))
    stat = path.stat()
    return _cached_manifest(path, stat.st_mtime_ns, stat.st_size, stat.st_ino)


def vite_script_tag(
    entry: str, *, fallback_to_manifest: bool = True, manifest_dir: Path | None = None
) -> Markup:
    """Return <script> (and preload <link>) tags for a Vite entry.

    Args:
        manifest_dir: Optional app-specific Vite manifest directory.
        entry: Entry filename as declared in Vite (e.g., "main.ts").
        fallback_to_manifest: If True and dev server is configured but manifest
                              exists, fall back to manifest on dev server errors.

    Returns:
        Markup: HTML-safe tags (<script> and <link>) to include in templates.

    Raises:
        KeyError: If the requested entry is not in the manifest (prod mode).
        FileNotFoundError: If manifest.json is missing and not in dev mode.

    Notes:
        - In dev mode, bypasses manifest and uses the dev server URL.
        - In prod mode, reads manifest.json and includes dependent imports/css.
        - If VITE_DEV_SERVER is set but manifest exists, we use the dev server.
          If the dev server is down, the browser will show errors for those assets.
        - Returned value is `Markup`, safe for direct injection into Jinja2.

    """
    # DEV SERVER MODE -------------------------------------------------
    if VITE_DEV_SERVER:
        logger.debug("Using Vite dev server for entry: %s", entry)
        src = escape(f"{VITE_DEV_SERVER}/{entry}")
        return Markup(f'<script type="module" src="{src}"></script>')

    # BUILD/MANIFEST MODE --------------------------------------------
    directory = manifest_dir or _get_dist_path()
    try:
        manifest = _load_manifest(directory)
    except FileNotFoundError as exc:
        raise FileNotFoundError(
            f"Vite manifest.json not found at {directory / 'manifest.json'}. "
            "Run 'npm run build' or set VITE_DEV_SERVER for development mode."
        ) from exc

    if entry not in manifest:
        available = ", ".join(sorted(manifest.keys()))
        raise KeyError(
            f"Vite entry '{entry}' not found in manifest. Available: {available}"
        )

    item = manifest[entry]
    script_src = escape(f"/static/js/{item['file']}")
    tags: list[str] = [f'<script type="module" src="{script_src}"></script>']

    # Preload JS imports.
    for imp in item.get("imports", []):
        dep = manifest.get(imp)
        if dep and "file" in dep:
            href = escape(f"/static/js/{dep['file']}")
            tags.append(f'<link rel="modulepreload" href="{href}">')

    # Add CSS dependencies.
    for css in item.get("css", []):
        href = escape(f"/static/js/{css}")
        tags.append(f'<link rel="stylesheet" href="{href}">')

    return Markup("\n".join(tags))
