from PySide6.QtWidgets import QApplication

from repomaid.resources import app_icon


def test_app_icon_is_available_from_source_checkout(qapp: QApplication) -> None:
    assert not app_icon().isNull()
