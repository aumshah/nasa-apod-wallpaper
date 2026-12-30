from apod_wallpaper.layout import Layout, place

SCREEN = (1920, 1080)


def test_fill_covers_the_screen():
    [(x, y, w, h)] = place(Layout.FILL, (1000, 1000), SCREEN)
    assert (w, h) == (1920, 1920)
    assert (x, y) == (0, -420)


def test_fit_stays_inside_the_screen():
    assert place(Layout.FIT, (1000, 1000), SCREEN) == [(420, 0, 1080, 1080)]


def test_stretch_matches_the_screen():
    assert place(Layout.STRETCH, (10, 10), SCREEN) == [(0, 0, 1920, 1080)]


def test_center_keeps_the_original_size():
    assert place(Layout.CENTER, (100, 80), SCREEN) == [(910, 500, 100, 80)]


def test_tile_repeats_until_the_screen_is_covered():
    assert len(place(Layout.TILE, (1000, 1000), SCREEN)) == 4


def test_empty_picture_draws_nothing():
    assert place(Layout.FILL, (0, 0), SCREEN) == []
