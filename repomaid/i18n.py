from __future__ import annotations

import gettext
import os
from pathlib import Path

from repomaid import APP_ID

DOMAIN = APP_ID
_PACKAGE_LOCALE_DIR = Path(__file__).resolve().parent / "locale"
_SOURCE_LOCALE_DIR = Path(__file__).resolve().parent.parent / "po"
LOCALE_DIR = _PACKAGE_LOCALE_DIR if _PACKAGE_LOCALE_DIR.is_dir() else _SOURCE_LOCALE_DIR
SUPPORTED_LANGUAGES = ("zh_CN", "zh_TW")
_ENV_VARS = ("REPOMAID_LANG", "LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG")

_translation: gettext.NullTranslations = gettext.NullTranslations()
_language = "en"
_manual_language: str | None = None
_last_env_snapshot: tuple[str | None, ...] | None = None


def _env_snapshot() -> tuple[str | None, ...]:
    return tuple(os.environ.get(variable) for variable in _ENV_VARS)


def normalize_language(language: str | None) -> str | None:
    if not language:
        return None
    code = language.strip().split(":", 1)[0]
    if not code:
        return None
    code = code.split(".", 1)[0].split("@", 1)[0].replace("-", "_")
    lowered = code.lower()
    if lowered in {"c", "posix", "en", "en_us", "en_gb", "en_au", "en_ca"}:
        return "en"
    if lowered == "zh":
        return "zh_CN"
    if lowered.startswith("zh_"):
        tokens = set(lowered.split("_"))
        if tokens & {"tw", "hk", "mo", "hant"} or "hant" in lowered:
            return "zh_TW"
        return "zh_CN"
    return code


def _detect_language() -> str | None:
    override = os.environ.get("REPOMAID_LANG")
    if override:
        return normalize_language(override)
    for variable in ("LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG"):
        value = os.environ.get(variable)
        if not value:
            continue
        for candidate in value.split(":"):
            normalized = normalize_language(candidate)
            if normalized:
                return normalized
    return None


def _load_catalog(code: str) -> gettext.NullTranslations:
    try:
        return gettext.translation(
            DOMAIN,
            localedir=str(LOCALE_DIR),
            languages=[code],
            fallback=True,
        )
    except OSError:
        return gettext.NullTranslations()


def set_language(language: str | None = None) -> str:
    global _language, _manual_language, _last_env_snapshot, _translation

    if language is None:
        _manual_language = None
        _last_env_snapshot = _env_snapshot()
        code = _detect_language()
    else:
        _manual_language = language
        _last_env_snapshot = _env_snapshot()
        code = normalize_language(language)
    if not code or code == "en":
        _translation = gettext.NullTranslations()
        _language = "en"
        return _language

    _translation = _load_catalog(code)
    _language = code
    return _language


def refresh() -> str:
    return set_language(None)


def current_language() -> str:
    return _language


def _ensure_language() -> None:
    if _manual_language is None and _env_snapshot() != _last_env_snapshot:
        set_language(None)


def _(message: str) -> str:
    _ensure_language()
    return _translation.gettext(message)


def ngettext(singular: str, plural: str, count: int) -> str:
    _ensure_language()
    return _translation.ngettext(singular, plural, count)


set_language(None)
