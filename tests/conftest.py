import os
import shutil
import subprocess

import pytest
from PySide6.QtWidgets import QApplication


@pytest.fixture(scope="session")
def qapp() -> QApplication:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance()
    if app is None:
        app = QApplication(["pytest"])
    assert isinstance(app, QApplication)
    return app


@pytest.fixture(autouse=True)
def isolated_config_home(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg-config"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "xdg-data"))
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "xdg-cache"))


@pytest.fixture(scope="session")
def compiled_locale_dir(tmp_path_factory):
    from repomaid import i18n

    source_root = i18n.LOCALE_DIR
    target_root = tmp_path_factory.mktemp("locale")
    msgfmt = shutil.which("msgfmt")
    for po_path in source_root.glob("*/LC_MESSAGES/*.po"):
        relative = po_path.relative_to(source_root)
        target_po = target_root / relative
        target_po.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(po_path, target_po)
        mo_path = target_po.with_suffix(".mo")
        if msgfmt is not None:
            subprocess.run(
                [msgfmt, "--check", "-o", str(mo_path), str(po_path)],
                check=True,
            )
        else:
            i18n.compile_po_to_mo(po_path, mo_path)
    return target_root


@pytest.fixture(autouse=True)
def locale_catalog_dir(compiled_locale_dir, monkeypatch):
    from repomaid import i18n

    monkeypatch.setattr(i18n, "LOCALE_DIR", compiled_locale_dir)


@pytest.fixture(autouse=True)
def default_english_locale(monkeypatch, locale_catalog_dir):
    from PySide6.QtCore import QLocale

    from repomaid import i18n

    monkeypatch.delenv("REPOMAID_LANG", raising=False)
    monkeypatch.delenv("LANGUAGE", raising=False)
    monkeypatch.delenv("LC_ALL", raising=False)
    monkeypatch.delenv("LC_MESSAGES", raising=False)
    monkeypatch.setenv("LANG", "en_US.UTF-8")
    monkeypatch.setattr(QLocale, "system", lambda: QLocale("en_US"))
    i18n.set_language()
    yield
    i18n.set_language("en")
