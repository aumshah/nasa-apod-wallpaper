"""Client for NASA's APOD feed.

The well-known ``api.nasa.gov/planetary/apod`` endpoint stopped working when APOD moved to
science.nasa.gov in 2026. Its replacement, used here, needs no API key.
"""

from __future__ import annotations

import html
import re
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import date, timedelta
from html.parser import HTMLParser

import requests

from . import __version__

API_URL = "https://science.nasa.gov/wp-json/wp/v2/apod-basic"
FIRST_DATE = date(1995, 6, 16)
MAX_DOWNLOAD_BYTES = 150 * 1024 * 1024
MAX_GAP_DAYS = 10  # How far to look past days on which no picture was published.

_ORIGINAL_PREFIX = "https://assets.science.nasa.gov/content/dam/"
_RESIZED_PREFIX = "https://assets.science.nasa.gov/dynamicimage/assets/"
_MONTHS = (
    "january february march april may june july august september october november december"
).split()


class ApodError(Exception):
    """An error whose message can be shown to the user."""


class NotPublished(ApodError):
    """There is no APOD for the requested date."""


class Cancelled(Exception):
    """The user moved on before the work finished."""


@dataclass(frozen=True)
class Apod:
    date: date
    title: str
    explanation: str  # Sanitised HTML
    credit: str  # Sanitised HTML
    media_type: str
    image_url: str
    video_url: str
    page_url: str

    @property
    def is_image(self) -> bool:
        return self.media_type == "image"

    def summary(self, limit: int = 180) -> str:
        """The opening of the explanation as plain text, cut at a sentence or word."""
        text = html.unescape(re.sub(r"<[^>]+>", "", self.explanation))
        sentences = re.split(r"(?<=[.!?])\s+", text)
        result = sentences[0]
        for sentence in sentences[1:]:
            if len(result) >= limit // 2 or len(result) + len(sentence) >= limit:
                break
            result += f" {sentence}"
        if len(result) > limit:
            result = result[:limit].rsplit(" ", 1)[0].rstrip(",;:") + "…"
        return result

    def to_dict(self) -> dict:
        return {**asdict(self), "date": self.date.isoformat()}

    @classmethod
    def from_dict(cls, data: dict) -> Apod:
        return cls(**{**data, "date": date.fromisoformat(data["date"])})


def internal_date(url: str) -> date | None:
    """Return the date an APOD page link points to, or None for any other link."""
    try:
        if m := re.search(r"apod\.nasa\.gov/apod/ap(\d\d)(\d\d)(\d\d)\.html", url):
            yy, mm, dd = map(int, m.groups())
            return date(yy + (1900 if yy >= 95 else 2000), mm, dd)
        if m := re.search(r"/image-article/apod-(\d{4})-([a-z]+)-(\d{1,2})(?:-|/|$)", url):
            return date(int(m[1]), _MONTHS.index(m[2]) + 1, int(m[3]))
    except ValueError:
        pass
    return None


class _Sanitiser(HTMLParser):
    """Keep only basic formatting and web links from NASA's markup."""

    KEEP = {"b", "i", "em", "strong"}
    DROP_CONTENT = {"script", "style"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.out: list[str] = []
        self._links: list[bool] = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in self.DROP_CONTENT:
            self._skip += 1
        elif tag in self.KEEP:
            self.out.append(f"<{tag}>")
        elif tag in ("br", "p"):
            self.out.append(" ")
        elif tag == "a":
            href = (dict(attrs).get("href") or "").strip()
            linked = internal_date(href)
            if linked:
                href = f"apod:{linked.isoformat()}"
            keep = href.startswith(("http://", "https://", "apod:"))
            self._links.append(keep)
            if keep:
                self.out.append(f'<a href="{html.escape(href)}">')

    def handle_endtag(self, tag):
        if tag in self.DROP_CONTENT:
            self._skip = max(0, self._skip - 1)
        elif tag in self.KEEP:
            self.out.append(f"</{tag}>")
        elif tag == "a" and self._links and self._links.pop():
            self.out.append("</a>")

    def handle_data(self, data):
        if not self._skip:
            self.out.append(html.escape(data, quote=False))


def sanitise(markup: str) -> str:
    parser = _Sanitiser()
    parser.feed(markup or "")
    parser.close()
    text = re.sub(r"\s+", " ", "".join(parser.out))
    text = re.sub(r"\s+(</a>)", r"\1 ", text)
    text = re.sub(r"\s+([.,;:!?)])", r"\1", text)
    return re.sub(r"\s+", " ", text).strip()


def _strip_label(markup: str, label: str) -> str:
    return re.sub(rf"^\s*<(b|strong)>\s*{label}[^:]*:\s*</\1>\s*", "", markup, flags=re.I)


def _find_image_url(data: dict) -> str:
    # Some older entries list a generic NASA thumbnail as `hdurl`. The real picture is then only
    # linked from the page markup.
    candidates = [data.get("hdurl") or ""]
    candidates += re.findall(
        r'<(?:a|img)\b[^>]*?(?:href|src)="([^"]+)"', data.get("basic_html") or "", flags=re.I
    )
    for url in candidates:
        url = html.unescape(url).split("?")[0]
        if url.startswith("https://assets.science.nasa.gov/") and "/apod/" in url:
            if re.search(r"\.(jpe?g|png|gif|webp|bmp|tiff?)$", url, flags=re.I):
                return url.replace(_RESIZED_PREFIX, _ORIGINAL_PREFIX)
    return ""


def _find_video_url(data: dict) -> str:
    m = re.search(
        r'<(?:iframe|source|video|embed)\b[^>]*?\bsrc="([^"]+)"',
        data.get("basic_html") or "",
        flags=re.I,
    )
    if not m:
        return ""
    url = html.unescape(m[1])
    if url.startswith("//"):
        url = "https:" + url
    if yt := re.search(r"youtube(?:-nocookie)?\.com/embed/([\w-]+)", url):
        return f"https://www.youtube.com/watch?v={yt[1]}"
    return url if url.startswith("https://") else ""


def parse_entry(data: dict) -> Apod:
    try:
        day = date.fromisoformat(data["date"])
        title = html.unescape(data["title"]).strip()
    except (KeyError, TypeError, ValueError) as exc:
        raise ApodError("NASA sent a reply the app couldn't read. Please try again later.") from exc
    page = data.get("permalink") or ""
    return Apod(
        date=day,
        title=title,
        explanation=_strip_label(sanitise(data.get("explanation", "")), "Explanation"),
        credit=_strip_label(
            sanitise(data.get("credit") or data.get("copyright") or ""), "(?:Image |Video )?Credit"
        ),
        media_type=data.get("media_type") or "other",
        image_url=_find_image_url(data),
        video_url=_find_video_url(data),
        page_url=page if page.startswith("https://") else "https://science.nasa.gov/apod/",
    )


def image_candidates(url: str) -> list[tuple[str, int]]:
    """URLs to try in order, each with a read timeout in seconds.

    NASA's server sometimes times out on originals (mostly PNG and GIF) before it has them
    cached, so fall back to its resizing service and finally give the original longer.
    """
    candidates = [(url, 25)]
    if url.startswith(_ORIGINAL_PREFIX):
        resized = url.replace(_ORIGINAL_PREFIX, _RESIZED_PREFIX) + "?w=3840&h=3840&fit=clip"
        candidates.append((resized, 25))
    candidates.append((url, 90))
    return candidates


class ApodClient:
    def __init__(self, session: requests.Session | None = None) -> None:
        self._session = session or requests.Session()
        self._session.headers["User-Agent"] = f"APOD-Wallpaper/{__version__}"

    def _get_json(self, url: str, **params):
        try:
            response = self._session.get(url, params=params, timeout=(10, 30))
            if response.status_code == 404:
                raise NotPublished("NASA has no picture for this day.")
            response.raise_for_status()
            return response.json()
        except (requests.ConnectionError, requests.Timeout) as exc:
            raise ApodError("Can't reach NASA. Check your internet connection.") from exc
        except (requests.RequestException, ValueError) as exc:
            raise ApodError("NASA's website is having trouble. Please try again later.") from exc

    def latest(self) -> Apod:
        data = self._get_json(API_URL, per_page=1)
        if not isinstance(data, list) or not data:
            raise ApodError("NASA's website is having trouble. Please try again later.")
        return parse_entry(data[0])

    def get(self, day: date) -> Apod:
        return parse_entry(self._get_json(f"{API_URL}/{day:%y%m%d}"))

    def download(self, url: str, timeout: int, cancelled: Callable[[], bool]) -> bytes:
        try:
            with self._session.get(url, stream=True, timeout=(10, timeout)) as response:
                response.raise_for_status()
                chunks, size = [], 0
                for chunk in response.iter_content(256 * 1024):
                    if cancelled():
                        raise Cancelled
                    size += len(chunk)
                    if size > MAX_DOWNLOAD_BYTES:
                        raise ApodError("This picture is too large to download.")
                    chunks.append(chunk)
                return b"".join(chunks)
        except requests.RequestException as exc:
            raise ApodError("The picture couldn't be downloaded. Please try again.") from exc


def step(get: Callable[[date], Apod], day: date, direction: int, latest: date) -> Apod:
    """Return the entry at `day`, moving on in `direction` past days without one."""
    for _ in range(MAX_GAP_DAYS):
        if not FIRST_DATE <= day <= latest:
            break
        try:
            return get(day)
        except NotPublished:
            if not direction:
                raise
            day += timedelta(days=direction)
    raise NotPublished("There are no more pictures in this direction.")
