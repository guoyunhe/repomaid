#!/usr/bin/env bash
# Build a standalone AppImage for Repo Maid.
#
# On openSUSE missing build dependencies are installed with zypper. When
# building outside openSUSE, or when local dependencies are unavailable, the
# build can be delegated to a podman container (USE_CONTAINER=auto|always|never).

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

APP_ID="me.guoyunhe.repomaid"
BUILD_DIR="$ROOT_DIR/build/appimage"
APPDIR="$BUILD_DIR/AppDir"
DIST_DIR="$ROOT_DIR/dist"

PYTHON="${PYTHON:-python3}"
ARCH="${ARCH:-$(uname -m)}"
USE_CONTAINER="${USE_CONTAINER:-auto}"
IN_CONTAINER="${IN_CONTAINER:-0}"
CONTAINER_IMAGE="${CONTAINER_IMAGE:-registry.opensuse.org/opensuse/tumbleweed}"
APPIMAGETOOL_URL="${APPIMAGETOOL_URL:-https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-${ARCH}.AppImage}"
SKIP_SMOKE_TEST="${SKIP_SMOKE_TEST:-0}"

VERSION="$(sed -n 's/^version = "\(.*\)"/\1/p' pyproject.toml | head -n1)"
[ -n "$VERSION" ] || { echo "error: cannot determine version from pyproject.toml" >&2; exit 1; }

info() { echo "==> $*"; }
die() { echo "error: $*" >&2; exit 1; }
need_cmd() { command -v "$1" >/dev/null 2>&1; }

python_packages() {
  local pyver="$1" module="$2" pkg
  for pkg in "${pyver}-${module}" "python3-${module}"; do
    if zypper --non-interactive --quiet info "$pkg" >/dev/null 2>&1; then
      echo "$pkg"
      return 0
    fi
  done
  return 1
}

zypper_install() {
  local packages=("$@")
  if [ "${#packages[@]}" -eq 0 ]; then
    return 0
  fi
  info "Installing packages with zypper: ${packages[*]}"
  local cmd=(zypper --non-interactive --gpg-auto-import-keys install --auto-agree-with-licenses "${packages[@]}")
  if [ "$(id -u)" -eq 0 ]; then
    "${cmd[@]}"
  elif need_cmd sudo; then
    sudo "${cmd[@]}"
  else
    echo "error: zypper needs root privileges to install: ${packages[*]}" >&2
    return 1
  fi
}

dependencies_ready() {
  need_cmd make && need_cmd msgfmt && need_cmd curl && need_cmd objdump && need_cmd file &&
    need_cmd "$PYTHON" && "$PYTHON" -c 'import PySide6, PyInstaller' >/dev/null 2>&1
}

install_dependencies_zypper() {
  need_cmd zypper || return 1

  local packages=()
  need_cmd make || packages+=(make)
  need_cmd msgfmt || packages+=(gettext-tools)
  need_cmd curl || packages+=(curl)
  need_cmd objdump || packages+=(binutils)
  need_cmd file || packages+=(file)
  need_cmd "$PYTHON" || packages+=(python3)
  if [ "${#packages[@]}" -gt 0 ]; then
    zypper_install "${packages[@]}" || return 1
  fi
  need_cmd "$PYTHON" || {
    echo "error: $PYTHON is still unavailable after installing packages" >&2
    return 1
  }

  local pyver
  pyver="$("$PYTHON" -c 'import sys; print(f"python{sys.version_info[0]}{sys.version_info[1]}")')"

  local pkg
  if ! "$PYTHON" -c 'import PySide6' >/dev/null 2>&1; then
    pkg="$(python_packages "$pyver" pyside6)" || {
      echo "error: no PySide6 package found for $pyver" >&2
      return 1
    }
    zypper_install "$pkg" || return 1
  fi

  if ! "$PYTHON" -m PyInstaller --version >/dev/null 2>&1; then
    pkg="$(python_packages "$pyver" PyInstaller)" || {
      echo "error: no PyInstaller package found for $pyver" >&2
      return 1
    }
    zypper_install "$pkg" || return 1
  fi

  dependencies_ready
}

ensure_dependencies() {
  if dependencies_ready; then
    return 0
  fi
  if need_cmd zypper; then
    if install_dependencies_zypper; then
      return 0
    fi
  fi
  return 1
}

run_in_container() {
  need_cmd podman || die "podman is required for container builds"
  info "Building inside podman container $CONTAINER_IMAGE"
  local zypper_cache="$BUILD_DIR/zypper-cache"
  mkdir -p "$zypper_cache"
  podman run --rm \
    --network=host \
    --security-opt label=disable \
    -v "$ROOT_DIR:$ROOT_DIR" \
    -v "$zypper_cache:/var/cache/zypp" \
    -w "$ROOT_DIR" \
    -e USE_CONTAINER=never \
    -e IN_CONTAINER=1 \
    -e ARCH="$ARCH" \
    -e SKIP_SMOKE_TEST="$SKIP_SMOKE_TEST" \
    -e APPIMAGETOOL_URL="$APPIMAGETOOL_URL" \
    "$CONTAINER_IMAGE" \
    bash "$ROOT_DIR/scripts/build-appimage.sh"
}

prepare_build() {
  info "Compiling translations"
  make mo

  rm -rf "$APPDIR" "$BUILD_DIR/stage" "$BUILD_DIR/dist" "$BUILD_DIR/pyinstaller" "$BUILD_DIR/spec"
  mkdir -p "$BUILD_DIR/stage/data" "$BUILD_DIR/stage/po" "$BUILD_DIR/stage/meta"

  cp "data/$APP_ID.svg" "$BUILD_DIR/stage/data/"

  shopt -s nullglob
  local mo_files=(po/*/LC_MESSAGES/*.mo)
  shopt -u nullglob
  [ "${#mo_files[@]}" -gt 0 ] || die "no compiled .mo files found; check translations"
  local mo rel
  for mo in "${mo_files[@]}"; do
    rel="${mo#po/}"
    mkdir -p "$BUILD_DIR/stage/po/$(dirname "$rel")"
    cp "$mo" "$BUILD_DIR/stage/po/$rel"
  done

  local dist_info="$BUILD_DIR/stage/meta/repo_maid-${VERSION}.dist-info"
  mkdir -p "$dist_info"
  cat >"$dist_info/METADATA" <<EOF
Metadata-Version: 2.1
Name: repo-maid
Version: ${VERSION}
EOF
}

run_pyinstaller() {
  info "Bundling application with PyInstaller"
  PYTHONPATH="$BUILD_DIR/stage/meta${PYTHONPATH:+:$PYTHONPATH}" \
    "$PYTHON" -m PyInstaller \
    --noconfirm \
    --clean \
    --onedir \
    --name repo-maid \
    --distpath "$BUILD_DIR/dist" \
    --workpath "$BUILD_DIR/pyinstaller" \
    --specpath "$BUILD_DIR/spec" \
    --paths "$ROOT_DIR" \
    --add-data "$BUILD_DIR/stage/data:data" \
    --add-data "$BUILD_DIR/stage/po:po" \
    "$ROOT_DIR/repomaid/__main__.py"
}

render_png_icon() {
  "$PYTHON" - "data/$APP_ID.svg" "$1" <<'PY'
import sys

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QImage, QPainter
from PySide6.QtSvg import QSvgRenderer

source, target = sys.argv[1], sys.argv[2]
renderer = QSvgRenderer(source)
if not renderer.isValid():
    raise SystemExit(f"error: invalid SVG icon: {source}")
image = QImage(256, 256, QImage.Format.Format_ARGB32)
image.fill(Qt.GlobalColor.transparent)
painter = QPainter(image)
renderer.render(painter, QRectF(0, 0, 256, 256))
painter.end()
if not image.save(target):
    raise SystemExit(f"error: cannot write PNG icon: {target}")
PY
}

assemble_appdir() {
  info "Assembling AppDir"
  mkdir -p \
    "$APPDIR/usr/bin" \
    "$APPDIR/usr/lib" \
    "$APPDIR/usr/share/applications" \
    "$APPDIR/usr/share/metainfo" \
    "$APPDIR/usr/share/icons/hicolor/256x256/apps" \
    "$APPDIR/usr/share/icons/hicolor/scalable/apps"

  mv "$BUILD_DIR/dist/repo-maid" "$APPDIR/usr/lib/repo-maid"

  install -m644 "data/$APP_ID.desktop" "$APPDIR/$APP_ID.desktop"
  install -m644 "data/$APP_ID.desktop" "$APPDIR/usr/share/applications/$APP_ID.desktop"
  install -m644 "data/$APP_ID.metainfo.xml" "$APPDIR/usr/share/metainfo/$APP_ID.appdata.xml"
  install -m644 "data/$APP_ID.svg" "$APPDIR/usr/share/icons/hicolor/scalable/apps/$APP_ID.svg"
  render_png_icon "$APPDIR/$APP_ID.png"
  install -m644 "$APPDIR/$APP_ID.png" "$APPDIR/usr/share/icons/hicolor/256x256/apps/$APP_ID.png"

  cat >"$APPDIR/AppRun" <<'EOF'
#!/bin/sh
set -eu
HERE="$(cd "$(dirname "$0")" && pwd)"
export APPDIR="$HERE"
export PATH="$HERE/usr/bin:${PATH}"
export XDG_DATA_DIRS="$HERE/usr/share:${XDG_DATA_DIRS:-/usr/local/share:/usr/share}"
exec "$HERE/usr/bin/repo-maid" "$@"
EOF
  chmod +x "$APPDIR/AppRun"

  cat >"$APPDIR/usr/bin/repo-maid" <<'EOF'
#!/bin/sh
set -eu
HERE="$(cd "$(dirname "$0")" && pwd)"
if [ -z "${APPDIR:-}" ]; then
  APPDIR="$(cd "$HERE/../.." && pwd)"
  export APPDIR
fi
exec "$APPDIR/usr/lib/repo-maid/repo-maid" "$@"
EOF
  chmod +x "$APPDIR/usr/bin/repo-maid"
}

package_appimage() {
  info "Downloading appimagetool"
  local tools_dir="$BUILD_DIR/tools"
  local appimagetool="$tools_dir/appimagetool-${ARCH}.AppImage"
  if [ ! -x "$appimagetool" ]; then
    mkdir -p "$tools_dir"
    curl -fsSL --retry 3 -o "$appimagetool" "$APPIMAGETOOL_URL"
    chmod +x "$appimagetool"
  fi

  if need_cmd appstreamcli; then
    info "Validating AppStream metadata"
    appstreamcli validate --no-net "data/$APP_ID.metainfo.xml"
  fi

  info "Building AppImage"
  local output="$DIST_DIR/${APP_ID}-${VERSION}-${ARCH}.AppImage"
  mkdir -p "$DIST_DIR"
  rm -f "$output"

  local args=(--appimage-extract-and-run)
  if ! need_cmd appstreamcli && ! need_cmd appstream-util; then
    args+=(--no-appstream)
  fi

  ARCH="$ARCH" "$appimagetool" "${args[@]}" "$APPDIR" "$output"

  if [ "$SKIP_SMOKE_TEST" != "1" ]; then
    info "Running AppImage smoke test"
    local version_output
    version_output="$(QT_QPA_PLATFORM=offscreen "$output" --appimage-extract-and-run --version 2>&1)" ||
      die "AppImage smoke test failed: $version_output"
    case "$version_output" in
      *"$VERSION"*) ;;
      *) die "unexpected AppImage version output: $version_output" ;;
    esac
  fi

  echo "AppImage created: $output"
}

if [ "$IN_CONTAINER" != "1" ]; then
  case "$USE_CONTAINER" in
    always|1|true|yes)
      run_in_container
      exit 0
      ;;
    never|0|false|no)
      ensure_dependencies || die "missing build dependencies; install them with zypper or set USE_CONTAINER=auto"
      ;;
    auto)
      if need_cmd zypper; then
        if ! ensure_dependencies; then
          if need_cmd podman; then
            run_in_container
            exit 0
          fi
          die "failed to install build dependencies with zypper"
        fi
      elif need_cmd podman; then
        run_in_container
        exit 0
      else
        die "missing build dependencies and neither zypper nor podman is available"
      fi
      ;;
    *)
      die "invalid USE_CONTAINER=$USE_CONTAINER (expected auto, always, or never)"
      ;;
  esac
else
  ensure_dependencies || die "failed to install build dependencies in container"
fi

prepare_build
run_pyinstaller
assemble_appdir
package_appimage
