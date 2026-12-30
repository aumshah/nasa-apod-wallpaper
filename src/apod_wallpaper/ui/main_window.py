from __future__ import annotations

import re
import shutil
from datetime import date

from PySide6.QtCore import QDate, QEvent, QPoint, QStandardPaths, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QKeySequence, QShortcut, QTextCharFormat
from PySide6.QtWidgets import (
    QButtonGroup,
    QCalendarWidget,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QTextBrowser,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from .. import APP_NAME
from ..api import FIRST_DATE, Apod
from ..controller import Controller
from ..layout import Layout
from . import theme
from .dialogs import FavoritesDialog, SettingsDialog, format_date, label
from .preview import Preview


def button(text: str, icon: str = "", tip: str = "", name: str = "") -> QPushButton:
    widget = QPushButton(text)
    widget.setObjectName(name)
    widget.setToolTip(tip)
    widget.setAccessibleName(text or tip)
    widget.setCursor(Qt.CursorShape.PointingHandCursor)
    if icon:
        widget.setIcon(theme.icon(icon))
        if text:
            widget.setText(f" {text}")
    return widget


class CalendarPopup(QFrame):
    picked = Signal(object)

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent, Qt.WindowType.Popup)
        self.setObjectName("calendar")
        self.calendar = QCalendarWidget()
        self.calendar.setVerticalHeaderFormat(QCalendarWidget.VerticalHeaderFormat.NoVerticalHeader)
        self.calendar.setMinimumSize(340, 280)
        plain = QTextCharFormat()
        plain.setForeground(QColor(theme.TEXT))
        for day in (Qt.DayOfWeek.Saturday, Qt.DayOfWeek.Sunday):
            self.calendar.setWeekdayTextFormat(day, plain)
        for name, icon in (("prev", "back"), ("next", "forward")):
            arrow = self.calendar.findChild(QToolButton, f"qt_calendar_{name}month")
            arrow.setIcon(theme.icon(icon))
        self.calendar.clicked.connect(self._pick)
        self.calendar.activated.connect(self._pick)
        box = QVBoxLayout(self)
        box.setContentsMargins(8, 8, 8, 8)
        box.addWidget(self.calendar)

    def open_at(self, anchor: QWidget, current: date, latest: date) -> None:
        self.calendar.setDateRange(QDate(FIRST_DATE), QDate(latest))
        self.calendar.setSelectedDate(QDate(current))
        self.adjustSize()
        # Open upwards: the button sits near the bottom of the window.
        self.move(anchor.mapToGlobal(QPoint(0, -self.height() - 6)))
        self.show()
        self.calendar.setFocus()

    def _pick(self, day: QDate) -> None:
        if self.isVisible():
            self.close()
            self.picked.emit(day.toPython())


class MainWindow(QMainWindow):
    hidden_to_tray = Signal()
    quit_requested = Signal()

    def __init__(self, controller: Controller) -> None:
        super().__init__()
        self.controller = controller
        self.setWindowTitle(APP_NAME)
        self.resize(1200, 740)
        self.setMinimumSize(960, 600)

        root = QWidget()
        self.setCentralWidget(root)
        box = QVBoxLayout(root)
        box.setContentsMargins(22, 14, 22, 20)
        box.setSpacing(14)
        box.addLayout(self._build_header())
        body = QHBoxLayout()
        body.setSpacing(20)
        body.addLayout(self._build_stage(), 1)
        body.addWidget(self._build_panel())
        box.addLayout(body, 1)

        self._notice_timer = QTimer(self, singleShot=True)
        self._notice_timer.timeout.connect(lambda: self._show_notice("", ""))
        self._add_shortcuts()

        controller.entry_changed.connect(self._show_entry)
        controller.picture_ready.connect(self._show_picture)
        controller.busy_changed.connect(self._set_busy)
        controller.notice.connect(self._show_notice)
        controller.favorites_changed.connect(self._update_heart)
        controller.wallpaper_changed.connect(lambda _entry: self._update_controls())
        self._update_controls()

    # Construction

    def _build_header(self) -> QHBoxLayout:
        logo = QLabel()
        logo.setPixmap(theme.app_icon().pixmap(26, 26))
        favorites = button("Favorites", "heart", name="quiet")
        favorites.clicked.connect(lambda: FavoritesDialog(self.controller, self).exec())
        settings = button("Settings", "settings", name="quiet")
        settings.clicked.connect(self.open_settings)
        row = QHBoxLayout()
        row.setSpacing(10)
        row.addWidget(logo)
        row.addWidget(label(APP_NAME, "brand", wrap=False))
        row.addStretch()
        row.addWidget(favorites)
        row.addWidget(settings)
        return row

    def _build_stage(self) -> QVBoxLayout:
        c = self.controller
        self.preview = Preview(c.layout)

        self.back = button("", "back", "Previous day (Left arrow)")
        self.back.clicked.connect(c.previous)
        self.forward = button("", "forward", "Next day (Right arrow)")
        self.forward.clicked.connect(c.next)
        self.pick = button("Choose a date", "calendar", "Choose a date")
        self.pick.clicked.connect(self._open_calendar)
        self.today = button("Today", tip="Go to the newest picture (Home)")
        self.today.clicked.connect(c.go_to_today)
        self.calendar = CalendarPopup(self)
        self.calendar.picked.connect(lambda day: c.show(day))
        for b in (self.back, self.forward):
            b.setFixedWidth(48)

        nav = QHBoxLayout()
        nav.setSpacing(8)
        nav.addWidget(self.back)
        nav.addWidget(self.pick)
        nav.addWidget(self.forward)
        nav.addWidget(self.today)
        nav.addStretch()
        self.set_button = button("Set as wallpaper", tip="Use this picture (W)", name="primary")
        self.set_button.clicked.connect(self._set_wallpaper)
        nav.addWidget(self.set_button)

        layouts = QHBoxLayout()
        layouts.setSpacing(6)
        layouts.addWidget(label("Layout", "muted", wrap=False))
        group = QButtonGroup(self)
        for layout in Layout:
            b = button(layout.label, tip=layout.hint, name="layout")
            b.setCheckable(True)
            b.setChecked(layout is c.layout)
            b.clicked.connect(lambda _=False, chosen=layout: self._choose_layout(chosen))
            group.addButton(b)
            layouts.addWidget(b)
        layouts.addStretch()

        self.notice = label("", "muted")
        self.retry = button("Try again")
        self.retry.clicked.connect(c.retry)
        self.retry.hide()
        status = QHBoxLayout()
        status.addWidget(self.notice, 1)
        status.addWidget(self.retry)
        holder = QWidget()
        holder.setFixedHeight(40)
        status.setContentsMargins(0, 0, 0, 0)
        holder.setLayout(status)

        box = QVBoxLayout()
        box.setSpacing(10)
        box.addWidget(self.preview, 1)
        box.addWidget(holder)
        box.addLayout(nav)
        box.addLayout(layouts)
        return box

    def _build_panel(self) -> QFrame:
        self.date = label("", "date")
        self.title = label("Finding today's picture…", "title")
        self.title.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.credit = label("", "credit")
        self.credit.setOpenExternalLinks(True)
        self.explanation = QTextBrowser()
        self.explanation.setObjectName("explanation")
        self.explanation.setOpenLinks(False)
        self.explanation.anchorClicked.connect(self._follow)
        self.explanation.document().setDocumentMargin(0)
        self.explanation.setAccessibleName("Explanation")

        self.watch = button("Watch the video", "play", name="primary")
        self.watch.setIcon(theme.icon("play", "#0b1020"))
        self.watch.clicked.connect(self._watch)
        self.watch.hide()
        self.heart = button("", "heart", "Add to favorites (F)")
        self.heart.clicked.connect(self._toggle_favorite)
        self.save = button("Save picture", "save", "Save a copy of this picture (Ctrl+S)")
        self.save.clicked.connect(self._save_picture)
        self.web = button("View on NASA", "globe", "Open this picture's page in your browser")
        self.web.clicked.connect(self._open_page)
        actions = QHBoxLayout()
        actions.setSpacing(8)
        actions.addWidget(self.heart)
        actions.addWidget(self.save, 1)
        actions.addWidget(self.web, 1)

        panel = QFrame()
        panel.setObjectName("panel")
        panel.setFixedWidth(390)
        box = QVBoxLayout(panel)
        box.setContentsMargins(22, 20, 16, 20)
        box.setSpacing(8)
        box.addWidget(self.date)
        box.addWidget(self.title)
        box.addWidget(self.credit)
        box.addSpacing(4)
        box.addWidget(self.explanation, 1)
        box.addSpacing(4)
        box.addWidget(self.watch)
        box.addLayout(actions)
        return panel

    def _add_shortcuts(self) -> None:
        for keys, action in {
            "Left": self.controller.previous,
            "Right": self.controller.next,
            "Home": self.controller.go_to_today,
            "W": self._set_wallpaper,
            "F": self._toggle_favorite,
            "Ctrl+S": self._save_picture,
        }.items():
            QShortcut(QKeySequence(keys), self, action)

    # Updates from the controller

    def _show_entry(self, entry: Apod) -> None:
        self.date.setText(format_date(entry.date))
        self.title.setText(entry.title)
        style = f"<style>a {{ color: {theme.ACCENT}; text-decoration: none; }}</style>"
        credit = entry.credit and f"{style}Credit: {entry.credit}"
        self.credit.setText(credit)
        self.credit.setVisible(bool(credit))
        text = f'{style}<div style="line-height: 125%">{entry.explanation}</div>'
        if self.explanation.property("day") != entry.date.isoformat():
            self.explanation.setProperty("day", entry.date.isoformat())
            self.explanation.setHtml(text)
        self.watch.setVisible(not entry.is_image)
        self._update_controls()

    def _show_picture(self, picture) -> None:
        self.preview.set_picture(picture)
        self._update_controls()

    def _set_busy(self, busy: bool) -> None:
        self.preview.set_busy(busy)
        if busy:
            self._show_notice("", "")

    def _show_notice(self, kind: str, text: str) -> None:
        self._notice_timer.stop()
        colour = {"ok": theme.OK, "error": theme.ERROR}.get(kind, theme.MUTED)
        self.notice.setStyleSheet(f"color: {colour};")
        self.notice.setText(text)
        self.retry.setVisible(kind == "error")
        if kind == "error" and not self.controller.entry:
            self.title.setText("No picture yet")
        if kind == "ok":
            self._notice_timer.start(4000)

    def _update_controls(self) -> None:
        c = self.controller
        entry = c.entry
        self.back.setEnabled(c.can_go_back)
        self.forward.setEnabled(c.can_go_forward)
        for widget in (self.heart, self.web):
            widget.setEnabled(entry is not None)
        self.save.setEnabled(entry is not None and bool(c.library.cached_image(entry.date)))
        in_use = entry is not None and c.is_wallpaper(entry.date)
        self.set_button.setText("Current wallpaper" if in_use else "Set as wallpaper")
        self.set_button.setEnabled(entry is not None and not in_use)
        self.set_button.setVisible(entry is None or entry.is_image)
        if entry:
            self.pick.setText(f" {format_date(entry.date)}")
        self._update_heart()

    def _update_heart(self) -> None:
        entry = self.controller.entry
        liked = entry is not None and self.controller.is_favorite(entry.date)
        self.heart.setIcon(theme.icon("heart-full", theme.HEART) if liked else theme.icon("heart"))
        tip = "Remove from favorites (F)" if liked else "Add to favorites (F)"
        self.heart.setToolTip(tip)
        self.heart.setAccessibleName(tip)

    # User actions

    def open_settings(self) -> None:
        SettingsDialog(self.controller, self).exec()

    def _choose_layout(self, layout: Layout) -> None:
        self.preview.set_layout(layout)
        self.controller.set_layout(layout)
        self._show_notice("", layout.hint)

    def _open_calendar(self) -> None:
        latest = self.controller.latest_date or date.today()
        current = self.controller.entry.date if self.controller.entry else latest
        self.calendar.open_at(self.pick, current, latest)

    def _set_wallpaper(self) -> None:
        if self.set_button.isVisible() and self.set_button.isEnabled():
            self._show_notice("", "Setting your wallpaper…")
            self.controller.set_wallpaper(self.controller.entry.date)

    def _toggle_favorite(self) -> None:
        if self.controller.entry:
            self.controller.toggle_favorite(self.controller.entry.date)

    def _save_picture(self) -> None:
        entry = self.controller.entry
        source = entry and self.controller.library.cached_image(entry.date)
        if not source:
            return
        folder = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.PicturesLocation)
        name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", entry.title)[:100].strip(" .")
        kind = "PNG picture (*.png)" if source.suffix == ".png" else "JPEG picture (*.jpg)"
        target, _ = QFileDialog.getSaveFileName(
            self, "Save picture", f"{folder}/{entry.date} {name}{source.suffix}", kind
        )
        if target:
            try:
                shutil.copyfile(source, target)
                self._show_notice("ok", "Picture saved")
            except OSError:
                self._show_notice("info", "The picture couldn't be saved there.")

    def _open_page(self) -> None:
        if self.controller.entry:
            QDesktopServices.openUrl(QUrl(self.controller.entry.page_url))

    def _watch(self) -> None:
        if entry := self.controller.entry:
            QDesktopServices.openUrl(QUrl(entry.video_url or entry.page_url))

    def _follow(self, url: QUrl) -> None:
        if url.scheme() == "apod":
            self.controller.show(date.fromisoformat(url.path()))
        elif url.scheme() in ("http", "https"):
            QDesktopServices.openUrl(url)

    def reveal(self) -> None:
        self.setWindowState(self.windowState() & ~Qt.WindowState.WindowMinimized)
        self.show()
        self.raise_()
        self.activateWindow()

    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        # The wallpaper may have been changed elsewhere while this window was in the background.
        if event.type() == QEvent.Type.ActivationChange and self.isActiveWindow():
            self._update_controls()

    def closeEvent(self, event) -> None:
        event.accept()
        if self.controller.settings.keep_in_tray:
            self.hidden_to_tray.emit()
        else:
            self.quit_requested.emit()
