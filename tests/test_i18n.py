from pathlib import Path

from PySide6.QtCore import Qt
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
    assert normalize_language("en_US.UTF-8") == "en"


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
