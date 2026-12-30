from datetime import date
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QSystemTrayIcon

from apod_wallpaper.app import Tray
from apod_wallpaper.controller import Controller
from apod_wallpaper.storage import Library, Settings
from test_controller import FakeNasa, make


class FakeWindow(QObject):
    hidden_to_tray = Signal()
    visible = False
    revealed = 0

    def isVisible(self):
        return self.visible

    def reveal(self):
        self.revealed += 1


@pytest.fixture
def setup(qapp, tmp_path, monkeypatch):
    messages = []
    monkeypatch.setattr(QSystemTrayIcon, "isSystemTrayAvailable", lambda: True)
    monkeypatch.setattr(
        QSystemTrayIcon, "showMessage", lambda _s, _t, text, _i: messages.append(text)
    )
    controller = Controller(Library(FakeNasa(make(1)), tmp_path), Settings())
    window = FakeWindow()
    tray = Tray(qapp, controller, window)
    return SimpleNamespace(c=controller, window=window, tray=tray, messages=messages)


def test_each_picture_is_announced_once(setup):
    setup.c.latest_found.emit(make(1))
    setup.c.latest_found.emit(make(1))
    assert len(setup.messages) == 1
    assert setup.messages[0].startswith("Day 1")
    setup.c.latest_found.emit(make(2))
    assert len(setup.messages) == 2


def test_nothing_is_announced_when_turned_off_or_open(setup):
    setup.window.visible = True
    setup.c.latest_found.emit(make(1))
    setup.window.visible = False
    setup.c.settings.notify = False
    setup.c.latest_found.emit(make(2))
    assert setup.messages == []


def test_selecting_the_notification_opens_that_picture(setup, monkeypatch):
    shown = []
    monkeypatch.setattr(setup.c, "show", lambda day, apply=True: shown.append((day, apply)))
    setup.c.latest_found.emit(make(1))
    setup.tray._icon.messageClicked.emit()
    assert shown == [(date(2026, 1, 1), False)]
    assert setup.window.revealed == 1
