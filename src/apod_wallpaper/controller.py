"""Application logic: which picture is showing, and when it becomes the wallpaper."""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass
from datetime import date, timedelta

from PySide6.QtCore import QObject, QRunnable, QSize, Qt, QThreadPool, QTimer, Signal
from PySide6.QtGui import QImage, QImageReader

from . import windows
from .api import FIRST_DATE, Apod, ApodError, Cancelled, NotPublished, step
from .layout import Layout
from .storage import Library, Settings

log = logging.getLogger(__name__)

CHECK_INTERVAL_MS = 30 * 60 * 1000
RETRY_INTERVAL_MS = 2 * 60 * 1000
PREVIEW_SIDE = 1920


@dataclass(frozen=True)
class Picture:
    """A picture ready for display. `size` is that of the full file, not the preview."""

    day: date
    image: QImage
    size: QSize


def load_picture(day: date, path) -> Picture:
    reader = QImageReader(str(path))
    reader.setDecideFormatFromContent(True)
    size = reader.size()
    if max(size.width(), size.height()) > PREVIEW_SIDE:
        reader.setScaledSize(
            size.scaled(PREVIEW_SIDE, PREVIEW_SIDE, Qt.AspectRatioMode.KeepAspectRatio)
        )
    image = reader.read()
    if image.isNull():
        raise ApodError("The saved picture couldn't be opened.")
    return Picture(day, image, size)


class _Task(QRunnable):
    def __init__(self, work) -> None:
        super().__init__()
        self._work = work

    def run(self) -> None:
        try:
            self._work()
        except Cancelled:
            pass
        except RuntimeError:
            log.debug("Task outlived the app", exc_info=True)
        except Exception:
            log.exception("Background task failed")


class Controller(QObject):
    entry_changed = Signal(object)  # Apod
    picture_ready = Signal(object)  # Picture
    busy_changed = Signal(bool)
    notice = Signal(str, str)  # kind ("ok", "info" or "error"), text
    wallpaper_changed = Signal(object)  # Apod
    favorites_changed = Signal()
    latest_found = Signal(object)  # Apod, after every successful check

    # Results from worker threads. A leading int is the number of the request it belongs to.
    _entry_loaded = Signal(int, object)
    _picture_loaded = Signal(int, object)
    _applied = Signal(object, object, str)
    _apply_failed = Signal(int, object, str, str)
    _finished = Signal(int, str, str)
    _latest_checked = Signal(object, object)
    _latest_failed = Signal(str)

    def __init__(self, library: Library, settings: Settings) -> None:
        super().__init__()
        self.library = library
        self.settings = settings
        self.entry: Apod | None = None
        self.latest_date: date | None = None
        self.layout = Layout(settings.layout)  # As chosen. The desktop's is in the settings.
        self._request = 0
        self._apply_request = 0
        self._retry_apply = None
        self._last_action = self.go_to_today
        self._checking = False
        self._user_waiting = False
        self._show_after_check = False
        self._apply_lock = threading.Lock()

        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(4)
        self._prefetch_pool = QThreadPool(self)
        self._prefetch_pool.setMaxThreadCount(1)

        self._entry_loaded.connect(self._on_entry)
        self._picture_loaded.connect(self._on_picture)
        self._applied.connect(self._on_applied)
        self._apply_failed.connect(self._on_apply_failed)
        self._finished.connect(self._on_finished)
        self._latest_checked.connect(self._on_latest)
        self._latest_failed.connect(self._on_latest_failed)

        self._timer = QTimer(self)
        self._timer.timeout.connect(self.check_for_new)

    # Actions

    def start(self) -> None:
        """Show the current wallpaper's entry, then look for a new picture."""
        applied = self.settings.applied_date
        if applied and self.library.cached_entry(date.fromisoformat(applied)):
            self.show(date.fromisoformat(applied))
        else:
            self._show_after_check = True
        self.check_for_new()

    def stop(self) -> None:
        self._timer.stop()
        self._request += 1
        self._apply_request += 1
        self._prefetch_pool.clear()
        self._pool.clear()

    @property
    def can_go_back(self) -> bool:
        return self.entry is not None and self.entry.date > FIRST_DATE

    @property
    def can_go_forward(self) -> bool:
        return self.entry is not None and self.entry.date < self._latest_or_guess()

    def _latest_or_guess(self) -> date:
        # Before NASA has answered, assume today: `step` copes if that turns out to be too new.
        return self.latest_date or date.today()

    def previous(self) -> None:
        if self.can_go_back:
            self.show(self.entry.date - timedelta(days=1), direction=-1)

    def next(self) -> None:
        if self.can_go_forward:
            self.show(self.entry.date + timedelta(days=1), direction=1)

    def go_to_today(self) -> None:
        self._last_action = self.go_to_today
        self._user_waiting = True
        self._show_after_check = True
        self.check_for_new()

    def retry(self) -> None:
        if self._retry_apply:
            self._retry_apply()
        self._last_action()

    def show(self, day: date, direction: int = 0, note: str = "") -> None:
        """Load a day's entry and picture for viewing. The wallpaper isn't changed.

        `note` is shown once everything has loaded.
        """
        self._last_action = lambda: self.show(day, direction, note)
        self._show_after_check = False
        self._request += 1
        request = self._request
        latest = max(self._latest_or_guess(), day if not direction else FIRST_DATE)
        self.busy_changed.emit(True)
        self._pool.start(_Task(lambda: self._load(request, day, direction, latest, note)))

    def set_wallpaper(self, day: date, handles: str = "") -> None:
        """Make a day's picture the wallpaper, whatever is being viewed meanwhile.

        `handles` is the date of the daily update this completes, if any.
        """
        self._retry_apply = None
        self._apply_request += 1
        request = self._apply_request
        # A layout the user is only trying out isn't theirs until they confirm it.
        layout = Layout(self.settings.layout) if handles else self.layout
        self._pool.start(_Task(lambda: self._apply(request, day, layout, handles)))

    def is_wallpaper(self, day: date) -> bool:
        return self.settings.applied_date == day.isoformat() and windows.is_wallpaper(
            self.library.cached_image(day)
        )

    @property
    def layout_changed(self) -> bool:
        """Whether a layout has been chosen but not yet used on the desktop."""
        return self.layout.value != self.settings.layout

    def is_favorite(self, day: date) -> bool:
        return day.isoformat() in self.settings.favorites

    def toggle_favorite(self, day: date) -> None:
        key = day.isoformat()
        if key in self.settings.favorites:
            self.settings.favorites.remove(key)
        else:
            self.settings.favorites.append(key)
        self.settings.save()
        self.favorites_changed.emit()

    def check_for_new(self) -> None:
        if self._checking:
            return
        self._checking = True
        if self._show_after_check:
            self.busy_changed.emit(True)
        self._pool.start(_Task(self._check_latest))

    # Worker threads

    def _load(self, request: int, day: date, direction: int, latest: date, note: str) -> None:
        def cancelled() -> bool:
            return request != self._request

        try:
            entry = step(self.library.entry, day, direction, latest)
            if cancelled():
                raise Cancelled
            self._entry_loaded.emit(request, entry)
            path = self.library.image(entry, cancelled)
            self._picture_loaded.emit(request, load_picture(entry.date, path))
            self._finished.emit(request, "info", note)
        except NotPublished as exc:
            self._finished.emit(request, "info", str(exc))
        except ApodError as exc:
            self._finished.emit(request, "error", str(exc))
        except OSError:
            log.exception("Could not save the picture")
            self._finished.emit(request, "error", "The picture couldn't be saved on this PC.")

    def _apply(self, request: int, day: date, layout: Layout, handles: str) -> None:
        def cancelled() -> bool:
            return request != self._apply_request

        try:
            entry = self.library.entry(day)
            path = self.library.image(entry, cancelled)
            with self._apply_lock:  # Quick clicks must reach the desktop in order.
                if cancelled():
                    raise Cancelled
                windows.set_wallpaper(path, layout)
                self._applied.emit(entry, layout, handles)
        except ApodError as exc:
            self._apply_failed.emit(request, day, handles, str(exc))
        except OSError:
            log.exception("Could not set the wallpaper")
            text = "Windows couldn't set this picture. Please try again."
            self._apply_failed.emit(request, day, handles, text)

    def _check_latest(self) -> None:
        try:
            latest = self.library.latest()
            still = latest
            if not latest.is_image:
                # Find the picture to use as wallpaper while the newest entry is a video.
                still = None
                day = latest.date
                for _ in range(7):
                    candidate = step(self.library.entry, day - timedelta(days=1), -1, latest.date)
                    if candidate.is_image:
                        still = candidate
                        break
                    day = candidate.date
            self._latest_checked.emit(latest, still)
        except ApodError as exc:
            self._latest_failed.emit(str(exc))
        except Exception:
            log.exception("Checking for a new picture failed")
            self._latest_failed.emit("Something went wrong. Please try again.")

    # Results, back on the main thread

    def _on_entry(self, request: int, entry: Apod) -> None:
        if request == self._request:
            self.entry = entry
            self.entry_changed.emit(entry)

    def _on_picture(self, request: int, picture: Picture) -> None:
        if request == self._request:
            self.picture_ready.emit(picture)

    def _on_applied(self, entry: Apod, layout: Layout, handles: str) -> None:
        self.settings.layout = layout.value
        self.settings.applied_date = entry.date.isoformat()
        if not handles and self.latest_date:
            handles = self.latest_date.isoformat()  # The user's own choice outranks today's.
        self.settings.last_auto_date = max(self.settings.last_auto_date, handles)
        self.settings.save()
        self.wallpaper_changed.emit(entry)
        if self.latest_date is None or entry.date.isoformat() == handles or self._is_shown(entry):
            self.notice.emit("ok", "Set as your wallpaper")

    def _is_shown(self, entry: Apod) -> bool:
        return self.entry is not None and self.entry.date == entry.date

    def _on_apply_failed(self, request: int, day: date, handles: str, text: str) -> None:
        if request == self._apply_request:
            self._retry_apply = lambda: self.set_wallpaper(day, handles)
            self.notice.emit("error", text)

    def _on_finished(self, request: int, kind: str, text: str) -> None:
        if request != self._request:
            return
        self.busy_changed.emit(False)
        if text:  # Showing the entry already cleared the last notice.
            self.notice.emit(kind, text)
        if kind != "error" and self.entry:
            self._prefetch(self.entry.date - timedelta(days=1))
        keep = {*self.settings.favorites, self.settings.applied_date}
        self._prefetch_pool.start(_Task(lambda: self.library.prune(keep)))

    def _prefetch(self, day: date) -> None:
        """Fetch the day before in the background so the back arrow feels instant."""
        request = self._request

        def work() -> None:
            try:
                entry = self.library.entry(day)
                self.library.image(entry, lambda: request != self._request)
            except (ApodError, OSError):
                pass  # It will be fetched again, with proper messages, if it's needed.

        if day >= FIRST_DATE:
            self._prefetch_pool.start(_Task(work))

    def _on_latest(self, latest: Apod, still: Apod | None) -> None:
        self._checking = False
        self._timer.start(CHECK_INTERVAL_MS)
        self.latest_date = latest.date
        asked, self._user_waiting = self._user_waiting, False
        show, self._show_after_check = self._show_after_check, False

        handled = self.settings.last_auto_date
        today = latest.date.isoformat()
        update = self.settings.auto_update and today > handled
        # Don't turn the page on someone who is looking at a different picture.
        browsing = self.entry is not None and not self.is_wallpaper(self.entry.date)
        note = ""
        if update and latest.is_image:
            self.set_wallpaper(latest.date, handles=today)
        elif update:
            # Only use the older picture if the daily update hasn't been past it already.
            if still and (not self.settings.applied_date or still.date.isoformat() > handled):
                note = f"Today's APOD is a video, so your wallpaper is “{still.title}”."
                self.set_wallpaper(still.date, handles=today)
            else:
                note = "Today's APOD is a video, so your wallpaper stays as it was."
                self.settings.last_auto_date = today
                self.settings.save()

        if asked or show or (update and not browsing):
            self.show(latest.date, note=note)
        elif self.entry:
            self.entry_changed.emit(self.entry)  # Refresh the arrows now the newest is known.
        self.latest_found.emit(latest)

    def _on_latest_failed(self, text: str) -> None:
        self._checking = False
        self._timer.start(RETRY_INTERVAL_MS)
        waiting = self._user_waiting or self._show_after_check
        self._user_waiting = False
        if waiting:
            self.busy_changed.emit(False)
            self.notice.emit("error", text)
