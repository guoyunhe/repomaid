from __future__ import annotations

import ast
import gettext
import io
import logging
import os
import struct
import sys
from pathlib import Path
from typing import TYPE_CHECKING

from repomaid import APP_ID

if TYPE_CHECKING:
    from PySide6.QtCore import QCoreApplication, QTranslator

logger = logging.getLogger(__name__)

DOMAIN = APP_ID
_PACKAGE_LOCALE_DIR = Path(__file__).resolve().parent / "locale"
_SOURCE_LOCALE_DIR = Path(__file__).resolve().parent.parent / "po"
SUPPORTED_LANGUAGES = ("zh_CN", "zh_TW")
_ENV_VARS = ("REPOMAID_LANG", "LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG")


def _has_catalogs(directory: Path) -> bool:
    if not directory.is_dir():
        return False
    return any(directory.glob(f"*/LC_MESSAGES/{DOMAIN}.mo")) or any(
        directory.glob(f"*/LC_MESSAGES/{DOMAIN}.po")
    )


def _resolve_locale_dir() -> Path:
    candidates = (
        _PACKAGE_LOCALE_DIR,
        Path(sys.executable).resolve().parent / "repomaid" / "locale",
        _SOURCE_LOCALE_DIR,
    )
    for candidate in candidates:
        if _has_catalogs(candidate):
            return candidate
    return _PACKAGE_LOCALE_DIR if _PACKAGE_LOCALE_DIR.is_dir() else _SOURCE_LOCALE_DIR


LOCALE_DIR = _resolve_locale_dir()

_translation: gettext.NullTranslations = gettext.NullTranslations()
_language = "en"
_manual_language: str | None = None
_last_env_snapshot: tuple[str | None, ...] | None = None
_qt_translator: QTranslator | None = None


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
    if lowered in {"c", "posix", "en"} or lowered.startswith("en_"):
        return "en"
    if lowered == "zh":
        return "zh_CN"
    if lowered.startswith("zh_"):
        tokens = set(lowered.split("_"))
        if tokens & {"tw", "hk", "mo", "hant", "cht"} or "hant" in lowered:
            return "zh_TW"
        return "zh_CN"
    return code


def _detect_qt_language() -> str | None:
    try:
        from PySide6.QtCore import QLocale
    except ImportError:
        return None
    locale = QLocale.system()
    candidates: list[str] = list(locale.uiLanguages())
    name = locale.name()
    if name:
        candidates.append(name)

    fallback: str | None = None
    for candidate in candidates:
        normalized = normalize_language(candidate)
        if not normalized:
            continue
        if normalized == "en" or normalized in SUPPORTED_LANGUAGES:
            return normalized
        if fallback is None:
            fallback = normalized
    return fallback


def _detect_language() -> str | None:
    override = os.environ.get("REPOMAID_LANG")
    if override:
        return normalize_language(override)
    if sys.platform in ("win32", "darwin"):
        return _detect_qt_language()
    for variable in ("LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG"):
        value = os.environ.get(variable)
        if not value:
            continue
        for candidate in value.split(":"):
            normalized = normalize_language(candidate)
            if normalized:
                return normalized
    return _detect_qt_language()


def _unquote_po_string(token: str) -> str:
    stripped = token.strip()
    if not (len(stripped) >= 2 and stripped[0] == '"' and stripped[-1] == '"'):
        raise ValueError(f"Expected quoted PO string literal, got: {token!r}")
    value = ast.literal_eval(stripped)
    if not isinstance(value, str):
        raise ValueError(f"PO literal did not evaluate to str: {token!r}")
    return value


def _parse_po(po_path: Path) -> dict[bytes, bytes]:
    messages: dict[bytes, bytes] = {}
    msgctxt: str | None = None
    msgid: str | None = None
    msgid_plural: str | None = None
    msgstr: dict[int, str] = {}
    section: str | None = None
    plural_index = 0
    fuzzy = False

    def flush() -> None:
        nonlocal msgctxt, msgid, msgid_plural, msgstr, section, plural_index, fuzzy
        if msgid is not None and not fuzzy:
            key_text = f"{msgctxt}\x04{msgid}" if msgctxt is not None else msgid
            if msgid_plural is not None:
                key_text = f"{key_text}\x00{msgid_plural}"
                max_index = max(msgstr) if msgstr else -1
                values = [msgstr.get(i, "") for i in range(max_index + 1)]
                has_translation = any(values)
                val_text = "\x00".join(values)
            else:
                val_text = msgstr.get(0, "")
                has_translation = bool(val_text)
            if has_translation:
                messages[key_text.encode("utf-8")] = val_text.encode("utf-8")
        msgctxt = None
        msgid = None
        msgid_plural = None
        msgstr = {}
        section = None
        plural_index = 0
        fuzzy = False

    for raw_line in po_path.read_text(encoding="utf-8-sig").splitlines():
        line = raw_line.strip()
        if not line:
            flush()
            continue
        if line.startswith("#"):
            if line.startswith("#,"):
                flags = {flag.strip() for flag in line[2:].split(",")}
                if "fuzzy" in flags:
                    fuzzy = True
            continue
        if line.startswith("msgctxt "):
            msgctxt = _unquote_po_string(line[8:])
            section = "msgctxt"
        elif line.startswith("msgid_plural "):
            msgid_plural = _unquote_po_string(line[13:])
            section = "msgid_plural"
        elif line.startswith("msgid "):
            msgid = _unquote_po_string(line[6:])
            section = "msgid"
        elif line.startswith("msgstr["):
            close = line.index("]")
            plural_index = int(line[7:close])
            msgstr[plural_index] = _unquote_po_string(line[close + 1 :])
            section = "msgstr"
        elif line.startswith("msgstr "):
            plural_index = 0
            msgstr[0] = _unquote_po_string(line[7:])
            section = "msgstr"
        elif line.startswith('"'):
            chunk = _unquote_po_string(line)
            if section == "msgctxt" and msgctxt is not None:
                msgctxt += chunk
            elif section == "msgid" and msgid is not None:
                msgid += chunk
            elif section == "msgid_plural" and msgid_plural is not None:
                msgid_plural += chunk
            elif section == "msgstr":
                msgstr[plural_index] = msgstr.get(plural_index, "") + chunk
        else:
            raise ValueError(f"Unsupported PO syntax in {po_path}: {raw_line!r}")

    flush()
    return messages


def compile_po_bytes(po_path: Path) -> bytes:
    """Compile a UTF-8 gettext .po file into little-endian .mo binary bytes."""
    messages = _parse_po(po_path)
    keys = sorted(messages)
    count = len(keys)
    orig_table_offset = 28
    trans_table_offset = orig_table_offset + count * 8
    strings_offset = trans_table_offset + count * 8

    orig_entries: list[tuple[int, int]] = []
    trans_entries: list[tuple[int, int]] = []
    orig_blob = bytearray()
    trans_blob = bytearray()

    for key in keys:
        orig_entries.append((len(key), strings_offset + len(orig_blob)))
        orig_blob.extend(key)
        orig_blob.append(0)

    trans_base = strings_offset + len(orig_blob)
    for key in keys:
        value = messages[key]
        trans_entries.append((len(value), trans_base + len(trans_blob)))
        trans_blob.extend(value)
        trans_blob.append(0)

    header = struct.pack(
        "<Iiiiiii",
        0x950412DE,
        0,
        count,
        orig_table_offset,
        trans_table_offset,
        0,
        0,
    )
    orig_table = b"".join(struct.pack("<ii", length, offset) for length, offset in orig_entries)
    trans_table = b"".join(struct.pack("<ii", length, offset) for length, offset in trans_entries)
    return header + orig_table + trans_table + bytes(orig_blob) + bytes(trans_blob)


def compile_po_to_mo(po_path: Path, mo_path: Path) -> None:
    """Compile a .po file and write the resulting .mo catalog to disk."""
    mo_path.parent.mkdir(parents=True, exist_ok=True)
    mo_path.write_bytes(compile_po_bytes(po_path))


def _load_catalog(code: str) -> gettext.NullTranslations:
    try:
        return gettext.translation(
            DOMAIN,
            localedir=str(LOCALE_DIR),
            languages=[code],
            fallback=False,
        )
    except OSError:
        po_path = LOCALE_DIR / code / "LC_MESSAGES" / f"{DOMAIN}.po"
        if po_path.is_file():
            return gettext.GNUTranslations(io.BytesIO(compile_po_bytes(po_path)))
        logger.warning("Translation catalog for %r not found under %s", code, LOCALE_DIR)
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


def install_qt_translator(app: QCoreApplication) -> QTranslator | None:
    """Install Qt's built-in translator for the active language."""
    global _qt_translator
    try:
        from PySide6.QtCore import QLibraryInfo, QTranslator
    except ImportError:
        return None

    if _qt_translator is not None:
        app.removeTranslator(_qt_translator)
        _qt_translator = None

    code = current_language()
    if not code or code == "en":
        return None

    candidates = (
        LOCALE_DIR / "qt",
        _PACKAGE_LOCALE_DIR / "qt",
        Path(sys.executable).resolve().parent / "repomaid" / "locale" / "qt",
        Path(QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)),
    )
    qm_name = f"qtbase_{code}"
    for candidate in candidates:
        if not candidate.is_dir():
            continue
        translator = QTranslator()
        if translator.load(qm_name, str(candidate)):
            app.installTranslator(translator)
            _qt_translator = translator
            return translator
    return None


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
