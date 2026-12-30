import os
from datetime import date

import pytest
from PySide6.QtCore import QBuffer, QIODevice
from PySide6.QtGui import QImage

from apod_wallpaper import storage
from apod_wallpaper.api import Apod, ApodError
from apod_wallpaper.storage import Library, Settings

DAY = date(2026, 1, 2)


def picture(kind="PNG", width=640, height=480):
    image = QImage(width, height, QImage.Format.Format_RGB32)
    image.fill(0x223344)
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    assert image.save(buffer, kind)
    return bytes(buffer.data())


def entry():
    url = "https://assets.science.nasa.gov/content/dam/a.png"
    return Apod(DAY, "T", "", "", "image", url, "", "")


class FakeClient:
    def __init__(self, *replies):
        self.replies = list(replies)

    def download(self, url, timeout, cancelled):
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


def test_settings_round_trip():
    settings = Settings(layout="fit", favorites=["2026-01-02"])
    settings.save()
    assert Settings.load() == settings


@pytest.mark.parametrize(
    "text", ["", "{", "[]", '{"layout": "sideways", "auto_update": 3, "favorites": ["x"]}']
)
def test_damaged_settings_fall_back_to_defaults(text):
    Settings.path().parent.mkdir(parents=True)
    Settings.path().write_text(text)
    assert Settings.load() == Settings()


def test_download_falls_back_after_server_error(tmp_path):
    data = picture()
    library = Library(FakeClient(ApodError("504"), data), tmp_path)
    path = library.image(entry())
    assert path.read_bytes() == data
    assert (tmp_path / "thumbs" / f"{DAY}.jpg").exists()


def test_unreadable_pictures_are_never_cached(tmp_path):
    library = Library(FakeClient(b"<html>", b"", b"junk"), tmp_path)
    with pytest.raises(ApodError):
        library.image(entry())
    assert library.cached_image(DAY) is None


def test_unusual_formats_and_huge_pictures_become_jpeg(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "MAX_SIDE", 300)
    path = Library(FakeClient(picture("BMP")), tmp_path).image(entry())
    assert path.suffix == ".jpg"
    assert QImage(str(path)).width() == 300


def test_prune_keeps_favorites(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "KEEP_RECENT", 1)
    library = Library(FakeClient(), tmp_path)
    for age, name in enumerate(["new", "old", "favorite"]):
        path = library.images / f"{name}.jpg"
        path.write_bytes(b"x")
        os.utime(path, (1000 - age, 1000 - age))
    library.prune({"favorite"})
    assert {p.stem for p in library.images.iterdir()} == {"new", "favorite"}
