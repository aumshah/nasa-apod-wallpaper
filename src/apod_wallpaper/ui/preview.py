"""A miniature of the desktop, showing how the wallpaper will look."""

from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QRectF, QSize, Qt, QVariantAnimation
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget

from .. import windows
from ..controller import Picture
from ..layout import Layout, place
from . import theme


class Preview(QWidget):
    def __init__(self, layout: Layout) -> None:
        super().__init__()
        self._layout = layout
        self._current: Picture | None = None
        self._old: tuple[Picture | None, Layout] = (None, layout)
        self._fade = 1.0
        self._busy = False
        self._animation = QVariantAnimation(self)
        self._animation.setStartValue(0.0)
        self._animation.setEndValue(1.0)
        self._animation.setEasingCurve(QEasingCurve.Type.InOutQuad)
        self._animation.valueChanged.connect(self._on_fade)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setMinimumSize(420, 260)
        self.setAccessibleName("Desktop preview")

    def set_picture(self, picture: Picture) -> None:
        if self._current and self._current.day == picture.day:
            return
        self._start_fade()
        self._current = picture

    def set_layout(self, layout: Layout) -> None:
        self._start_fade()
        self._layout = layout

    def set_busy(self, busy: bool) -> None:
        self._busy = busy
        self.update()

    def _start_fade(self) -> None:
        self._old = (self._current, self._layout)
        self._animation.stop()
        self._animation.setDuration(450 if windows.animations_enabled() else 1)
        self._animation.start()

    def _on_fade(self, value: float) -> None:
        self._fade = value
        self.update()

    def _screens(self) -> tuple[QSize, list[QRectF]]:
        """The desktop's size in real pixels, and the monitors within it."""
        primary = QGuiApplication.primaryScreen()
        if self._layout is Layout.SPAN:
            ratio = primary.devicePixelRatio()
            area = primary.virtualGeometry()
            size = QSize(round(area.width() * ratio), round(area.height() * ratio))
            monitors = [
                QRectF(
                    (s.geometry().x() - area.x()) / area.width(),
                    (s.geometry().y() - area.y()) / area.height(),
                    s.geometry().width() / area.width(),
                    s.geometry().height() / area.height(),
                )
                for s in QGuiApplication.screens()
            ]
            return size, monitors
        size = primary.size() * primary.devicePixelRatio()
        return size, [QRectF(0, 0, 1, 1)]

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHints(
            QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform
        )
        screen, monitors = self._screens()
        fitted = screen.scaled(self.size() - QSize(4, 4), Qt.AspectRatioMode.KeepAspectRatio)
        frame = QRectF(
            (self.width() - fitted.width()) / 2,
            (self.height() - fitted.height()) / 2,
            fitted.width(),
            fitted.height(),
        )
        clip = QPainterPath()
        clip.addRoundedRect(frame, 12, 12)
        painter.setClipPath(clip)
        painter.fillRect(frame, QColor("black" if self._current else theme.SURFACE))

        if self._fade < 1 and self._old[0]:
            self._draw(painter, frame, screen, *self._old)
        if self._current:
            painter.setOpacity(self._fade)
            if self._fade < 1:
                painter.fillRect(frame, QColor("black"))
            self._draw(painter, frame, screen, self._current, self._layout)
            painter.setOpacity(1)

        if len(monitors) > 1:
            painter.setPen(QPen(QColor(theme.BACKGROUND), 3))
            for m in monitors:
                painter.drawRect(
                    QRectF(
                        frame.x() + m.x() * frame.width(),
                        frame.y() + m.y() * frame.height(),
                        m.width() * frame.width(),
                        m.height() * frame.height(),
                    )
                )
        if self._busy:
            self._draw_badge(painter, frame, "Loading…")
        elif not self._current:
            painter.setPen(QColor(theme.MUTED))
            painter.drawText(frame, Qt.AlignmentFlag.AlignCenter, "No picture yet")
        painter.setClipping(False)
        painter.setPen(QPen(QColor(theme.BORDER), 1.5))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(frame, 12, 12)

    @staticmethod
    def _draw(painter, frame: QRectF, screen: QSize, picture: Picture, layout: Layout) -> None:
        k = frame.width() / screen.width()
        size = (picture.size.width(), picture.size.height())
        for x, y, w, h in place(layout, size, (screen.width(), screen.height())):
            target = QRectF(frame.x() + x * k, frame.y() + y * k, w * k, h * k)
            painter.drawImage(target, picture.image)

    @staticmethod
    def _draw_badge(painter, frame: QRectF, text: str) -> None:
        width = painter.fontMetrics().horizontalAdvance(text) + 28
        badge = QRectF(frame.right() - width - 14, frame.top() + 14, width, 32)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(12, 15, 23, 215))
        painter.drawRoundedRect(badge, 16, 16)
        painter.setPen(QColor(theme.TEXT))
        painter.drawText(badge, Qt.AlignmentFlag.AlignCenter, text)
