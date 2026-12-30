import time
from datetime import date

import pytest

from apod_wallpaper import windows
from apod_wallpaper.api import Apod, ApodError, NotPublished
from apod_wallpaper.controller import Controller
from apod_wallpaper.layout import Layout
from apod_wallpaper.storage import Library, Settings
from test_storage import picture

DATA = picture()


def make(day, kind="image"):
    url = f"https://assets.science.nasa.gov/content/dam/{day}.png"
    return Apod(date(2026, 1, day), f"Day {day}", "", "", kind, url, "", "")


class FakeNasa:
    def __init__(self, *entries):
        self.entries = {e.date: e for e in entries}
        self.offline = False

    def _check(self):
        if self.offline:
            raise ApodError("offline")

    def latest(self):
        self._check()
        return self.entries[max(self.entries)]

    def get(self, day):
        self._check()
        if day not in self.entries:
            raise NotPublished("none")
        return self.entries[day]

    def download(self, url, timeout, cancelled):
        self._check()
        return DATA


@pytest.fixture
def run(qapp, tmp_path, monkeypatch):
    applied, layouts = [], []
    monkeypatch.setattr(
        windows,
        "set_wallpaper",
        lambda path, layout: (applied.append(path.stem), layouts.append(layout)),
    )
    controllers = []

    def start(nasa, **settings):
        controller = Controller(Library(nasa, tmp_path), Settings(**settings))
        controller.applied, controller.layouts = applied, layouts
        controller.notices = []
        controller.notice.connect(lambda kind, text: controller.notices.append((kind, text)))
        controllers.append(controller)

        def settle():
            """Wait for background work to finish, however slow the machine is."""
            deadline = time.monotonic() + 30
            idle_rounds = 0
            while idle_rounds < 20:
                assert time.monotonic() < deadline, "Background work never finished"
                pools = (controller._pool, controller._prefetch_pool)
                busy = any(pool.activeThreadCount() for pool in pools)
                idle_rounds = 0 if busy else idle_rounds + 1
                qapp.processEvents()  # After the check, so that final results are delivered.
                time.sleep(0.005)

        controller.settle = settle
        controller.start()
        settle()
        return controller

    yield start
    for c in controllers:
        c.stop()
        c._pool.waitForDone()
        c._prefetch_pool.waitForDone()


def test_first_run_sets_todays_picture(run):
    c = run(FakeNasa(make(1), make(2)))
    assert c.applied == ["2026-01-02"]
    assert c.settings.applied_date == "2026-01-02"
    assert c.entry.date.day == 2
    assert not c.can_go_forward


def test_browsing_never_changes_the_wallpaper(run):
    c = run(FakeNasa(make(1), make(4), make(5)))
    c.previous()
    c.settle()
    c.previous()
    c.settle()
    assert c.entry.date.day == 1  # Days without a picture are skipped.
    c.next()
    c.settle()
    assert c.entry.date.day == 4
    c.go_to_today()
    c.settle()
    assert c.entry.date.day == 5
    assert c.applied == ["2026-01-05"]


def test_wallpaper_changes_when_confirmed(run):
    c = run(FakeNasa(make(1), make(2)))
    c.previous()
    c.settle()
    assert not c.is_wallpaper(c.entry.date)
    c.set_wallpaper(c.entry.date)
    c.settle()
    assert c.applied[-1] == "2026-01-01"
    assert c.is_wallpaper(c.entry.date)
    assert c.notices[-1] == ("ok", "Set as your wallpaper")


def test_layout_waits_for_confirmation(run):
    nasa = FakeNasa(make(1))
    c = run(nasa)
    c.layout = Layout.FIT
    c.settle()
    assert c.layouts == [Layout.FILL]
    assert c.layout_changed
    nasa.entries[date(2026, 1, 2)] = make(2)
    c.check_for_new()  # The daily update keeps to the confirmed layout.
    c.settle()
    assert c.layouts == [Layout.FILL, Layout.FILL]
    c.set_wallpaper(c.entry.date)
    c.settle()
    assert c.layouts[-1] is Layout.FIT
    assert c.settings.layout == "fit"
    assert not c.layout_changed


def test_browsing_does_not_cancel_the_daily_update(run):
    nasa = FakeNasa(make(1), make(2))
    c = run(nasa)
    c.previous()
    c.settle()
    nasa.entries[date(2026, 1, 3)] = make(3)
    c.check_for_new()
    c.settle()
    assert c.applied[-1] == "2026-01-03"
    assert c.entry.date.day == 1  # The page being read stays put.


def test_failed_daily_update_is_tried_again(run, monkeypatch):
    def fail(path, layout):
        raise OSError

    working = windows.set_wallpaper
    monkeypatch.setattr(windows, "set_wallpaper", fail)
    c = run(FakeNasa(make(1)))
    assert c.settings.last_auto_date == ""
    assert c.notices[-1][0] == "error"
    monkeypatch.setattr(windows, "set_wallpaper", working)
    c.check_for_new()
    c.settle()
    assert c.applied == ["2026-01-01"]


def test_daily_update_off_leaves_the_desktop_alone(run):
    c = run(FakeNasa(make(1), make(2)), auto_update=False)
    assert c.applied == []
    assert c.entry.date.day == 2


def test_chosen_picture_survives_until_a_new_one_is_published(run):
    nasa = FakeNasa(make(1), make(2))
    c = run(nasa)
    c.set_wallpaper(date(2026, 1, 1))
    c.settle()
    c.check_for_new()
    c.settle()
    assert c.applied[-1] == "2026-01-01"
    nasa.entries[date(2026, 1, 3)] = make(3)
    c.check_for_new()
    c.settle()
    assert c.applied[-1] == "2026-01-03"


def test_video_day_uses_the_most_recent_still(run):
    c = run(FakeNasa(make(1), make(2), make(3, "video")))
    assert c.entry.date.day == 3
    assert c.applied == ["2026-01-02"]
    assert "Day 2" in c.notices[-1][1]


def test_offline_first_run_can_be_retried(run):
    nasa = FakeNasa(make(1))
    nasa.offline = True
    c = run(nasa)
    assert c.notices[-1] == ("error", "offline")
    nasa.offline = False
    c.retry()
    c.settle()
    assert c.applied == ["2026-01-01"]


def test_rapid_clicks_end_on_the_last_picture(run):
    c = run(FakeNasa(*(make(d) for d in range(1, 9))))
    for day in range(7, 1, -1):
        c.set_wallpaper(date(2026, 1, day))
    c.settle()
    assert c.applied[-1] == "2026-01-02"
    assert c.settings.applied_date == "2026-01-02"
