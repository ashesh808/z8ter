from __future__ import annotations

import json
from pathlib import Path

import pytest

from z8ter.cli.new import RC_NONEMPTY_DIR, RC_OK, new_project


def test_new_project_copies_template_tree(tmp_path, capsys) -> None:
    target = tmp_path / "my_app"
    rc = new_project("ignored", path=str(target))
    captured = capsys.readouterr()

    assert rc == RC_OK
    assert "Created new Z8ter project" in captured.out
    assert (target / "templates" / "base.jinja").exists()
    assert (target / "endpoints" / "views" / "index.py").exists()
    assert (target / "package.json").exists()
    assert not (target / "views").exists()
    assert not any(target.rglob("__pycache__"))
    assert not any(path.name == ".DS_Store" for path in target.rglob("*"))


def test_new_project_ships_built_assets_and_matching_lockfile(tmp_path: Path) -> None:
    target = tmp_path / "starter"
    assert new_project(str(target)) == RC_OK

    package = json.loads((target / "package.json").read_text())
    packages = json.loads((target / "package-lock.json").read_text())["packages"]
    for group in ("dependencies", "devDependencies"):
        assert packages[""][group] == package[group]
    for name in ("solid-js", "@solidjs/web", "@solidjs/element"):
        assert packages[f"node_modules/{name}"]["version"].startswith("2.")
    assert "@solidjs/vite-plugin" in package["devDependencies"]

    assert (target / "static/css/output.css").stat().st_size > 0
    scripts = target / "static/js"
    manifest = json.loads((scripts / ".vite/manifest.json").read_text())
    assert manifest["src/ts/app.ts"]["isEntry"]
    for entry in manifest.values():
        assert (scripts / entry["file"]).stat().st_size > 0
        for key in entry.get("dynamicImports", []):
            assert key in manifest


def test_new_project_rejects_nonempty_directory(tmp_path, capsys) -> None:
    target = tmp_path / "existing"
    target.mkdir()
    (target / "marker.txt").write_text("present")

    rc = new_project("ignored", path=str(target))
    captured = capsys.readouterr()

    assert rc == RC_NONEMPTY_DIR
    assert "Target directory is not empty" in captured.err


def test_new_project_rejects_existing_file(tmp_path, capsys) -> None:
    target = tmp_path / "existing.txt"
    target.write_text("present")

    rc = new_project("ignored", path=str(target))
    captured = capsys.readouterr()

    assert rc == RC_NONEMPTY_DIR
    assert "not a directory" in captured.err


def test_new_project_skips_known_junk_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    template = tmp_path / "template"
    (template / "templates").mkdir(parents=True)
    (template / "templates" / "base.jinja").write_text("ok")
    (template / "endpoints" / "views").mkdir(parents=True)
    (template / "endpoints" / "views" / "index.py").write_text("ok")
    (template / "views").mkdir(parents=True)
    (template / "views" / "legacy.py").write_text("legacy")
    (template / "__pycache__").mkdir()
    (template / "__pycache__" / "junk.pyc").write_bytes(b"junk")
    (template / ".DS_Store").write_text("junk")

    (template / ".env.local").write_text("LOCAL_SETTING=1")
    (template / "node_modules").mkdir()
    (template / "node_modules" / "pkg.js").touch()
    (template / "shortcut").symlink_to(template / "templates" / "base.jinja")
    monkeypatch.setattr("z8ter.cli.new._template_root_path", lambda: template)

    target = tmp_path / "my_app"
    rc = new_project("ignored", path=str(target))
    captured = capsys.readouterr()

    assert rc == RC_OK
    assert "Created new Z8ter project" in captured.out
    assert not (target / "views").exists()
    assert not (target / "__pycache__").exists()
    assert not (target / ".DS_Store").exists()
    assert not (target / ".env.local").exists()
    assert not (target / "node_modules").exists()
    assert not (target / "shortcut").exists()
