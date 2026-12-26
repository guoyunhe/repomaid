import sys
from pathlib import Path

import pytest
from PySide6.QtCore import QLocale, Qt
from PySide6.QtWidgets import QApplication

from repomaid import APP_ID, i18n
from repomaid.cleanup import CleanupPlan, format_cleanup_plan
from repomaid.config import Config
from repomaid.i18n import _, normalize_language
from repomaid.window import MainWindow


def test_translation_catalogs_use_application_id() -> None:
    assert i18n.DOMAIN == APP_ID
    assert i18n.LOCALE_DIR.joinpath("zh_CN", "LC_MESSAGES", f"{APP_ID}.po").is_file()
    assert i18n.LOCALE_DIR.joinpath("zh_TW", "LC_MESSAGES", f"{APP_ID}.po").is_file()


def test_runtime_loading_uses_compiled_mo_catalogs() -> None:
    assert i18n.LOCALE_DIR.joinpath("zh_CN", "LC_MESSAGES", f"{APP_ID}.mo").is_file()
    assert i18n.LOCALE_DIR.joinpath("zh_TW", "LC_MESSAGES", f"{APP_ID}.mo").is_file()


def test_normalize_language() -> None:
    assert normalize_language("zh_CN.UTF-8") == "zh_CN"
    assert normalize_language("zh-Hans-CN") == "zh_CN"
    assert normalize_language("zh_TW") == "zh_TW"
    assert normalize_language("zh-Hant-TW") == "zh_TW"
    assert normalize_language("zh_HK") == "zh_TW"
    assert normalize_language("zh-CHT") == "zh_TW"
    assert normalize_language("en_US.UTF-8") == "en"
    assert normalize_language("en-Latn-US") == "en"
    assert normalize_language("en-Latn") == "en"


def test_simplified_and_traditional_chinese_translations() -> None:
    i18n.set_language("zh_CN")
    assert _("Auto Clean") == "自动清理"
    assert _("Name") == "名称"
    assert _("Estimated space to free: {size}").format(size="1 KB") == "预计释放空间：1 KB"  # noqa: RUF001
    assert format_cleanup_plan(CleanupPlan()) == "预计释放空间：0 B"  # noqa: RUF001

    i18n.set_language("zh_TW")
    assert _("Auto Clean") == "自動清理"
    assert _("Name") == "名稱"
    assert _("Estimated space to free: {size}").format(size="1 KB") == "預計釋放空間：1 KB"  # noqa: RUF001
    assert format_cleanup_plan(CleanupPlan()) == "預計釋放空間：0 B"  # noqa: RUF001


def test_window_uses_environment_language(qapp: QApplication, tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setenv("LANGUAGE", "zh_CN")
    window = MainWindow(config=Config(tmp_path / "config.json"))

    assert window._scan_button.text() == "扫描文件夹…"
    assert window._auto_clean_button.text() == "自动清理"
    assert (
        window.repository_model.headerData(
            0, Qt.Orientation.Horizontal, Qt.ItemDataRole.DisplayRole
        )
        == "名称"
    )

    window.close()


class _FakeLocale:
    def __init__(self, ui_languages: list[str], name: str) -> None:
        self._ui_languages = ui_languages
        self._name = name

    def uiLanguages(self) -> list[str]:
        return list(self._ui_languages)

    def name(self) -> str:
        return self._name


def _clear_locale_env(monkeypatch) -> None:
    for variable in ("REPOMAID_LANG", "LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG"):
        monkeypatch.delenv(variable, raising=False)


@pytest.mark.parametrize(
    ("ui_languages", "name", "expected_lang", "expected_text"),
    [
        (["zh-Hant-TW", "zh-TW", "en-Latn-US", "en-US"], "zh_TW", "zh_TW", "自動清理"),
        (["zh-Hans-CN", "zh-CN", "en-US"], "zh_CN", "zh_CN", "自动清理"),
        (["en-Latn-US", "en-US"], "zh_TW", "en", "Auto Clean"),
        (["ja-JP", "zh-Hant-TW", "en-US"], "ja_JP", "zh_TW", "自動清理"),
        ([], "zh_CN", "zh_CN", "自动清理"),
    ],
)
def test_qt_locale_fallback(
    monkeypatch,
    ui_languages: list[str],
    name: str,
    expected_lang: str,
    expected_text: str,
) -> None:
    _clear_locale_env(monkeypatch)
    monkeypatch.setattr(QLocale, "system", lambda: _FakeLocale(ui_languages, name))

    assert i18n.refresh() == expected_lang
    assert _("Auto Clean") == expected_text


def test_environment_variable_overrides_qt_locale(monkeypatch) -> None:
    monkeypatch.setattr(sys, "platform", "linux")
    _clear_locale_env(monkeypatch)
    monkeypatch.setattr(QLocale, "system", lambda: _FakeLocale(["zh-Hant-TW", "zh-TW"], "zh_TW"))
    monkeypatch.setenv("LANGUAGE", "zh_CN")

    assert i18n.refresh() == "zh_CN"
    assert _("Auto Clean") == "自动清理"


def test_windows_uses_qt_locale_even_when_lang_env_is_set(monkeypatch) -> None:
    monkeypatch.setattr(sys, "platform", "win32")
    _clear_locale_env(monkeypatch)
    monkeypatch.setenv("LANG", "en_US.UTF-8")
    monkeypatch.setenv("LANGUAGE", "en_US")
    monkeypatch.setattr(QLocale, "system", lambda: _FakeLocale(["zh-Hant-TW", "zh-TW"], "en_US"))

    assert i18n.refresh() == "zh_TW"
    assert _("Auto Clean") == "自動清理"


def test_macos_uses_qt_locale_even_when_lang_env_is_set(monkeypatch) -> None:
    monkeypatch.setattr(sys, "platform", "darwin")
    _clear_locale_env(monkeypatch)
    monkeypatch.setenv("LANG", "en_US.UTF-8")
    monkeypatch.setenv("LANGUAGE", "en_US")
    monkeypatch.setattr(QLocale, "system", lambda: _FakeLocale(["zh-Hant-TW", "zh-TW"], "en_US"))

    assert i18n.refresh() == "zh_TW"
    assert _("Auto Clean") == "自動清理"


def test_windows_repomaid_lang_overrides_qt_locale(monkeypatch) -> None:
    monkeypatch.setattr(sys, "platform", "win32")
    _clear_locale_env(monkeypatch)
    monkeypatch.setenv("REPOMAID_LANG", "zh_CN")
    monkeypatch.setattr(QLocale, "system", lambda: _FakeLocale(["zh-Hant-TW", "zh-TW"], "zh_TW"))

    assert i18n.refresh() == "zh_CN"
    assert _("Auto Clean") == "自动清理"


def test_compile_po_bytes_handles_utf8_bom(tmp_path: Path) -> None:
    po_path = tmp_path / "bom.po"
    po_content = (
        'msgid ""\n'
        'msgstr ""\n'
        '"Content-Type: text/plain; charset=UTF-8\\n"\n\n'
        'msgid "Auto Clean"\n'
        'msgstr "自動清理"\n'
    )
    po_path.write_bytes(b"\xef\xbb\xbf" + po_content.encode("utf-8"))

    mo_bytes = i18n.compile_po_bytes(po_path)
    assert len(mo_bytes) > 0


def test_install_qt_translator_loads_for_chinese_and_clears_for_english(qapp: QApplication) -> None:
    i18n.set_language("zh_TW")
    translator = i18n.install_qt_translator(qapp)
    assert translator is not None
    assert not translator.isEmpty()

    i18n.set_language("en")
    assert i18n.install_qt_translator(qapp) is None
