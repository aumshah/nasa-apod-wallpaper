"""Settings, favourites and the on-disk picture cache."""

from __future__ import annotations

import json
import os
import threading
from collections.abc import Callable
from dataclasses import asdict, dataclass, field, fields
from datetime import date
from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QSize, Qt
from PySide6.QtGui import QImage, QImageReader

from . import APP_NAME
from .api import Apod, ApodClient, ApodError, Cancelled, image_candidates
from .layout import Layout

KEEP_RECENT = 40
MAX_SIDE = 7680
THUMB_SIZE = QSize(360, 220)


def _base(variable: str) -> Path:
    return Path(os.environ.get(variable) or Path.home()) / APP_NAME


def _write_atomic(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".tmp")
    temp.write_bytes(data)
    os.replace(temp, path)


@dataclass
class Settings:
    auto_update: bool = True
    keep_in_tray: bool = True
    notify: bool = True
    layout: str = Layout.FILL.value
    welcomed: bool = False
    tray_hint_shown: bool = False
    applied_date: str = ""  # Picture currently used as the wallpaper
    last_auto_date: str = ""  # Newest APOD the daily update has already handled
    notified_date: str = ""  # Newest APOD the user has been told about
    favorites: list[str] = field(default_factory=list)

    @classmethod
    def path(cls) -> Path:
        return _base("APPDATA") / "settings.json"

    @classmethod
    def load(cls) -> Settings:
        settings = cls()
        try:
            data = json.loads(cls.path().read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return settings
        if isinstance(data, dict):
            for f in fields(cls):
                if type(data.get(f.name)) is type(getattr(settings, f.name)):
                    setattr(settings, f.name, data[f.name])
        if settings.layout not in {layout.value for layout in Layout}:
            settings.layout = Layout.FILL.value
        settings.favorites = [d for d in settings.favorites if _is_date(d)]
        for name in ("applied_date", "last_auto_date", "notified_date"):
            if not _is_date(getattr(settings, name)):
                setattr(settings, name, "")
        return settings

    def save(self) -> None:
        _write_atomic(self.path(), json.dumps(asdict(self), indent=2).encode())


def _is_date(value) -> bool:
    try:
        date.fromisoformat(value)
        return True
    except (TypeError, ValueError):
        return False


class Library:
    """Fetches entries and pictures, keeping copies so browsing is quick and works offline."""

    def __init__(self, client: ApodClient, root: Path | None = None) -> None:
        self.client = client
        self.root = root or _base("LOCALAPPDATA")
        self.entries = self.root / "entries"
        self.images = self.root / "images"
        self.thumbs = self.root / "thumbs"
        for folder in (self.entries, self.images, self.thumbs):
            folder.mkdir(parents=True, exist_ok=True)
        self._locks: dict[date, threading.Lock] = {}
        self._guard = threading.Lock()

    # Entries

    def latest(self) -> Apod:
        entry = self.client.latest()
        self._store(entry)
        return entry

    def entry(self, day: date) -> Apod:
        return self.cached_entry(day) or self._store(self.client.get(day))

    def cached_entry(self, day: date) -> Apod | None:
        try:
            text = (self.entries / f"{day}.json").read_text(encoding="utf-8")
            return Apod.from_dict(json.loads(text))
        except (OSError, ValueError, TypeError, KeyError):
            return None

    def _store(self, entry: Apod) -> Apod:
        data = json.dumps(entry.to_dict(), ensure_ascii=False).encode()
        _write_atomic(self.entries / f"{entry.date}.json", data)
        return entry

    # Pictures

    def cached_image(self, day: date) -> Path | None:
        for suffix in (".jpg", ".png"):
            path = self.images / f"{day}{suffix}"
            if path.exists():
                return path
        return None

    def image(self, entry: Apod, cancelled: Callable[[], bool] = lambda: False) -> Path:
        with self._guard:
            lock = self._locks.setdefault(entry.date, threading.Lock())
        with lock:
            if path := self.cached_image(entry.date):
                return path
            if not entry.image_url:
                raise ApodError("NASA hasn't provided a picture file for this day.")
            error = ApodError("The picture couldn't be downloaded. Please try again.")
            for url, timeout in image_candidates(entry.image_url):
                if cancelled():
                    raise Cancelled
                try:
                    data = self.client.download(url, timeout, cancelled)
                    return self._save_image(entry.date, data)
                except ApodError as exc:
                    error = exc
            raise error

    def _save_image(self, day: date, data: bytes) -> Path:
        buffer = QBuffer()
        buffer.setData(QByteArray(data))
        buffer.open(QIODevice.OpenModeFlag.ReadOnly)
        reader = QImageReader(buffer)
        reader.setDecideFormatFromContent(True)
        kind = bytes(reader.format()).decode()
        size = reader.size()
        too_big = max(size.width(), size.height()) > MAX_SIDE
        if too_big:
            limit = QSize(MAX_SIDE, MAX_SIDE)
            reader.setScaledSize(size.scaled(limit, Qt.AspectRatioMode.KeepAspectRatio))
        picture = reader.read()
        if picture.isNull():
            raise ApodError("This picture's format isn't supported.")

        thumb = picture.scaled(
            THUMB_SIZE,
            Qt.AspectRatioMode.KeepAspectRatioByExpanding,
            Qt.TransformationMode.SmoothTransformation,
        )
        x = (thumb.width() - THUMB_SIZE.width()) // 2
        y = (thumb.height() - THUMB_SIZE.height()) // 2
        thumb = thumb.copy(x, y, THUMB_SIZE.width(), THUMB_SIZE.height())
        thumb.convertToFormat(QImage.Format.Format_RGB32).save(
            str(self.thumbs / f"{day}.jpg"), "JPG", 88
        )

        # Keep NASA's own bytes whenever Windows can use them directly.
        if kind in ("jpeg", "png") and not too_big:
            path = self.images / f"{day}{'.jpg' if kind == 'jpeg' else '.png'}"
            _write_atomic(path, data)
            return path
        path = self.images / f"{day}.jpg"
        out = QBuffer()
        out.open(QIODevice.OpenModeFlag.WriteOnly)
        picture.convertToFormat(QImage.Format.Format_RGB32).save(out, "JPG", 95)
        _write_atomic(path, bytes(out.data()))
        return path

    def prune(self, keep: set[str]) -> None:
        """Delete all but the most recently added pictures, sparing the dates in `keep`."""
        try:
            files = sorted(self.images.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True)
            for path in [p for p in files if p.stem not in keep][KEEP_RECENT:]:
                path.unlink()
        except OSError:
            pass  # A file in use now can be removed next time.
