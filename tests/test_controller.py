import time
from datetime import date

import pytest

from apod_wallpaper import windows
from apod_wallpaper.api import Apod, ApodError, NotPublished
from apod_wallpaper.controller import Controller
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
    applied = []
    monkeypatch.setattr(windows, "set_wallpaper", lambda path, layout: applied.append(path.stem))
    controllers = []

    def start(nasa, **settings):
        controller = Controller(Library(nasa, tmp_path), Settings(**settings))
        controller.applied = applied
        controller.notices = []
        controller.notice.connect(lambda kind, text: controller.notices.append((kind, text)))
        controllers.append(controller)

        def settle():
            deadline = time.monotonic() + 0.4
            while time.monotonic() < deadline:
                qapp.processEvents()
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


def test_arrows_set_the_wallpaper_and_skip_missing_days(run):
    c = run(FakeNasa(make(1), make(4), make(5)))
    c.previous()
    c.settle()
    c.previous()
    c.settle()
    assert c.applied == ["2026-01-05", "2026-01-04", "2026-01-01"]
    c.next()
    c.settle()
    assert c.applied[-1] == "2026-01-04"


def test_daily_update_off_leaves_the_desktop_alone(run):
    c = run(FakeNasa(make(1), make(2)), auto_update=False)
    assert c.applied == []
    assert c.entry.date.day == 2


def test_chosen_picture_survives_until_a_new_one_is_published(run):
    nasa = FakeNasa(make(1), make(2))
    c = run(nasa)
    c.previous()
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


def test_browsing_to_a_video_keeps_the_wallpaper(run):
    c = run(FakeNasa(make(1, "video"), make(2)))
    c.previous()
    c.settle()
    assert c.applied == ["2026-01-02"]
    assert c.notices[-1][0] == "info"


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
        c.show(date(2026, 1, day))
    c.settle()
    assert c.applied[-1] == "2026-01-02"
    assert c.settings.applied_date == "2026-01-02"
