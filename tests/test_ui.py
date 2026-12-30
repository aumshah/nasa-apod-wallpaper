from datetime import date

import pytest
from PySide6.QtCore import QEvent, QRect, Qt
from PySide6.QtGui import QFocusEvent, QFontDatabase
from PySide6.QtTest import QTest

from apod_wallpaper.controller import Controller
from apod_wallpaper.layout import Layout
from apod_wallpaper.storage import Library, Settings
from apod_wallpaper.ui import theme
from apod_wallpaper.ui.controls import Button
from apod_wallpaper.ui.dialogs import FavoritesDialog, SettingsDialog
from apod_wallpaper.ui.main_window import MainWindow
from test_controller import FakeNasa, make


@pytest.fixture
def window(qapp, tmp_path):
    for name in ("segoeui.ttf", "seguisb.ttf"):  # Off screen, Qt doesn't find these itself.
        QFontDatabase.addApplicationFont(f"C:/Windows/Fonts/{name}")
    qapp.setStyleSheet(theme.STYLE)
    settings = Settings(applied_date="2026-01-01")
    controller = Controller(Library(FakeNasa(make(1), make(2)), tmp_path), settings)
    window = MainWindow(controller)
    window.show()
    yield window
    controller.stop()
    controller._pool.waitForDone()
    controller._prefetch_pool.waitForDone()


def view(window, day):
    window.controller.entry = make(day)
    window.controller.entry_changed.emit(make(day))


def test_choosing_a_layout_only_offers_to_apply_it(window, monkeypatch):
    applied = []
    monkeypatch.setattr(window.controller, "set_wallpaper", applied.append)
    view(window, 1)
    assert window.set_button.text() == "Current wallpaper"
    assert not window.set_button.isEnabled()
    window._choose_layout(Layout.FIT)
    assert window.set_button.text() == "Apply layout"
    assert window.notice.text() == Layout.FIT.hint
    assert applied == []
    window.set_button.click()
    assert applied == [date(2026, 1, 1)]


@pytest.mark.parametrize("size", [(880, 480), (1040, 600), (1240, 640), (2400, 1300)])
def test_controls_never_overlap(window, qapp, size):
    view(window, 2)
    window.resize(*size)
    qapp.processEvents()
    assert window.width() == size[0]
    buttons = [b for b in window.findChildren(Button) if b.isVisible()] + [window.layouts]
    areas = [QRect(b.mapTo(window, b.rect().topLeft()), b.size()) for b in buttons]
    for i, area in enumerate(areas):
        assert window.rect().contains(area)
        assert buttons[i].width() >= buttons[i].minimumSizeHint().width()
        assert not any(area.intersects(other) for other in areas[i + 1 :])


def test_new_explanations_start_at_the_top(window, qapp):
    window.explanation.set_text("words " * 2000)
    qapp.processEvents()
    bar = window.explanation.verticalScrollBar()
    bar.setValue(bar.maximum())
    assert bar.value() > 0
    window.explanation.set_text("more words " * 2000)
    assert bar.value() == 0


def test_settings_are_saved_as_they_change(window):
    dialog = SettingsDialog(window.controller)
    dialog.show()
    QTest.mouseClick(dialog.tray, Qt.MouseButton.LeftButton)
    assert Settings.load().keep_in_tray is False
    QTest.keyClick(dialog.tray, Qt.Key.Key_Space)
    assert Settings.load().keep_in_tray is True


def test_removing_the_last_favorite_shows_the_empty_page(window):
    window.controller.toggle_favorite(date(2026, 1, 1))
    dialog = FavoritesDialog(window.controller)
    assert dialog.list.count() == 1
    dialog.remove.click()
    assert dialog.pages.currentIndex() == 1
    assert dialog.actions.isHidden()


def test_focus_is_outlined_for_the_keyboard_only(qapp):
    button = Button("Go")
    for reason, outlined in (
        (Qt.FocusReason.TabFocusReason, True),
        (Qt.FocusReason.MouseFocusReason, False),
    ):
        qapp.sendEvent(button, QFocusEvent(QEvent.Type.FocusIn, reason))
        assert button._ring is outlined
