from __future__ import annotations

import logging
import sys

from PySide6.QtCore import QCommandLineParser
from PySide6.QtWidgets import QApplication

from repomaid import APP_DESCRIPTION, APP_ID, APP_NAME, __version__, i18n
from repomaid.i18n import _
from repomaid.resources import app_icon
from repomaid.theme import apply_platform_theme
from repomaid.window import MainWindow

logger = logging.getLogger(__name__)


def create_application(argv: list[str] | None = None) -> QApplication:
    app = QApplication(argv if argv is not None else sys.argv)
    i18n.refresh()
    i18n.install_qt_translator(app)
    app.setApplicationName(APP_NAME)
    app.setApplicationDisplayName(APP_NAME)
    app.setApplicationVersion(__version__)
    app.setOrganizationDomain("guoyunhe.me")
    app.setOrganizationName("Guo Yunhe")
    app.setDesktopFileName(APP_ID)
    apply_platform_theme(app)
    app.setWindowIcon(app_icon())
    return app


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    app = create_application(argv)

    parser = QCommandLineParser()
    parser.setApplicationDescription(_(APP_DESCRIPTION))
    parser.addHelpOption()
    parser.addVersionOption()
    parser.process(app)

    window = MainWindow()
    window.show()
    logger.info("Starting %s %s", APP_NAME, __version__)
    return app.exec()
