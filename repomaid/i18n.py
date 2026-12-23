from __future__ import annotations

import ast
import gettext
import io
import os
import struct
from pathlib import Path

from repomaid import APP_ID

DOMAIN = APP_ID
LOCALE_DIR = Path(__file__).resolve().parent / "locale"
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


def _unquote_po_string(value: str) -> str:
    value = value.strip()
    try:
        parsed = ast.literal_eval(value)
    except (SyntaxError, ValueError):
        return value.strip('"')
    return parsed if isinstance(parsed, str) else ""


def _parse_po(path: Path) -> list[tuple[str, str]]:
    entries: list[tuple[str, str]] = []
    msgid_parts: list[str] = []
    msgstr_parts: list[str] = []
    state: str | None = None

    def flush() -> None:
        nonlocal state
        if msgid_parts or msgstr_parts:
            entries.append(("".join(msgid_parts), "".join(msgstr_parts)))
        msgid_parts.clear()
        msgstr_parts.clear()
        state = None

    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line:
            flush()
            continue
        if line.startswith("#"):
            continue
        if line.startswith("msgid "):
            if msgid_parts or msgstr_parts:
                flush()
            msgid_parts.append(_unquote_po_string(line[6:]))
            state = "id"
        elif line.startswith("msgstr "):
            msgstr_parts.append(_unquote_po_string(line[7:]))
            state = "str"
        elif line.startswith('"'):
            if state == "id":
                msgid_parts.append(_unquote_po_string(line))
            elif state == "str":
                msgstr_parts.append(_unquote_po_string(line))
    flush()
    return entries


def _compile_mo(entries: list[tuple[str, str]]) -> bytes:
    pairs = sorted(
        (
            (msgid.encode("utf-8"), msgstr.encode("utf-8"))
            for msgid, msgstr in entries
            if msgid or msgstr
        ),
        key=lambda pair: pair[0],
    )
    count = len(pairs)
    originals_offset = 7 * 4
    translations_offset = originals_offset + 8 * count
    strings_offset = translations_offset + 8 * count

    original_blob = bytearray()
    original_table: list[tuple[int, int]] = []
    for msgid, _msgstr in pairs:
        original_table.append((len(msgid), strings_offset + len(original_blob)))
        original_blob.extend(msgid)
        original_blob.append(0)

    translations_start = strings_offset + len(original_blob)
    translation_blob = bytearray()
    translation_table: list[tuple[int, int]] = []
    for _msgid, msgstr in pairs:
        translation_table.append((len(msgstr), translations_start + len(translation_blob)))
        translation_blob.extend(msgstr)
        translation_blob.append(0)

    header = struct.pack(
        "<IIIIIII",
        0x950412DE,
        0,
        count,
        originals_offset,
        translations_offset,
        0,
        0,
    )
    original_table_bytes = b"".join(
        struct.pack("<II", length, offset) for length, offset in original_table
    )
    translation_table_bytes = b"".join(
        struct.pack("<II", length, offset) for length, offset in translation_table
    )
    return (
        header
        + original_table_bytes
        + translation_table_bytes
        + bytes(original_blob)
        + bytes(translation_blob)
    )


def _translation_from_po(path: Path) -> gettext.NullTranslations:
    try:
        data = _compile_mo(_parse_po(path))
        return gettext.GNUTranslations(io.BytesIO(data))
    except (OSError, UnicodeError, struct.error, EOFError):
        return gettext.NullTranslations()


def _load_catalog(code: str) -> gettext.NullTranslations:
    catalog_dir = LOCALE_DIR / code / "LC_MESSAGES"
    mo_path = catalog_dir / f"{DOMAIN}.mo"
    if mo_path.is_file():
        try:
            return gettext.translation(
                DOMAIN,
                localedir=str(LOCALE_DIR),
                languages=[code],
                fallback=True,
            )
        except OSError:
            pass
    po_path = catalog_dir / f"{DOMAIN}.po"
    if po_path.is_file():
        return _translation_from_po(po_path)
    return gettext.NullTranslations()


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
