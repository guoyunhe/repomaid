from __future__ import annotations

import importlib.util
import urllib.error
from pathlib import Path
from types import ModuleType

import pytest

SCRIPT_PATH = Path(__file__).resolve().parents[1] / "scripts" / "fetch-breeze-assets.py"
SVG = b'<svg xmlns="http://www.w3.org/2000/svg"><path fill="#232629"/></svg>'


@pytest.fixture(scope="module")
def fetch_module() -> ModuleType:
    spec = importlib.util.spec_from_file_location("fetch_breeze_assets", SCRIPT_PATH)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_fetch_breeze_icons_falls_back_to_second_mirror(
    fetch_module: ModuleType,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    requested: list[str] = []

    def fake_fetch_bytes(url: str) -> bytes:
        requested.append(url)
        if url.startswith("https://first.example/"):
            raise urllib.error.HTTPError(url, 403, "Forbidden", None, None)
        return SVG

    monkeypatch.setattr(
        fetch_module,
        "BREEZE_ICONS_RAW_BASES",
        ("https://first.example", "https://second.example"),
    )
    monkeypatch.setattr(fetch_module, "ICON_NAMES", ("edit-clear-history",))
    monkeypatch.setattr(fetch_module, "ICON_SUBPATHS", ("actions/22",))
    monkeypatch.setattr(fetch_module, "_fetch_bytes", fake_fetch_bytes)

    fetch_module.fetch_breeze_icons(tmp_path)

    assert any(url.startswith("https://second.example/") for url in requested)
    actions_dir = tmp_path / "icons"
    light = actions_dir / "breeze" / "scalable" / "actions" / "edit-clear-history.svg"
    dark = actions_dir / "breeze-dark" / "scalable" / "actions" / "edit-clear-history.svg"
    assert light.read_bytes() == SVG
    assert b"#fcfcfc" in dark.read_bytes()


def test_fetch_breeze_icons_tries_next_subpath_after_404(
    fetch_module: ModuleType,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fake_fetch_bytes(url: str) -> bytes:
        if "/actions/22/" in url:
            raise urllib.error.HTTPError(url, 404, "Not Found", None, None)
        return SVG

    monkeypatch.setattr(fetch_module, "BREEZE_ICONS_RAW_BASES", ("https://mirror.example",))
    monkeypatch.setattr(fetch_module, "ICON_NAMES", ("folder-open",))
    monkeypatch.setattr(fetch_module, "ICON_SUBPATHS", ("actions/22", "places/22"))
    monkeypatch.setattr(fetch_module, "_fetch_bytes", fake_fetch_bytes)

    fetch_module.fetch_breeze_icons(tmp_path)

    expected = tmp_path / "icons" / "breeze" / "scalable" / "actions" / "folder-open.svg"
    assert expected.read_bytes() == SVG
