"""Draw the app icon and write it as a multi-size .ico (and .png for the README)."""

import struct
from pathlib import Path

from PySide6.QtCore import QBuffer, QIODevice, QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QGuiApplication,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)

ASSETS = Path(__file__).parents[1] / "src" / "apod_wallpaper" / "assets"


def draw(size: int) -> QImage:
    image = QImage(size, size, QImage.Format.Format_ARGB32)
    image.fill(Qt.GlobalColor.transparent)
    p = QPainter(image)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(size / 256, size / 256)

    tile = QPainterPath()
    tile.addRoundedRect(QRectF(8, 8, 240, 240), 56, 56)
    sky = QLinearGradient(0, 0, 256, 256)
    sky.setColorAt(0, QColor("#2a2f7a"))
    sky.setColorAt(1, QColor("#0b1026"))
    p.fillPath(tile, sky)
    p.setClipPath(tile)

    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor("#ffffff"))
    for x, y, r in ((58, 66, 7), (200, 58, 9), (212, 196, 6), (62, 200, 5)):
        p.drawEllipse(QPointF(x, y), r, r)

    ring = QPen(QColor("#ffc27a"), 13)
    ring.setCapStyle(Qt.PenCapStyle.RoundCap)

    def draw_ring(start: int, span: int) -> None:
        p.save()
        p.translate(128, 132)
        p.rotate(-22)
        p.setPen(ring)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawArc(QRectF(-100, -30, 200, 60), start * 16, span * 16)
        p.restore()

    draw_ring(0, 180)
    glow = QRadialGradient(108, 108, 92)
    glow.setColorAt(0, QColor("#a9c6ff"))
    glow.setColorAt(1, QColor("#4f6fe0"))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(glow)
    p.drawEllipse(QPointF(128, 132), 58, 58)
    draw_ring(180, 180)
    p.end()
    return image


def draw_check() -> QImage:
    image = QImage(54, 54, QImage.Format.Format_ARGB32)
    image.fill(Qt.GlobalColor.transparent)
    p = QPainter(image)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    pen = QPen(QColor("#0b1020"), 6)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.drawPolyline([QPointF(13, 28), QPointF(23, 38), QPointF(41, 17)])
    p.end()
    return image


def png(image: QImage) -> bytes:
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer, "PNG")
    return bytes(buffer.data())


def main() -> None:
    app = QGuiApplication([])  # noqa: F841
    sizes = [16, 20, 24, 32, 40, 48, 64, 128, 256]
    images = [png(draw(s)) for s in sizes]
    header = struct.pack("<HHH", 0, 1, len(sizes))
    offset = 6 + 16 * len(sizes)
    entries = b""
    for size, data in zip(sizes, images, strict=True):
        entries += struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(data), offset)
        offset += len(data)
    ASSETS.mkdir(parents=True, exist_ok=True)
    (ASSETS / "icon.ico").write_bytes(header + entries + b"".join(images))
    (ASSETS / "icon.png").write_bytes(images[-1])
    (ASSETS / "check.png").write_bytes(png(draw_check()))


if __name__ == "__main__":
    main()
