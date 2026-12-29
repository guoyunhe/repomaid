#!/usr/bin/env bash
# Build an AppImage for Repo Maid with appimage-builder.
#
# The AppImage bundles PySide6-Essentials, including its Qt 6 libraries and
# plugins, and runs with the system python3 (3.11 or newer).

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

APP_ID="me.guoyunhe.repomaid"
BUILD_DIR="$ROOT_DIR/build/appimage"
DIST_DIR="$ROOT_DIR/dist"
ARCH="${ARCH:-$(uname -m)}"
SKIP_SMOKE_TEST="${SKIP_SMOKE_TEST:-0}"

info() { echo "==> $*"; }
die() { echo "error: $*" >&2; exit 1; }
need_cmd() { command -v "$1" >/dev/null 2>&1; }

case "$ARCH" in
  x86_64|amd64)
    ARCH=x86_64
    ;;
  aarch64|arm64)
    ARCH=aarch64
    ;;
  *)
    die "unsupported architecture: $ARCH"
    ;;
esac

VERSION="$(sed -n 's/^version = "\(.*\)"/\1/p' pyproject.toml | head -n1)"
[ -n "$VERSION" ] || die "cannot determine version from pyproject.toml"

missing=()
for cmd in appimage-builder fakeroot mksquashfs patchelf python3; do
  need_cmd "$cmd" || missing+=("$cmd")
done
if [ "${#missing[@]}" -gt 0 ]; then
  die "missing build dependencies: ${missing[*]} (install appimage-builder, fakeroot, squashfs-tools and patchelf)"
fi
python3 -m pip --version >/dev/null 2>&1 ||
  die "python3 pip is required to install PySide6-Essentials into the AppImage"

if need_cmd appstreamcli; then
  info "Validating AppStream metadata"
  appstreamcli validate --no-net "data/$APP_ID.metainfo.xml"
fi

export REPOMAID_VERSION="$VERSION"
export APPIMAGE_ARCH="$ARCH"

output="$DIST_DIR/${APP_ID}-${VERSION}-linux-${ARCH}.AppImage"
built="$ROOT_DIR/${APP_ID}-${VERSION}-linux-${ARCH}.AppImage"
mkdir -p "$DIST_DIR" "$BUILD_DIR"
rm -f "$output" "$built"

info "Building AppImage with appimage-builder"
appimage-builder \
  --recipe "$ROOT_DIR/AppImageBuilder.yml" \
  --appdir "$BUILD_DIR/AppDir" \
  --build-dir "$BUILD_DIR/builder" \
  --skip-tests

[ -f "$built" ] || die "appimage-builder did not create $built"
mv "$built" "$output"

if [ "$SKIP_SMOKE_TEST" != "1" ]; then
  info "Running AppImage smoke test"
  if ! version_output="$(QT_QPA_PLATFORM=offscreen "$output" --appimage-extract-and-run --version 2>&1)"; then
    die "AppImage smoke test failed: $version_output"
  fi
  case "$version_output" in
    *"$VERSION"*) ;;
    *) die "unexpected AppImage version output: $version_output" ;;
  esac
fi

echo "AppImage created: $output"
