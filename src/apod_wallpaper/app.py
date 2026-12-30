"""Start-up, the notification-area icon and single-instance handling."""

from __future__ import annotations

import argparse
import getpass
import logging
import logging.handlers
import sys

import truststore
from PySide6.QtCore import QObject
from PySide6.QtGui import QImageReader
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication, QDialog, QMenu, QSystemTrayIcon

from . import APP_NAME, windows
from .api import Apod, ApodClient
from .controller import Controller
from .storage import Library, Settings
from .ui import theme
from .ui.dialogs import WelcomeDialog
from .ui.main_window import MainWindow

SERVER_NAME = f"APODWallpaper-{getpass.getuser()}"


class Tray(QObject):
    def __init__(self, app: QApplication, controller: Controller, window: MainWindow) -> None:
        super().__init__()
        self._controller = controller
        self._window = window
        self._announced: Apod | None = None
        self._icon = QSystemTrayIcon(theme.app_icon(), self)
        self._icon.setToolTip(APP_NAME)
        self._menu = QMenu()
        self._name = self._menu.addAction(APP_NAME)
        self._name.setEnabled(False)
        self._menu.addSeparator()
        self._back = self._menu.addAction("Previous day", controller.previous)
        self._forward = self._menu.addAction("Next day", controller.next)
        self._menu.addAction("Today's picture", controller.go_to_today)
        self._menu.addSeparator()
        self._menu.addAction("Open", window.reveal)
        self._menu.addAction("Quit", app.quit)
        self._menu.aboutToShow.connect(self._refresh)
        self._icon.setContextMenu(self._menu)
        self._icon.activated.connect(
            lambda reason: (
                window.reveal() if reason == QSystemTrayIcon.ActivationReason.Trigger else None
            )
        )
        controller.wallpaper_changed.connect(self._on_wallpaper)
        controller.latest_found.connect(self._announce)
        self._icon.messageClicked.connect(self._open_announced)
        window.hidden_to_tray.connect(self._explain_once)
        self._icon.show()

    def _refresh(self) -> None:
        self._back.setEnabled(self._controller.can_go_back)
        self._forward.setEnabled(self._controller.can_go_forward)

    def _on_wallpaper(self, entry) -> None:
        self._icon.setToolTip(f"{APP_NAME}\n{entry.title}"[:120])
        self._name.setText(entry.title.replace("&", "&&"))

    def _announce(self, entry: Apod) -> None:
        """Tell the user about a new picture, once, unless they already have the app open."""
        settings = self._controller.settings
        if not settings.notify or settings.notified_date == entry.date.isoformat():
            return
        if not self._window.isVisible():
            if not QSystemTrayIcon.isSystemTrayAvailable():
                return  # Windows is still starting. The next check tries again.
            self._announced = entry
            self._icon.showMessage(
                "Astronomy Picture of the Day",
                f"{entry.title}\n{entry.summary()}"[:250],
                theme.app_icon(),
            )
        settings.notified_date = entry.date.isoformat()
        settings.save()

    def _open_announced(self) -> None:
        entry, self._announced = self._announced, None
        current = self._controller.entry
        if entry and (current is None or current.date != entry.date):
            self._controller.show(entry.date, apply=False)
        self._window.reveal()

    def _explain_once(self) -> None:
        settings = self._controller.settings
        if not settings.tray_hint_shown:
            settings.tray_hint_shown = True
            settings.save()
            self._icon.showMessage(
                "Still running",
                "Find APOD Wallpaper here by the clock. Right-click it to quit.",
                theme.app_icon(),
            )


def _signal_running_instance(background: bool) -> bool:
    socket = QLocalSocket()
    socket.connectToServer(SERVER_NAME)
    if not socket.waitForConnected(500):
        return False
    socket.write(b"background" if background else b"show")
    socket.waitForBytesWritten(1000)
    socket.disconnectFromServer()
    return True


def _set_up_logging(library: Library) -> None:
    handler = logging.handlers.RotatingFileHandler(
        library.root / "log.txt", maxBytes=200_000, backupCount=1, encoding="utf-8", delay=True
    )
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=[handler],
    )


def main() -> int:
    parser = argparse.ArgumentParser(prog="apod-wallpaper")
    parser.add_argument("--background", action="store_true", help="start without a window")
    args, _ = parser.parse_known_args()

    truststore.inject_into_ssl()  # Trust the same certificates as Windows itself.
    mutex = windows.register_app()  # noqa: F841 - held until the app exits
    app = QApplication(sys.argv[:1])
    app.setApplicationName(APP_NAME)
    app.setQuitOnLastWindowClosed(False)
    if _signal_running_instance(args.background):
        return 0

    QLocalServer.removeServer(SERVER_NAME)
    server = QLocalServer()
    server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
    server.listen(SERVER_NAME)

    QImageReader.setAllocationLimit(1024)
    app.setStyle("Fusion")
    app.setPalette(theme.palette())
    app.setStyleSheet(theme.STYLE)
    app.setWindowIcon(theme.app_icon())

    library = Library(ApodClient())
    _set_up_logging(library)
    settings = Settings.load()
    controller = Controller(library, settings)

    if not settings.welcomed and WelcomeDialog(controller).exec() != QDialog.DialogCode.Accepted:
        return 0

    window = MainWindow(controller)
    tray = Tray(app, controller, window)  # noqa: F841 - must outlive this line
    window.quit_requested.connect(app.quit)

    def on_connection() -> None:
        connection = server.nextPendingConnection()
        connection.disconnected.connect(connection.deleteLater)

        def read() -> None:
            if bytes(connection.readAll()) == b"show":
                window.reveal()

        connection.readyRead.connect(read)
        if connection.bytesAvailable():
            read()

    server.newConnection.connect(on_connection)
    app.aboutToQuit.connect(controller.stop)
    if not args.background:
        window.show()
    controller.start()
    return app.exec()
