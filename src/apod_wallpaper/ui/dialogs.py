"""The welcome, settings and favourites windows."""

from __future__ import annotations

from datetime import date

from PySide6.QtCore import QRect, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QStackedWidget,
    QStyle,
    QStyledItemDelegate,
    QVBoxLayout,
    QWidget,
)

from .. import APP_NAME, __version__, windows
from ..controller import Controller
from . import theme
from .controls import Button, SettingRow, Switch, label, rule


def format_date(day: date, short: bool = False) -> str:
    return f"{day.strftime('%b' if short else '%B')} {day.day}, {day.year}"


def _save_startup(switch: Switch, status: QLabel) -> None:
    try:
        windows.set_start_with_windows(switch.isChecked())
    except OSError:
        status.setText("Windows didn't allow the start-up setting to be changed.")
        status.show()
        switch.setChecked(windows.starts_with_windows())


class WelcomeDialog(QDialog):
    def __init__(self, controller: Controller) -> None:
        super().__init__()
        self._settings = controller.settings
        self.setWindowTitle(APP_NAME)
        self.setFixedWidth(440)
        theme.match_title_bar(self, show_title=False)

        daily = SettingRow("Change my wallpaper every day", "", True)
        startup = SettingRow("Start with Windows", "", True)
        self.daily, self.startup = daily.switch, startup.switch
        self.status = label("", "secondary")
        self.status.hide()
        go = Button("Get started", kind="primary")
        go.setDefault(True)
        go.clicked.connect(self._finish)

        logo = QLabel()
        logo.setPixmap(theme.app_icon().pixmap(48, 48))
        box = QVBoxLayout(self)
        box.setContentsMargins(theme.XXL, theme.S, theme.XXL, theme.XL)
        box.setSpacing(0)
        box.addWidget(logo)
        box.addSpacing(theme.L)
        box.addWidget(label("A new view of the universe, every day", "heading"))
        box.addSpacing(theme.S)
        box.addWidget(
            label(
                "This app sets your wallpaper to NASA's Astronomy Picture of the Day and tells "
                "you the story behind it.",
                "body",
            )
        )
        box.addSpacing(theme.L)
        box.addWidget(rule())
        box.addSpacing(theme.S)
        box.addWidget(daily)
        box.addWidget(startup)
        box.addSpacing(theme.S)
        box.addWidget(label("You can change these at any time in Settings.", "secondary"))
        box.addWidget(self.status)
        box.addSpacing(theme.XL)
        row = QHBoxLayout()
        row.addStretch()
        row.addWidget(go)
        box.addLayout(row)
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
        theme.match_title_bar(self)

        daily = SettingRow(
            "Change my wallpaper every day",
            "Uses the newest picture as soon as it's published.",
            settings.auto_update,
        )
        notify = SettingRow(
            "Tell me about each day's picture",
            "Shows one notification a day, when the app is hidden.",
            settings.notify,
        )
        startup = SettingRow(
            "Start with Windows",
            "Opens quietly, without showing this window.",
            windows.starts_with_windows(),
        )
        tray = SettingRow(
            "Keep running when I close the window",
            "The app stays in the notification area by the clock.",
            settings.keep_in_tray,
        )
        self.daily, self.notify = daily.switch, notify.switch
        self.startup, self.tray = startup.switch, tray.switch
        self.daily.toggled.connect(self._set_daily)
        self.notify.toggled.connect(self._set_notify)
        self.startup.clicked.connect(lambda: _save_startup(self.startup, self.status))
        self.tray.toggled.connect(self._set_tray)
        self.status = label("", "secondary")
        self.status.hide()
        about = label(
            f"{APP_NAME} {__version__}. An independent open-source project, not affiliated with "
            "or endorsed by NASA. Pictures belong to their credited owners and are for personal "
            'use. <a style="text-decoration: none" href="https://science.nasa.gov/apod/">'
            "About&nbsp;APOD</a>",
            "secondary",
        )
        about.setOpenExternalLinks(True)
        about.setFixedWidth(432)  # Sets the width of the whole window.
        done = Button("Done")
        done.setDefault(True)
        done.clicked.connect(self.accept)

        box = QVBoxLayout(self)
        box.setContentsMargins(theme.XL, theme.L, theme.XL, theme.XL)
        box.setSpacing(0)
        for title, rows in (
            ("Daily picture", (daily, notify)),
            ("Running in the background", (startup, tray, self.status)),
            ("About", (about,)),
        ):
            if box.count():
                box.addSpacing(theme.M)
                box.addWidget(rule())
                box.addSpacing(theme.L)
            box.addWidget(label(title, "section"))
            box.addSpacing(theme.XS)
            for row in rows:
                box.addWidget(row)
        box.addSpacing(theme.XL)
        row = QHBoxLayout()
        row.addStretch()
        row.addWidget(done)
        box.addLayout(row)
        box.setSizeConstraint(QVBoxLayout.SizeConstraint.SetFixedSize)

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


class _GalleryItem(QStyledItemDelegate):
    """A picture with its title and date underneath."""

    PICTURE = QSize(224, 137)
    PAD = theme.S
    TITLE, DATE, IMAGE = (Qt.ItemDataRole.UserRole + n for n in (1, 2, 3))

    def sizeHint(self, _option, _index) -> QSize:
        return self.PICTURE + QSize(2 * self.PAD, 2 * self.PAD + 48)

    def paint(self, painter: QPainter, option, index) -> None:
        painter.save()
        painter.setRenderHints(
            QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform
        )
        cell = QRect(option.rect.topLeft(), self.sizeHint(option, index))
        selected = option.state & QStyle.StateFlag.State_Selected
        if selected or option.state & QStyle.StateFlag.State_MouseOver:
            painter.setPen(QPen(QColor(theme.ACCENT), 1.5) if selected else Qt.PenStyle.NoPen)
            painter.setBrush(QColor(theme.RAISED if selected else theme.SURFACE))
            painter.drawRoundedRect(
                QRectF(cell).adjusted(1, 1, -1, -1), theme.IMAGE_RADIUS, theme.IMAGE_RADIUS
            )
        picture = QRect(cell.topLeft(), self.PICTURE).translated(self.PAD, self.PAD)
        clip = QPainterPath()
        clip.addRoundedRect(QRectF(picture), 4, 4)
        painter.fillPath(clip, QColor("black"))
        painter.setClipPath(clip)
        painter.drawPixmap(picture, index.data(self.IMAGE))
        painter.setClipping(False)

        line = QRect(picture.left(), picture.bottom() + theme.S, picture.width(), 20)
        font = QFont(option.font)
        for role, size, colour in (
            (self.TITLE, 13, theme.TEXT),
            (self.DATE, 12, theme.SECONDARY),
        ):
            font.setPixelSize(size)
            painter.setFont(font)
            painter.setPen(QColor(colour))
            text = painter.fontMetrics().elidedText(
                index.data(role), Qt.TextElideMode.ElideRight, line.width()
            )
            painter.drawText(line, Qt.AlignmentFlag.AlignVCenter, text)
            line.translate(0, 18)
        painter.restore()


class FavoritesDialog(QDialog):
    def __init__(self, controller: Controller, parent=None) -> None:
        super().__init__(parent)
        self._controller = controller
        self.setWindowTitle("Favorites")
        self.resize(776, 560)
        self.setMinimumSize(420, 340)
        theme.match_title_bar(self)

        self.list = QListWidget()
        self.list.setObjectName("gallery")
        self.list.setItemDelegate(_GalleryItem(self.list))
        self.list.setViewMode(QListWidget.ViewMode.IconMode)
        self.list.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.list.setMovement(QListWidget.Movement.Static)
        self.list.setSpacing(theme.XS)
        self.list.setMouseTracking(True)
        self.list.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.list.verticalScrollBar().setSingleStep(24)
        self.list.setAccessibleName("Favorite pictures")
        self.list.itemActivated.connect(self._view)
        self.list.currentItemChanged.connect(self._update_buttons)

        empty = QWidget()
        words = QVBoxLayout(empty)
        words.setSpacing(theme.XS)
        words.addStretch()
        for text, name in (
            ("No favorites yet", "section"),
            ("Select the heart next to a picture to keep it here.", "secondary"),
        ):
            line = label(text, name)
            line.setAlignment(Qt.AlignmentFlag.AlignCenter)
            words.addWidget(line)
        words.addStretch()
        self.pages = QStackedWidget()
        self.pages.addWidget(self.list)
        self.pages.addWidget(empty)

        self.remove = Button("Remove", kind="quiet")
        self.remove.clicked.connect(self._remove)
        self.view = Button("View")
        self.view.clicked.connect(lambda: self._view(self.list.currentItem()))
        self.use = Button("Set as wallpaper", kind="primary")
        self.use.clicked.connect(lambda: self._use(self.list.currentItem()))
        for b in (self.remove, self.view, self.use):
            b.setAutoDefault(False)

        self.actions = QWidget()
        row = QHBoxLayout(self.actions)
        row.setContentsMargins(theme.L, theme.M, theme.L, theme.L)
        row.setSpacing(theme.S)
        row.addWidget(self.remove)
        row.addStretch()
        row.addWidget(self.view)
        row.addWidget(self.use)
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(0)
        gallery = QVBoxLayout()
        gallery.setContentsMargins(theme.S, theme.XS, theme.XS, 0)
        gallery.addWidget(self.pages)
        box.addLayout(gallery, 1)
        box.addWidget(self.actions)
        self._fill()

    def _fill(self) -> None:
        self.list.clear()
        library = self._controller.library
        for key in reversed(self._controller.settings.favorites):
            day = date.fromisoformat(key)
            entry = library.cached_entry(day)
            title = entry.title if entry else "Picture"
            item = QListWidgetItem()
            item.setData(Qt.ItemDataRole.UserRole, day)
            item.setData(Qt.ItemDataRole.AccessibleTextRole, f"{title}, {format_date(day)}")
            item.setData(_GalleryItem.TITLE, title)
            item.setData(_GalleryItem.DATE, format_date(day))
            item.setData(_GalleryItem.IMAGE, QPixmap(str(library.thumbs / f"{key}.jpg")))
            item.setToolTip(title)
            self.list.addItem(item)
        has_items = self.list.count() > 0
        self.pages.setCurrentIndex(0 if has_items else 1)
        self.actions.setVisible(has_items)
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
            row = self.list.currentRow()
            self._controller.toggle_favorite(item.data(Qt.ItemDataRole.UserRole))
            self._fill()
            self.list.setCurrentRow(min(row, self.list.count() - 1))
