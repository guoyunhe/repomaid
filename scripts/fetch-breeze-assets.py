"""Fetch KDE Breeze icons for macOS/Windows."""

from __future__ import annotations

import argparse
import posixpath
import urllib.error
import urllib.request
from pathlib import Path

# Prefer the GitHub mirror because invent.kde.org can reject CI runner requests.
BREEZE_ICONS_RAW_BASES = (
    "https://raw.githubusercontent.com/KDE/breeze-icons/master",
    "https://invent.kde.org/frameworks/breeze-icons/-/raw/master",
)

ICON_NAMES = (
    "edit-clear-history",
    "folder-open",
    "document-open",
    "user-trash",
)
ICON_SUBPATHS = (
    "actions/22",
    "places/22",
    "actions/24",
    "actions/16",
    "places/16",
)

MAX_SYMLINK_HOPS = 5


def _fetch_bytes(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "repomaid-fetch-breeze/1.0"})
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read()


def _fetch_svg_following_symlinks(base_url: str, repo_path: str) -> bytes | None:
    current_path = repo_path
    for _ in range(MAX_SYMLINK_HOPS + 1):
        url = f"{base_url}/{current_path}"
        try:
            data = _fetch_bytes(url)
        except urllib.error.HTTPError as error:
            if error.code == 404:
                return None
            raise

        text = data.decode("utf-8", errors="ignore").strip()
        if text.startswith("<") and "<svg" in text:
            return data

        # KDE git repositories store icon aliases as plain-text relative symlink targets.
        if not text or "\n" in text or len(text) > 256:
            return None
        current_dir = posixpath.dirname(current_path)
        current_path = posixpath.normpath(posixpath.join(current_dir, text))
    return None


def _write_index_theme(theme_dir: Path, name: str, comment: str) -> None:
    content = (
        "[Icon Theme]\n"
        f"Name={name}\n"
        f"Comment={comment}\n"
        "Directories=scalable/actions\n"
        "\n"
        "[scalable/actions]\n"
        "Size=22\n"
        "Context=Actions\n"
        "Type=Scalable\n"
        "MinSize=16\n"
        "MaxSize=256\n"
    )
    (theme_dir / "index.theme").write_text(content, encoding="utf-8")


def _to_dark_svg(svg_data: bytes) -> bytes:
    """Adapt KDE Breeze light SVG stylesheet color to Breeze Dark."""
    text = svg_data.decode("utf-8")
    return text.replace("#232629", "#fcfcfc").encode("utf-8")


def fetch_breeze_icons(output_dir: Path) -> None:
    icons_root = output_dir / "icons"
    light_dir = icons_root / "breeze"
    dark_dir = icons_root / "breeze-dark"
    light_actions = light_dir / "scalable" / "actions"
    dark_actions = dark_dir / "scalable" / "actions"
    light_actions.mkdir(parents=True, exist_ok=True)
    dark_actions.mkdir(parents=True, exist_ok=True)

    for icon_name in ICON_NAMES:
        svg_data: bytes | None = None
        last_error: str | None = None
        for subpath in ICON_SUBPATHS:
            repo_path = f"icons/{subpath}/{icon_name}.svg"
            for base_url in BREEZE_ICONS_RAW_BASES:
                try:
                    svg_data = _fetch_svg_following_symlinks(base_url, repo_path)
                except OSError as error:
                    last_error = f"{base_url}/{repo_path}: {error}"
                    continue
                if svg_data is not None:
                    print(f"Fetched {repo_path}")
                    break
            if svg_data is not None:
                break
        if svg_data is None:
            detail = f" ({last_error})" if last_error else ""
            raise RuntimeError(f"Could not find Breeze icon '{icon_name}' in 'icons'{detail}")
        (light_actions / f"{icon_name}.svg").write_bytes(svg_data)
        (dark_actions / f"{icon_name}.svg").write_bytes(_to_dark_svg(svg_data))

    _write_index_theme(light_dir, "breeze", "KDE Breeze icon subset")
    _write_index_theme(dark_dir, "breeze-dark", "KDE Breeze Dark icon subset")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Fetch KDE Breeze icons for macOS/Windows.")
    parser.add_argument(
        "--output",
        type=Path,
        default=Path(__file__).resolve().parents[1] / "repomaid" / "_breeze",
        help="Destination directory for generated Breeze assets (default: repomaid/_breeze).",
    )
    args = parser.parse_args(argv)

    output_dir: Path = args.output.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "__init__.py").write_text("", encoding="utf-8")

    fetch_breeze_icons(output_dir)
    print(f"Done. Breeze icons written to {output_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
