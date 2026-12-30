from datetime import date

import pytest

from apod_wallpaper.api import (
    Apod,
    ApodError,
    NotPublished,
    image_candidates,
    internal_date,
    parse_entry,
    sanitise,
    step,
)

ASSETS = "https://assets.science.nasa.gov"


def raw(**changes):
    return {
        "date": "2026-12-01",
        "title": "Stars &amp; Dust",
        "permalink": "https://science.nasa.gov/image-article/apod-2026-december-1-x/",
        "media_type": "image",
        "explanation": "<strong>Explanation:</strong> A <a href='https://e.org/'>star </a>.",
        "credit": "<b> Image Credit &amp; Copyright: </b> Ada",
        "hdurl": f"{ASSETS}/content/dam/science/cds/apod/apod/2026/december/a.jpg",
        "basic_html": "",
        **changes,
    }


def test_parses_and_cleans_entry():
    entry = parse_entry(raw())
    assert entry.title == "Stars & Dust"
    assert entry.explanation == 'A <a href="https://e.org/">star</a>.'
    assert entry.credit == "Ada"
    assert entry.is_image


def test_placeholder_thumbnail_is_replaced_by_real_picture():
    entry = parse_entry(
        raw(
            hdurl=f"{ASSETS}/content/dam/science/misc/news-thumbnail.png",
            basic_html=f'<a href="{ASSETS}/dynamicimage/assets/science/cds/apod/apod/b.gif?w=1">',
        )
    )
    assert entry.image_url == f"{ASSETS}/content/dam/science/cds/apod/apod/b.gif"


def test_images_from_other_hosts_are_ignored():
    assert parse_entry(raw(hdurl="https://evil.example/apod/a.jpg")).image_url == ""


def test_youtube_embed_becomes_watch_link():
    entry = parse_entry(
        raw(media_type="video", basic_html='<iframe src="//www.youtube.com/embed/a_b-1?rel=0">')
    )
    assert entry.video_url == "https://www.youtube.com/watch?v=a_b-1"


@pytest.mark.parametrize("bad", [{}, {"date": "nope", "title": "x"}, {"date": None}])
def test_malformed_entry_raises_readable_error(bad):
    with pytest.raises(ApodError):
        parse_entry(bad)


def test_sanitise_removes_unsafe_markup():
    result = sanitise(
        "<script>x()</script><a href='javascript:x()'>one</a> <img src=x> <b>two</b> 1 &lt; 2"
    )
    assert result == "one <b>two</b> 1 &lt; 2"


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("https://apod.nasa.gov/apod/ap950616.html", date(1995, 6, 16)),
        ("https://apod.nasa.gov/apod/ap160118.html", date(2016, 1, 18)),
        ("https://science.nasa.gov/image-article/apod-2026-march-12-a-b/", date(2026, 3, 12)),
        ("https://apod.nasa.gov/apod/ap169918.html", None),
        ("https://science.nasa.gov/moon/", None),
    ],
)
def test_internal_date(url, expected):
    assert internal_date(url) == expected


def test_resized_copy_is_tried_between_attempts_at_the_original():
    url = f"{ASSETS}/content/dam/science/a.png"
    urls = [u for u, _ in image_candidates(url)]
    assert urls[0] == urls[2] == url
    assert urls[1].startswith(f"{ASSETS}/dynamicimage/assets/science/a.png?")


def test_summary_is_plain_text_and_short():
    entry = parse_entry(
        raw(explanation="What is <a href='https://e.org/'>this</a>? A star &amp; dust.")
    )
    assert entry.summary() == "What is this? A star & dust."
    long = parse_entry(raw(explanation="word " * 100)).summary()
    assert len(long) <= 181 and long.endswith("word…")


def test_entry_round_trips():
    entry = parse_entry(raw())
    assert Apod.from_dict(entry.to_dict()) == entry


def lookup(*published):
    def get(day):
        if day not in published:
            raise NotPublished("none")
        return day

    return get


def test_step_skips_missing_days_in_direction_of_travel():
    get = lookup(date(2020, 1, 1), date(2020, 1, 5))
    latest = date(2020, 1, 5)
    assert step(get, date(2020, 1, 4), -1, latest) == date(2020, 1, 1)
    assert step(get, date(2020, 1, 2), 1, latest) == latest


def test_step_does_not_wander_from_an_exact_date():
    with pytest.raises(NotPublished):
        step(lookup(date(2020, 1, 1)), date(2020, 1, 2), 0, date(2020, 1, 5))


def test_step_stops_at_the_first_apod():
    with pytest.raises(NotPublished):
        step(lookup(), date(1995, 6, 17), -1, date(2020, 1, 1))
