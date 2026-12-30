"""Wallpaper layouts, and where each one puts a picture on the screen."""

from __future__ import annotations

from enum import Enum


class Layout(Enum):
    FILL = "fill"
    FIT = "fit"
    STRETCH = "stretch"
    CENTER = "center"
    TILE = "tile"
    SPAN = "span"

    @property
    def label(self) -> str:
        return self.value.capitalize()

    @property
    def hint(self) -> str:
        return {
            "fill": "Covers the whole screen. Edges may be cropped.",
            "fit": "Shows the entire picture, with black bars if needed.",
            "stretch": "Covers the whole screen. The picture may look distorted.",
            "center": "Shows the picture at its original size.",
            "tile": "Repeats the picture across the screen.",
            "span": "Spreads one picture across all your monitors.",
        }[self.value]


Rect = tuple[float, float, float, float]


def place(layout: Layout, image: tuple[int, int], screen: tuple[int, int]) -> list[Rect]:
    """Return the (x, y, width, height) rectangles at which the picture is drawn."""
    (iw, ih), (sw, sh) = image, screen
    if min(iw, ih, sw, sh) <= 0:
        return []
    if layout is Layout.STRETCH:
        return [(0, 0, sw, sh)]
    if layout is Layout.TILE:
        return [(x, y, iw, ih) for y in range(0, sh, ih) for x in range(0, sw, iw)]
    scale = {
        Layout.FIT: min(sw / iw, sh / ih),
        Layout.CENTER: 1.0,
    }.get(layout, max(sw / iw, sh / ih))
    w, h = iw * scale, ih * scale
    return [((sw - w) / 2, (sh - h) / 2, w, h)]
