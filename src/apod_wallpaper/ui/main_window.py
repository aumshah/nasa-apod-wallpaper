from __future__ import annotations

import html
import re
import shutil
from datetime import date

from PySide6.QtCore import QDate, QEvent, QPoint, QRectF, QStandardPaths, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import (
    QColor,
    QDesktopServices,
    QIcon,
    QKeySequence,
    QPainter,
    QShortcut,
    QTextCharFormat,
)
from PySide6.QtWidgets import (
    QCalendarWidget,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from .. import APP_NAME, windows
from ..api import FIRST_DATE, Apod
from ..controller import Controller
from ..layout import Layout
from . import theme
from .controls import Button, Reader, Select, label, rule
from .dialogs import FavoritesDialog, SettingsDialog, format_date
from .preview import Preview

NARROW = 1100  # Below this width, controls use their shorter forms.


class Calendar(QCalendarWidget):
    def paintCell(self, painter, rect, day) -> None:
        selected = day == self.selectedDate()
        if not self.minimumDate() <= day <= self.maximumDate():
            colour = theme.DISABLED
        elif selected:
            colour = theme.ON_ACCENT
        elif day.month() != self.monthShown():
            colour = theme.MUTED
        else:
            colour = theme.TEXT
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(rect, QColor(theme.RAISED))
        if selected:
            cell = QRectF(0, 0, 32, 28)
            cell.moveCenter(QRectF(rect).center())
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(theme.ACCENT))
            painter.drawRoundedRect(cell, theme.RADIUS, theme.RADIUS)
        painter.setPen(QColor(colour))
        painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, str(day.day()))
        painter.restore()


class CalendarPopup(QFrame):
    picked = Signal(object)

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent, Qt.WindowType.Popup)
        self.setObjectName("calendar")
        self.calendar = Calendar()
        self.calendar.setVerticalHeaderFormat(QCalendarWidget.VerticalHeaderFormat.NoVerticalHeader)
        self.calendar.setMinimumSize(320, 272)
        plain = QTextCharFormat()
        plain.setForeground(QColor(theme.TEXT))
        for day in (Qt.DayOfWeek.Saturday, Qt.DayOfWeek.Sunday):
            self.calendar.setWeekdayTextFormat(day, plain)
        for name, icon in (("prev", "back"), ("next", "forward")):
            arrow = self.calendar.findChild(QToolButton, f"qt_calendar_{name}month")
            arrow.setIcon(QIcon())
            arrow.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
            arrow.setText(theme.GLYPHS[icon])
            family = theme.icon_font().family()
            arrow.setStyleSheet(f"font-family: '{family}'; font-size: 12px;")
        self.calendar.clicked.connect(self._pick)
        self.calendar.activated.connect(self._pick)
        box = QVBoxLayout(self)
        box.setContentsMargins(theme.S, theme.S, theme.S, theme.S)
        box.addWidget(self.calendar)
        windows.round_corners(int(self.winId()))

    def open_at(self, anchor: QWidget, current: date, latest: date) -> None:
        self.calendar.setDateRange(QDate(FIRST_DATE), QDate(latest))
        self.calendar.setSelectedDate(QDate(current))
        self.adjustSize()
        # Open upwards: the button sits near the bottom of the window.
        self.move(anchor.mapToGlobal(QPoint(0, -self.height() - theme.XS)))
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
        self.resize(1240, 640)
        self.setMinimumSize(880, 480)
        theme.match_title_bar(self, show_title=False)

        root = QWidget()
        self.setCentralWidget(root)
        self.panel = self._build_panel()
        body = QHBoxLayout()
        body.setSpacing(0)
        body.addLayout(self._build_stage(), 1)
        body.addWidget(self.panel)
        box = QVBoxLayout(root)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(0)
        box.addLayout(self._build_header())
        box.addLayout(body, 1)

        self._notice_timer = QTimer(self, singleShot=True)
        self._notice_timer.timeout.connect(self._clear_notice)
        self._add_shortcuts()

        controller.entry_changed.connect(self._show_entry)
        controller.picture_ready.connect(self._show_picture)
        controller.busy_changed.connect(self._set_busy)
        controller.notice.connect(self._show_notice)
        controller.favorites_changed.connect(self._update_heart)
        controller.wallpaper_changed.connect(lambda _entry: self._update_controls())
        self._clear_notice()
        self._update_controls()

    # Construction

    def _build_header(self) -> QHBoxLayout:
        logo = QLabel()
        logo.setPixmap(theme.app_icon().pixmap(20, 20))
        favorites = Button("Favorites", "heart", kind="quiet")
        favorites.clicked.connect(lambda: FavoritesDialog(self.controller, self).exec())
        settings = Button("Settings", "settings", kind="quiet")
        settings.clicked.connect(self.open_settings)
        row = QHBoxLayout()
        row.setContentsMargins(theme.XL, 0, theme.M, theme.S)
        row.setSpacing(theme.XS)
        row.addWidget(logo)
        row.addSpacing(theme.XS)
        row.addWidget(label(APP_NAME, "brand", wrap=False))
        row.addStretch()
        row.addWidget(favorites)
        row.addWidget(settings)
        return row

    def _build_stage(self) -> QVBoxLayout:
        c = self.controller
        self.preview = Preview(c.layout)

        self.back = Button("", "back", "Previous day (Left arrow)", "quiet")
        self.back.clicked.connect(c.previous)
        self.forward = Button("", "forward", "Next day (Right arrow)", "quiet")
        self.forward.clicked.connect(c.next)
        self.pick = Button("Choose a date", "calendar", "Choose a date")
        self.pick.clicked.connect(self._open_calendar)
        self.today = Button("Today", tip="Go to the newest picture (Home)", kind="quiet")
        self.today.clicked.connect(c.go_to_today)
        self.calendar = CalendarPopup(self)
        self.calendar.picked.connect(lambda day: c.show(day))

        self.layout_name = label("Layout", "secondary", wrap=False)
        self.layouts = Select()
        self.layouts.setAccessibleName("Wallpaper layout")
        self.layouts.setToolTip("How the picture fits your screen")
        for layout in Layout:
            self.layouts.addItem(layout.label, layout)
        self.layouts.setCurrentIndex(self.layouts.findData(c.layout))
        self.layouts.activated.connect(
            lambda index: self._choose_layout(self.layouts.itemData(index))
        )
        self.set_button = Button("Set as wallpaper", tip="Use this picture (W)", kind="primary")
        self.set_button.clicked.connect(self._set_wallpaper)
        self.watch = Button("Watch the video", "play", "Opens in your browser", "primary")
        self.watch.clicked.connect(self._watch)
        self.watch.hide()
        self.set_button.reserve("Set as wallpaper", "Current wallpaper", "Apply layout")

        controls = QHBoxLayout()
        controls.setSpacing(theme.XS)
        for widget in (self.back, self.pick, self.forward, self.today):
            controls.addWidget(widget)
        controls.addStretch()
        controls.addWidget(self.layout_name)
        controls.addSpacing(theme.XS)
        controls.addWidget(self.layouts)
        controls.addSpacing(theme.XS)
        controls.addWidget(self.set_button)
        controls.addWidget(self.watch)

        self.notice = label("", "caption")
        self.notice.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.retry = Button("Try again")
        self.retry.clicked.connect(c.retry)
        self.retry.hide()
        caption = QWidget()
        caption.setFixedHeight(theme.CONTROL_HEIGHT)
        status = QHBoxLayout(caption)
        status.setContentsMargins(0, 0, 0, 0)
        status.setSpacing(theme.M)
        status.addWidget(self.notice, 1)
        status.addWidget(self.retry)

        box = QVBoxLayout()
        box.setContentsMargins(theme.XL, 0, theme.XL, theme.S)
        box.setSpacing(0)
        box.addWidget(self.preview, 1)
        box.addSpacing(theme.L)
        box.addLayout(controls)
        box.addSpacing(theme.XS)
        box.addWidget(caption)
        return box

    def _build_panel(self) -> QFrame:
        self.date = label("", "date")
        self.title = label("Finding today's picture…", "title")
        self.title.setTextFormat(Qt.TextFormat.PlainText)
        self.title.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.credit = label("", "credit")
        self.credit.setOpenExternalLinks(True)
        self.explanation = Reader()
        self.explanation.setObjectName("explanation")
        self.explanation.anchorClicked.connect(self._follow)
        self.explanation.setAccessibleName("Explanation")

        self.heart = Button("", "heart", "Add to favorites (F)", "quiet")
        self.heart.clicked.connect(self._toggle_favorite)
        self.save = Button("Save picture", "save", "Save a copy of this picture (Ctrl+S)")
        self.save.clicked.connect(self._save_picture)
        self.web = Button("View on NASA", "globe", "Open this picture's page in your browser")
        self.web.clicked.connect(self._open_page)

        heading = QVBoxLayout()
        heading.setContentsMargins(theme.XL, theme.L, theme.XL, theme.L)
        heading.setSpacing(theme.XS)
        heading.addWidget(self.date)
        heading.addWidget(self.title)
        heading.addWidget(self.credit)
        actions = QHBoxLayout()
        actions.setContentsMargins(theme.L, theme.M, theme.L, theme.M)
        actions.setSpacing(theme.S)
        actions.addWidget(self.save, 1)
        actions.addWidget(self.web, 1)
        actions.addWidget(self.heart)

        panel = QFrame()
        panel.setObjectName("panel")
        box = QVBoxLayout(panel)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(0)
        box.addLayout(heading)
        box.addWidget(rule())
        box.addWidget(self.explanation, 1)
        box.addWidget(rule())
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
        style = f"<style>a {{ color: {theme.LINK}; text-decoration: none; }}</style>"
        credit = entry.credit and f"{style}Credit: {entry.credit}"
        self.credit.setText(credit)
        self.credit.setVisible(bool(credit))
        if self.explanation.property("day") != entry.date.isoformat():
            self.explanation.setProperty("day", entry.date.isoformat())
            self.explanation.set_text(entry.explanation)
        self.watch.setVisible(not entry.is_image)
        self._update_controls()

    def _show_picture(self, picture) -> None:
        self.preview.set_picture(picture)
        self._update_controls()

    def _set_busy(self, busy: bool) -> None:
        self.preview.set_busy(busy)
        if busy:
            self._clear_notice()

    def _show_notice(self, kind: str, text: str) -> None:
        self._notice_timer.stop()
        colour = {"ok": theme.TEXT, "error": theme.ERROR}.get(kind, theme.SECONDARY)
        text = html.escape(text)
        if glyph := {"ok": "check", "error": "error"}.get(kind):
            tint = theme.ACCENT if kind == "ok" else theme.ERROR
            family = theme.icon_font().family()
            text = (
                f"<span style=\"font-family: '{family}'; color: {tint}\">"
                f"{theme.GLYPHS[glyph]}</span>&nbsp;&nbsp;{text}"
            )
        self.notice.setText(f'<span style="color: {colour}">{text}</span>')
        self.retry.setVisible(kind == "error")
        if kind == "error" and not self.controller.entry:
            self.title.setText("No picture yet")
        if kind == "ok":
            self._notice_timer.start(4000)

    def _clear_notice(self) -> None:
        """Go back to describing the chosen layout."""
        self._notice_timer.stop()
        self.notice.setText(html.escape(self.controller.layout.hint))
        self.retry.hide()

    def _update_controls(self) -> None:
        c = self.controller
        entry = c.entry
        self.back.setEnabled(c.can_go_back)
        self.forward.setEnabled(c.can_go_forward)
        for widget in (self.heart, self.web):
            widget.setEnabled(entry is not None)
        self.save.setEnabled(entry is not None and bool(c.library.cached_image(entry.date)))
        in_use = entry is not None and c.is_wallpaper(entry.date)
        if in_use and c.layout_changed:
            text, in_use = "Apply layout", False
        else:
            text = "Current wallpaper" if in_use else "Set as wallpaper"
        self.set_button.setText(text)
        self.set_button.setAccessibleName(text)
        self.set_button.setEnabled(entry is not None and not in_use)
        self.set_button.setVisible(entry is None or entry.is_image)
        self._update_date()
        self._update_heart()

    def _update_date(self) -> None:
        def text(day: date) -> str:
            return format_date(day, short=self.width() < NARROW)

        if entry := self.controller.entry:
            self.pick.setText(text(entry.date))
        self.pick.reserve("Choose a date", *(text(date(2000, m, 28)) for m in range(1, 13)))

    def _update_heart(self) -> None:
        entry = self.controller.entry
        liked = entry is not None and self.controller.is_favorite(entry.date)
        self.heart.set_glyph(*(("heart-full", theme.ACCENT) if liked else ("heart",)))
        tip = "Remove from favorites (F)" if liked else "Add to favorites (F)"
        self.heart.setToolTip(tip)
        self.heart.setAccessibleName(tip)

    # User actions

    def open_settings(self) -> None:
        SettingsDialog(self.controller, self).exec()

    def _choose_layout(self, layout: Layout) -> None:
        self.preview.set_layout(layout)
        self.controller.layout = layout
        self._clear_notice()
        self._update_controls()

    def _open_calendar(self) -> None:
        latest = self.controller.latest_date or date.today()
        current = self.controller.entry.date if self.controller.entry else latest
        self.calendar.open_at(self.pick, current, latest)

    def _set_wallpaper(self) -> None:
        if self.set_button.isVisible() and self.set_button.isEnabled():
            self._show_notice("", "Setting your wallpaper…")
            self.controller.set_wallpaper(self.controller.entry.date)

    def _toggle_favorite(self) -> None:
        if entry := self.controller.entry:
            self.controller.toggle_favorite(entry.date)
            added = self.controller.is_favorite(entry.date)
            self._show_notice("ok", "Added to favorites" if added else "Removed from favorites")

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

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.panel.setFixedWidth(max(300, min(400, round(self.width() * 0.3))))
        wide = self.width() >= NARROW
        self.layout_name.setVisible(wide)
        self.save.set_glyph("save" if wide else "")
        self.web.set_glyph("globe" if wide else "")
        self._update_date()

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
