from __future__ import annotations

import importlib.util
import plistlib
from pathlib import Path
from types import ModuleType

import pytest
from PySide6.QtGui import QImage

SCRIPT_PATH = Path(__file__).resolve().parents[1] / "scripts" / "build-macos.py"
SVG_PATH = Path(__file__).resolve().parents[1] / "data" / "me.guoyunhe.repomaid.svg"


@pytest.fixture(scope="module")
def build_module() -> ModuleType:
    spec = importlib.util.spec_from_file_location("build_macos", SCRIPT_PATH)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_update_info_plist_sets_bundle_metadata(build_module: ModuleType, tmp_path: Path) -> None:
    plist_path = tmp_path / "Info.plist"
    with plist_path.open("wb") as handle:
        plistlib.dump(
            {
                "CFBundleExecutable": "repomaid",
                "NSHighResolutionCapable": True,
            },
            handle,
        )

    build_module.update_info_plist(plist_path, "1.2.3-rc1")

    with plist_path.open("rb") as handle:
        info = plistlib.load(handle)
    assert info["CFBundleDisplayName"] == "Repo Maid"
    assert info["CFBundleName"] == "Repo Maid"
    assert info["CFBundleIdentifier"] == "me.guoyunhe.repomaid"
    assert info["CFBundleShortVersionString"] == "1.2.3-rc1"
    assert info["CFBundleVersion"] == "1.2.3"
    assert info["LSApplicationCategoryType"] == "public.app-category.developer-tools"
    assert info["CFBundleExecutable"] == "repomaid"
    assert info["NSHighResolutionCapable"] is True


def test_render_iconset_writes_macos_icon_sizes(build_module: ModuleType, tmp_path: Path) -> None:
    iconset_dir = tmp_path / "AppIcon.iconset"

    build_module.render_iconset(SVG_PATH, iconset_dir)

    expected = {filename for filename, _size in build_module.ICON_SIZES}
    assert {path.name for path in iconset_dir.glob("*.png")} == expected
    assert QImage(str(iconset_dir / "icon_16x16.png")).width() == 16
    assert QImage(str(iconset_dir / "icon_512x512@2x.png")).width() == 1024
