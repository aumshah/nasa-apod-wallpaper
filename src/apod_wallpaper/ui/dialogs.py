"""The welcome, settings and favourites windows."""

from __future__ import annotations

from datetime import date

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
)

from .. import APP_NAME, __version__, windows
from ..controller import Controller
from . import theme


def label(text: str, name: str = "", wrap: bool = True) -> QLabel:
    widget = QLabel(text)
    widget.setObjectName(name)
    widget.setWordWrap(wrap)
    return widget


def format_date(day: date) -> str:
    return f"{day:%B} {day.day}, {day.year}"


def _save_startup(box: QCheckBox, status: QLabel) -> bool:
    try:
        windows.set_start_with_windows(box.isChecked())
        return True
    except OSError:
        status.setText("Windows didn't allow the start-up setting to be changed.")
        box.setChecked(windows.starts_with_windows())
        return False


class WelcomeDialog(QDialog):
    def __init__(self, controller: Controller) -> None:
        super().__init__()
        self._settings = controller.settings
        self.setWindowTitle(APP_NAME)
        self.setFixedWidth(460)

        self.daily = QCheckBox("Change my wallpaper every day")
        self.daily.setChecked(True)
        self.startup = QCheckBox("Start with Windows")
        self.startup.setChecked(True)
        self.status = label("", "muted")
        go = QPushButton("Get started")
        go.setObjectName("primary")
        go.setDefault(True)
        go.clicked.connect(self._finish)

        logo = QLabel()
        logo.setPixmap(theme.app_icon().pixmap(72, 72))
        box = QVBoxLayout(self)
        box.setContentsMargins(32, 28, 32, 28)
        box.setSpacing(12)
        box.addWidget(logo)
        box.addWidget(label("A new view of the universe, every day", "heading"))
        box.addWidget(
            label(
                "This app sets your wallpaper to the Astronomy Picture of the Day and tells you "
                "the story behind it."
            )
        )
        box.addSpacing(6)
        box.addWidget(self.daily)
        box.addWidget(self.startup)
        box.addWidget(label("You can change these at any time in Settings.", "muted"))
        box.addWidget(self.status)
        box.addWidget(go)
        self.setFixedHeight(box.heightForWidth(self.width()))

    def _finish(self) -> None:
        self._settings.auto_update = self.daily.isChecked()
        _save_startup(self.startup, self.status)
        self._settings.welcomed = True
        self._settings.save()
        self.accept()


class SettingsDialog(QDialog):
    def __init__(self, controller: Controller, parent=None) -> None:
        super().__init__(parent)
        self._controller = controller
        settings = controller.settings
        self.setWindowTitle("Settings")
        self.setFixedWidth(480)

        self.daily = QCheckBox("Change my wallpaper every day")
        self.daily.setChecked(settings.auto_update)
        self.daily.toggled.connect(self._set_daily)
        self.startup = QCheckBox("Start with Windows")
        self.startup.setChecked(windows.starts_with_windows())
        self.startup.clicked.connect(lambda: _save_startup(self.startup, self.status))
        self.notify = QCheckBox("Tell me about each day's picture")
        self.notify.setChecked(settings.notify)
        self.notify.toggled.connect(self._set_notify)
        self.tray = QCheckBox("Keep running when I close the window")
        self.tray.setChecked(settings.keep_in_tray)
        self.tray.toggled.connect(self._set_tray)
        self.status = label("", "muted")
        done = QPushButton("Done")
        done.setObjectName("primary")
        done.clicked.connect(self.accept)

        box = QVBoxLayout(self)
        box.setContentsMargins(28, 24, 28, 24)
        box.setSpacing(8)
        box.addWidget(label("Settings", "heading"))
        box.addWidget(self.daily)
        box.addWidget(label("Uses the newest picture as soon as it's published.", "muted"))
        box.addWidget(self.notify)
        box.addWidget(label("Shows one notification a day, when the app is hidden.", "muted"))
        box.addWidget(self.startup)
        box.addWidget(self.tray)
        box.addWidget(label("The app stays in the notification area by the clock.", "muted"))
        box.addWidget(self.status)
        about = label(
            f"{APP_NAME} {__version__}. An independent open-source project, not affiliated with "
            "or endorsed by NASA. Pictures belong to their credited owners and are for personal "
            'use. <a href="https://science.nasa.gov/apod/">About APOD</a>',
            "muted",
        )
        about.setOpenExternalLinks(True)
        box.addWidget(about)
        box.addSpacing(8)
        row = QHBoxLayout()
        row.addStretch()
        row.addWidget(done)
        box.addLayout(row)
        self.setFixedHeight(box.heightForWidth(self.width()))

    def _set_daily(self, enabled: bool) -> None:
        self._controller.settings.auto_update = enabled
        self._controller.settings.save()
        if enabled:
            self._controller.check_for_new()

    def _set_notify(self, enabled: bool) -> None:
        self._controller.settings.notify = enabled
        self._controller.settings.save()

    def _set_tray(self, enabled: bool) -> None:
        self._controller.settings.keep_in_tray = enabled
        self._controller.settings.save()


class FavoritesDialog(QDialog):
    def __init__(self, controller: Controller, parent=None) -> None:
        super().__init__(parent)
        self._controller = controller
        self.setWindowTitle("Favorites")
        self.resize(820, 580)

        self.list = QListWidget()
        self.list.setViewMode(QListWidget.ViewMode.IconMode)
        self.list.setIconSize(QSize(220, 134))
        self.list.setGridSize(QSize(248, 208))
        self.list.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.list.setMovement(QListWidget.Movement.Static)
        self.list.setWordWrap(True)
        self.list.setAccessibleName("Favorite pictures")
        self.list.itemActivated.connect(self._view)
        self.list.currentItemChanged.connect(self._update_buttons)
        self.empty = label(
            "No favorites yet. Select the heart next to a picture to save it here.", "muted"
        )
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.remove = QPushButton("Remove")
        self.remove.clicked.connect(self._remove)
        self.view = QPushButton("View")
        self.view.clicked.connect(lambda: self._view(self.list.currentItem()))
        self.use = QPushButton("Set as wallpaper")
        self.use.setObjectName("primary")
        self.use.clicked.connect(lambda: self._use(self.list.currentItem()))

        box = QVBoxLayout(self)
        box.setContentsMargins(24, 20, 24, 20)
        box.addWidget(label("Favorites", "heading"))
        box.addWidget(self.empty, 1)
        box.addWidget(self.list, 1)
        row = QHBoxLayout()
        row.addStretch()
        row.addWidget(self.remove)
        row.addWidget(self.view)
        row.addWidget(self.use)
        box.addLayout(row)
        self._fill()

    def _fill(self) -> None:
        self.list.clear()
        library = self._controller.library
        for key in reversed(self._controller.settings.favorites):
            day = date.fromisoformat(key)
            entry = library.cached_entry(day)
            item = QListWidgetItem(f"{entry.title if entry else 'Picture'}\n{format_date(day)}")
            pixmap = QPixmap(str(library.thumbs / f"{key}.jpg"))
            if pixmap.isNull():
                pixmap = QPixmap(220, 134)
                pixmap.fill(Qt.GlobalColor.black)
            item.setIcon(QIcon(pixmap))
            item.setData(Qt.ItemDataRole.UserRole, day)
            item.setTextAlignment(Qt.AlignmentFlag.AlignHCenter)
            self.list.addItem(item)
        has_items = self.list.count() > 0
        self.list.setVisible(has_items)
        self.empty.setVisible(not has_items)
        if has_items:
            self.list.setCurrentRow(0)
        self._update_buttons()

    def _update_buttons(self, *_args) -> None:
        selected = self.list.currentItem() is not None
        self.remove.setEnabled(selected)
        self.view.setEnabled(selected)
        entry = selected and self._controller.library.cached_entry(
            self.list.currentItem().data(Qt.ItemDataRole.UserRole)
        )
        self.use.setEnabled(selected and (not entry or entry.is_image))

    def _view(self, item: QListWidgetItem | None) -> None:
        if item:
            self._controller.show(item.data(Qt.ItemDataRole.UserRole))
            self.accept()

    def _use(self, item: QListWidgetItem | None) -> None:
        if item:
            day = item.data(Qt.ItemDataRole.UserRole)
            self._controller.show(day)
            self._controller.set_wallpaper(day)
            self.accept()

    def _remove(self) -> None:
        if item := self.list.currentItem():
            self._controller.toggle_favorite(item.data(Qt.ItemDataRole.UserRole))
            self._fill()
