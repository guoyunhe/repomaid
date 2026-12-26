#!/usr/bin/env python3
"""Build a standalone macOS application bundle and DMG for Repo Maid."""

from __future__ import annotations

import argparse
import importlib.util
import os
import platform
import plistlib
import re
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path
from typing import NoReturn

APP_ID = "me.guoyunhe.repomaid"
APP_NAME = "Repo Maid"
ROOT_DIR = Path(__file__).resolve().parents[1]
BUILD_DIR = ROOT_DIR / "build" / "macos"
STAGE_DIR = BUILD_DIR / "stage"
DIST_DIR = ROOT_DIR / "dist"
BUNDLE_NAME = f"{APP_NAME}.app"

ICON_SIZES = (
    ("icon_16x16.png", 16),
    ("icon_16x16@2x.png", 32),
    ("icon_32x32.png", 32),
    ("icon_32x32@2x.png", 64),
    ("icon_128x128.png", 128),
    ("icon_128x128@2x.png", 256),
    ("icon_256x256.png", 256),
    ("icon_256x256@2x.png", 512),
    ("icon_512x512.png", 512),
    ("icon_512x512@2x.png", 1024),
)

ARCH_ALIASES = {
    "aarch64": "arm64",
    "amd64": "x64",
    "arm64": "arm64",
    "x86_64": "x64",
}


def info(message: str) -> None:
    print(f"==> {message}", flush=True)


def fail(message: str) -> NoReturn:
    raise SystemExit(f"error: {message}")


def run(
    command: list[str],
    *,
    cwd: Path | None = None,
    env: dict[str, str] | None = None,
) -> None:
    try:
        subprocess.run(command, check=True, cwd=cwd, env=env, text=True)
    except FileNotFoundError:
        fail(f"required command not found: {command[0]}")
    except subprocess.CalledProcessError as error:
        fail(f"command failed with exit code {error.returncode}: {' '.join(command)}")


def read_version(pyproject_path: Path | None = None) -> str:
    path = pyproject_path or ROOT_DIR / "pyproject.toml"
    with path.open("rb") as handle:
        data = tomllib.load(handle)
    version = data.get("project", {}).get("version")
    if not isinstance(version, str) or not version:
        fail(f"cannot determine version from {path}")
    return version


def detect_arch(machine: str | None = None) -> str:
    raw = (machine or platform.machine()).lower()
    arch = ARCH_ALIASES.get(raw)
    if arch is None:
        fail(f"unsupported macOS architecture: {raw}")
    return arch


def bundle_version(version: str) -> str:
    parts = re.findall(r"\d+", version)[:3]
    while len(parts) < 3:
        parts.append("0")
    return ".".join(parts)


def update_info_plist(
    plist_path: Path,
    version: str,
    *,
    app_name: str = APP_NAME,
    app_id: str = APP_ID,
) -> None:
    with plist_path.open("rb") as handle:
        info_data = plistlib.load(handle)
    info_data.update(
        {
            "CFBundleDisplayName": app_name,
            "CFBundleName": app_name,
            "CFBundleIdentifier": app_id,
            "CFBundleShortVersionString": version,
            "CFBundleVersion": bundle_version(version),
            "LSApplicationCategoryType": "public.app-category.developer-tools",
            "NSHumanReadableCopyright": "GPL-3.0-or-later",
        }
    )
    with plist_path.open("wb") as handle:
        plistlib.dump(info_data, handle)


def compile_translations(output_dir: Path) -> None:
    if str(ROOT_DIR) not in sys.path:
        sys.path.insert(0, str(ROOT_DIR))
    from repomaid.i18n import compile_po_to_mo

    po_files = sorted((ROOT_DIR / "po").glob(f"*/LC_MESSAGES/{APP_ID}.po"))
    if not po_files:
        fail("no .po translation catalogs found under po/")
    for po_path in po_files:
        language = po_path.parents[1].name
        compile_po_to_mo(po_path, output_dir / language / "LC_MESSAGES" / f"{APP_ID}.mo")


def ensure_breeze_assets(no_fetch: bool = False) -> Path:
    icons_dir = ROOT_DIR / "repomaid" / "_breeze" / "icons"
    if not no_fetch and not icons_dir.is_dir():
        info("Fetching Breeze icons")
        run([sys.executable, str(ROOT_DIR / "scripts" / "fetch-breeze-assets.py")], cwd=ROOT_DIR)
    if not icons_dir.is_dir():
        fail(f"Breeze icons are missing in '{icons_dir}'")
    return icons_dir


def render_iconset(svg_path: Path, iconset_dir: Path) -> None:
    from PySide6.QtCore import QRectF, Qt
    from PySide6.QtGui import QImage, QPainter
    from PySide6.QtSvg import QSvgRenderer

    renderer = QSvgRenderer(str(svg_path))
    if not renderer.isValid():
        fail(f"invalid SVG icon: {svg_path}")

    iconset_dir.mkdir(parents=True, exist_ok=True)
    images: dict[int, QImage] = {}
    for filename, size in ICON_SIZES:
        image = images.get(size)
        if image is None:
            image = QImage(size, size, QImage.Format.Format_ARGB32)
            image.fill(Qt.GlobalColor.transparent)
            painter = QPainter(image)
            try:
                renderer.render(painter, QRectF(0, 0, size, size))
            finally:
                painter.end()
            images[size] = image
        if not image.save(str(iconset_dir / filename)):
            fail(f"cannot write icon image: {iconset_dir / filename}")


def build_icns(svg_path: Path, work_dir: Path) -> Path:
    iconset_dir = work_dir / "AppIcon.iconset"
    if iconset_dir.exists():
        shutil.rmtree(iconset_dir)
    render_iconset(svg_path, iconset_dir)

    icns_path = work_dir / "AppIcon.icns"
    if icns_path.exists():
        icns_path.unlink()
    run(["iconutil", "-c", "icns", str(iconset_dir), "-o", str(icns_path)])
    if not icns_path.is_file():
        fail("iconutil did not create AppIcon.icns")
    return icns_path


def prepare_stage(version: str) -> None:
    if STAGE_DIR.exists():
        shutil.rmtree(STAGE_DIR)
    data_dir = STAGE_DIR / "data"
    data_dir.mkdir(parents=True)
    shutil.copy2(ROOT_DIR / "data" / f"{APP_ID}.svg", data_dir / f"{APP_ID}.svg")

    info("Compiling translations")
    compile_translations(STAGE_DIR / "locale")

    dist_info = STAGE_DIR / "meta" / f"repo_maid-{version}.dist-info"
    dist_info.mkdir(parents=True)
    (dist_info / "METADATA").write_text(
        f"Metadata-Version: 2.1\nName: repo-maid\nVersion: {version}\n",
        encoding="utf-8",
    )


def run_pyinstaller(stage_dir: Path, breeze_icons_dir: Path, icns_path: Path) -> Path:
    env = os.environ.copy()
    meta_dir = stage_dir / "meta"
    existing_python_path = env.get("PYTHONPATH")
    env["PYTHONPATH"] = (
        f"{meta_dir}{os.pathsep}{existing_python_path}" if existing_python_path else str(meta_dir)
    )

    dist_dir = BUILD_DIR / "dist"
    info("Bundling application with PyInstaller")
    run(
        [
            sys.executable,
            "-m",
            "PyInstaller",
            "--noconfirm",
            "--clean",
            "--windowed",
            "--onedir",
            "--name",
            "repomaid",
            "--osx-bundle-identifier",
            APP_ID,
            "--icon",
            str(icns_path),
            "--distpath",
            str(dist_dir),
            "--workpath",
            str(BUILD_DIR / "pyinstaller"),
            "--specpath",
            str(BUILD_DIR / "spec"),
            "--paths",
            str(ROOT_DIR),
            "--add-data",
            f"{stage_dir / 'data'}:data",
            "--add-data",
            f"{stage_dir / 'locale'}:repomaid/locale",
            "--add-data",
            f"{breeze_icons_dir}:repomaid/_breeze/icons",
            str(ROOT_DIR / "repomaid" / "__main__.py"),
        ],
        cwd=ROOT_DIR,
        env=env,
    )

    built_app = dist_dir / "repomaid.app"
    if not built_app.is_dir():
        fail(f"PyInstaller did not create {built_app}")
    return built_app


def assemble_bundle(built_app: Path, version: str) -> Path:
    app_bundle = BUILD_DIR / BUNDLE_NAME
    if app_bundle.exists():
        shutil.rmtree(app_bundle)
    built_app.rename(app_bundle)
    update_info_plist(app_bundle / "Contents" / "Info.plist", version)
    return app_bundle


def sign_bundle(app_bundle: Path) -> None:
    info("Signing application bundle")
    run(["codesign", "--force", "--deep", "--sign", "-", str(app_bundle)])
    run(["codesign", "--verify", "--deep", "--strict", str(app_bundle)])


def smoke_test(app_bundle: Path, version: str) -> None:
    info("Running application smoke test")
    executable = app_bundle / "Contents" / "MacOS" / "repomaid"
    if not executable.is_file():
        fail(f"application executable not found: {executable}")

    env = os.environ.copy()
    env["QT_QPA_PLATFORM"] = "offscreen"
    try:
        result = subprocess.run(
            [str(executable), "--version"],
            capture_output=True,
            text=True,
            env=env,
            check=False,
            timeout=120,
        )
    except subprocess.TimeoutExpired:
        fail("application smoke test timed out")
    output = (result.stdout + result.stderr).strip()
    if result.returncode != 0:
        fail(f"application smoke test failed with exit code {result.returncode}: {output}")
    if output and version not in output:
        fail(f"unexpected --version output: {output}")
    if output:
        info(f"Smoke test passed: {output.splitlines()[-1]}")
    else:
        info("Smoke test passed (exit code 0)")


def create_dmg(app_bundle: Path, version: str, arch: str) -> Path:
    info("Building DMG")
    dmg_stage = BUILD_DIR / "dmg"
    if dmg_stage.exists():
        shutil.rmtree(dmg_stage)
    dmg_stage.mkdir(parents=True)
    run(["ditto", str(app_bundle), str(dmg_stage / app_bundle.name)])
    (dmg_stage / "Applications").symlink_to("/Applications")

    output = DIST_DIR / f"{APP_ID}-{version}-macos-{arch}.dmg"
    DIST_DIR.mkdir(parents=True, exist_ok=True)
    if output.exists():
        output.unlink()
    run(
        [
            "hdiutil",
            "create",
            "-volname",
            f"{APP_NAME} {version}",
            "-srcfolder",
            str(dmg_stage),
            "-ov",
            "-format",
            "UDZO",
            str(output),
        ]
    )
    if not output.is_file():
        fail(f"hdiutil did not create {output}")
    print(f"DMG created: {output}")
    return output


def check_dependencies() -> None:
    if sys.platform != "darwin":
        fail("macOS packaging must be run on macOS")
    if importlib.util.find_spec("PySide6") is None:
        fail("PySide6 is not installed. Install project dependencies first.")
    if importlib.util.find_spec("PyInstaller") is None:
        fail("PyInstaller is not installed. Install it with 'python -m pip install pyinstaller'.")
    for tool in ("codesign", "ditto", "hdiutil", "iconutil"):
        if shutil.which(tool) is None:
            fail(f"required macOS tool not found: {tool}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--no-fetch-breeze",
        action="store_true",
        help="Do not download Breeze icons when they are missing.",
    )
    parser.add_argument(
        "--skip-smoke-test",
        action="store_true",
        help="Skip the offscreen --version smoke test of the application bundle.",
    )
    args = parser.parse_args(argv)

    check_dependencies()
    version = read_version()
    arch = detect_arch()
    info(f"Repo Maid {version} | macOS {arch} | Python {sys.version.split()[0]}")

    breeze_icons_dir = ensure_breeze_assets(args.no_fetch_breeze)
    prepare_stage(version)
    icns_path = build_icns(ROOT_DIR / "data" / f"{APP_ID}.svg", BUILD_DIR)
    built_app = run_pyinstaller(STAGE_DIR, breeze_icons_dir, icns_path)
    app_bundle = assemble_bundle(built_app, version)
    sign_bundle(app_bundle)
    if not args.skip_smoke_test:
        smoke_test(app_bundle, version)
    create_dmg(app_bundle, version, arch)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
