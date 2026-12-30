"""The controls every window is built from."""

from __future__ import annotations

from PySide6.QtCore import (
    QAbstractAnimation,
    QEasingCurve,
    QEvent,
    QPointF,
    QPropertyAnimation,
    QRectF,
    QSize,
    Qt,
    QVariantAnimation,
)
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListView,
    QPushButton,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from .. import windows
from . import theme

ICON_SIZE = 16
CLEAR = "#00000000"

# Fill, fill when hovered, fill when pressed, border, text
KINDS = {
    "primary": (theme.ACCENT, theme.ACCENT_HOVER, theme.ACCENT_PRESSED, CLEAR, theme.ON_ACCENT),
    "secondary": (
        theme.RAISED,
        theme.RAISED_HOVER,
        theme.RAISED_PRESSED,
        theme.BORDER,
        theme.TEXT,
    ),
    "quiet": (CLEAR, "#14ffffff", "#0affffff", CLEAR, theme.TEXT),
}


def label(text: str, name: str = "", wrap: bool = True) -> QLabel:
    widget = QLabel(text)
    widget.setObjectName(name)
    widget.setWordWrap(wrap)
    return widget


def rule() -> QFrame:
    line = QFrame()
    line.setObjectName("rule")
    line.setFixedHeight(1)
    return line


def mix(a: QColor, b: QColor, amount: float) -> QColor:
    """Blend two colours. A clear colour fades rather than passing through black."""
    if a.alpha() == 0:
        a = QColor(b.red(), b.green(), b.blue(), 0)
    parts = zip(a.getRgbF(), b.getRgbF(), strict=True)
    return QColor.fromRgbF(*(x + (y - x) * amount for x, y in parts))


class Transition(QVariantAnimation):
    """A short 0-to-1 animation that can turn around midway."""

    def __init__(self, widget: QWidget) -> None:
        super().__init__(widget)
        self.setStartValue(0.0)
        self.setEndValue(1.0)
        self.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.valueChanged.connect(lambda _value: widget.update())
        self.amount = 0.0
        self.valueChanged.connect(self._store)

    def _store(self, value: float) -> None:
        self.amount = value

    def go(self, forward: bool) -> None:
        running = self.state() == QAbstractAnimation.State.Running
        if not running and self.amount == float(forward):
            return
        way = QAbstractAnimation.Direction
        self.setDirection(way.Forward if forward else way.Backward)
        if (length := theme.duration()) and self.parent().isVisible():
            self.setDuration(length)
            if not running:
                self.start()
        else:
            self.stop()
            self.amount = float(forward)
            self.parent().update()


class _Surface:
    """Hover transitions and keyboard focus rings, for controls that paint themselves."""

    kind = "secondary"

    def _prepare(self) -> None:
        self._hover = Transition(self)
        self._ring = False
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)

    def event(self, event) -> bool:
        if event.type() in (QEvent.Type.HoverEnter, QEvent.Type.HoverLeave):
            self._hover.go(event.type() == QEvent.Type.HoverEnter)
        elif event.type() == QEvent.Type.EnabledChange and not self.isEnabled():
            self._hover.go(False)
        elif event.type() == QEvent.Type.FocusIn:
            # As elsewhere in Windows, clicking a control doesn't outline it.
            reason = Qt.FocusReason
            self._ring = event.reason() in (
                reason.TabFocusReason,
                reason.BacktabFocusReason,
                reason.ShortcutFocusReason,
            )
        elif event.type() == QEvent.Type.FocusOut:
            self._ring = False
        return super().event(event)

    def _paint_surface(self, painter: QPainter, pressed: bool) -> QColor:
        """Paint the background and return the colour for what goes on top."""
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        fill, hovered, down, border, text = map(QColor, KINDS[self.kind])
        fill = down if pressed else mix(fill, hovered, self._hover.amount)
        if not self.isEnabled():
            text = QColor(theme.DISABLED)
            if self.kind == "primary":
                fill, border, text = map(QColor, (theme.RAISED, theme.BORDER, theme.MUTED))
            elif self.kind == "secondary":
                fill = QColor(theme.SURFACE)
        elif pressed and self.kind != "primary":
            text = QColor(theme.SECONDARY)
        area = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        painter.setPen(QPen(border, 1) if border.alpha() else Qt.PenStyle.NoPen)
        painter.setBrush(fill)
        painter.drawRoundedRect(area, theme.RADIUS, theme.RADIUS)
        if self._ring:
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(theme.TEXT), 2))
            painter.drawRoundedRect(area.adjusted(0.5, 0.5, -0.5, -0.5), theme.RADIUS, theme.RADIUS)
        return text


class Button(_Surface, QPushButton):
    def __init__(self, text: str = "", icon: str = "", tip: str = "", kind: str = "secondary"):
        super().__init__(text)
        self.kind = kind
        self._glyph = icon
        self._tint = ""
        self._prepare()
        self.setFixedHeight(theme.CONTROL_HEIGHT)
        self.setToolTip(tip)
        self.setAccessibleName(text or tip)

    def set_glyph(self, name: str, tint: str = "") -> None:
        self._glyph, self._tint = name, tint
        self.update()

    def reserve(self, *texts: str) -> None:
        """Stay wide enough for any of these, so that changing the text moves nothing."""
        self.ensurePolished()
        widest = max(map(self.fontMetrics().horizontalAdvance, texts))
        icon = ICON_SIZE + theme.S if self._glyph else 0
        self.setFixedWidth(widest + icon + 2 * theme.M + 2)

    def _text_width(self) -> int:
        return self.fontMetrics().horizontalAdvance(self.text())

    def sizeHint(self) -> QSize:
        if not self.text():
            return QSize(theme.CONTROL_HEIGHT, theme.CONTROL_HEIGHT)
        icon = ICON_SIZE + theme.S if self._glyph else 0
        return QSize(self._text_width() + icon + 2 * theme.M + 2, theme.CONTROL_HEIGHT)

    def minimumSizeHint(self) -> QSize:
        """In a tight spot the icon goes first, so that the text always fits."""
        if not self.text():
            return self.sizeHint()
        return QSize(self._text_width() + 2 * theme.S, theme.CONTROL_HEIGHT)

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        colour = self._paint_surface(painter, self.isDown())
        text = self._text_width() if self.text() else 0
        gap = theme.S if text else 0
        with_icon = text + gap + ICON_SIZE
        show_icon = self._glyph and with_icon <= self.width() - 2 * theme.S + 2
        x = (self.width() - (with_icon if show_icon else text)) / 2
        if show_icon:
            painter.setPen(QColor(self._tint) if self._tint and self.isEnabled() else colour)
            painter.setFont(theme.icon_font(ICON_SIZE))
            box = QRectF(round(x), 0, ICON_SIZE, self.height())
            flags = Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextDontClip
            painter.drawText(box, flags, theme.GLYPHS[self._glyph])
            x += ICON_SIZE + gap
        if text:
            painter.setPen(colour)
            painter.setFont(self.font())
            box = QRectF(x, 0, text + 2, self.height() - 1)
            painter.drawText(box, Qt.AlignmentFlag.AlignVCenter, self.text())


class Select(_Surface, QComboBox):
    """A drop-down list."""

    def __init__(self) -> None:
        super().__init__()
        self._prepare()
        self.setFixedHeight(theme.CONTROL_HEIGHT)
        view = QListView()
        view.setObjectName("selectList")
        self.setView(view)
        # Lists the choices under the control, instead of on top of it.
        self.setStyleSheet("QComboBox { combobox-popup: 0; }")

    def sizeHint(self) -> QSize:
        texts = (self.itemText(i) for i in range(self.count()))
        widest = max(map(self.fontMetrics().horizontalAdvance, texts), default=0)
        return QSize(widest + 2 * theme.M + theme.S + ICON_SIZE, theme.CONTROL_HEIGHT)

    minimumSizeHint = sizeHint

    def showPopup(self) -> None:
        windows.round_corners(int(self.view().window().winId()))
        super().showPopup()

    def wheelEvent(self, event) -> None:
        event.ignore()  # Scrolling past shouldn't change the choice.

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setPen(self._paint_surface(painter, self.view().isVisible()))
        painter.setFont(self.font())
        area = QRectF(self.rect()).adjusted(theme.M, 0, -theme.M, -1)
        painter.drawText(area, Qt.AlignmentFlag.AlignVCenter, self.currentText())
        painter.setPen(QColor(theme.SECONDARY))
        painter.setFont(theme.icon_font(10))
        painter.drawText(
            area,
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight,
            theme.GLYPHS["chevron"],
        )


class Switch(_Surface, QCheckBox):
    WIDTH, HEIGHT = 40, 20

    def __init__(self, checked: bool) -> None:
        super().__init__()
        self._prepare()
        self.setChecked(checked)
        self._slide = Transition(self)
        self._slide.go(checked)
        self.toggled.connect(self._slide.go)
        self.setFixedSize(self.WIDTH, self.HEIGHT)

    def hitButton(self, pos) -> bool:
        return self.rect().contains(pos)

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        on = self._slide.amount
        hover = self._hover.amount
        area = QRectF(0.5, 0.5, self.WIDTH - 1, self.HEIGHT - 1)
        round_ = area.height() / 2
        accent = mix(QColor(theme.ACCENT), QColor(theme.ACCENT_HOVER), hover)
        off = mix(QColor(theme.RAISED), QColor(theme.RAISED_HOVER), hover)
        painter.setPen(QPen(mix(QColor(theme.MUTED), accent, on), 1))
        painter.setBrush(mix(off, accent, on))
        painter.drawRoundedRect(area, round_, round_)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(mix(QColor(theme.SECONDARY), QColor(theme.ON_ACCENT), on))
        x = area.left() + round_ + on * (area.width() - 2 * round_)
        size = 6 + hover
        painter.drawEllipse(QPointF(x, area.center().y()), size, size)
        if self._ring:
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(theme.TEXT), 2))
            painter.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 9, 9)


class SettingRow(QWidget):
    """A setting's name and description, with its switch on the right."""

    def __init__(self, title: str, description: str, checked: bool) -> None:
        super().__init__()
        self.switch = Switch(checked)
        self.switch.setAccessibleName(title)
        self.switch.setAccessibleDescription(description)
        words = QVBoxLayout()
        words.setSpacing(2)
        words.addWidget(label(title))
        if description:
            words.addWidget(label(description, "secondary"))
        row = QHBoxLayout(self)
        row.setContentsMargins(0, theme.S, 0, theme.S)
        row.setSpacing(theme.XL)
        row.addLayout(words, 1)
        row.addWidget(self.switch)

    def mouseReleaseEvent(self, event) -> None:
        if self.rect().contains(event.position().toPoint()):
            self.switch.click()


class Reader(QTextBrowser):
    """Scrolling text that fades out at an edge when there is more beyond it."""

    FADE = 24

    def __init__(self) -> None:
        super().__init__()
        self.setOpenLinks(False)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.document().setDocumentMargin(0)
        self._glide = QPropertyAnimation(self.verticalScrollBar(), b"value", self)
        self._glide.setEasingCurve(QEasingCurve.Type.OutCubic)

    def set_text(self, markup: str) -> None:
        self._glide.stop()
        style = (
            f"<style>a {{ color: {theme.LINK}; text-decoration: none; }}"
            f"b, strong {{ font-family: {theme.SEMIBOLD}; font-weight: 400; }}</style>"
        )
        # Qt counts from the font's own line spacing, so this comes to about 1.55.
        self.setHtml(f'{style}<div style="line-height: 117%">{markup}</div>')
        frame = self.document().rootFrame()
        margins = frame.frameFormat()
        margins.setTopMargin(theme.L)
        margins.setBottomMargin(theme.L)
        margins.setLeftMargin(theme.XL)
        margins.setRightMargin(theme.XL)
        frame.setFrameFormat(margins)
        self.verticalScrollBar().setValue(0)

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        painter = QPainter(self.viewport())
        bar = self.verticalScrollBar()
        solid, clear = QColor(theme.SURFACE), QColor(theme.SURFACE)
        clear.setAlpha(0)
        width, height = self.viewport().width(), self.viewport().height()
        for hidden, edge, top in (
            (bar.value() - bar.minimum(), 0, 0),
            (bar.maximum() - bar.value(), height, height - self.FADE),
        ):
            # The fade grows with the distance scrolled, so it never pops in.
            solid.setAlphaF(min(1.0, hidden / self.FADE))
            fade = QLinearGradient(0, edge, 0, self.FADE if edge == 0 else top)
            fade.setColorAt(0, solid)
            fade.setColorAt(1, clear)
            painter.fillRect(0, top, width, self.FADE, fade)

    def scrollContentsBy(self, dx: int, dy: int) -> None:
        super().scrollContentsBy(dx, dy)
        self.viewport().update()  # The fades stay put while the text moves.

    def wheelEvent(self, event) -> None:
        turn = event.angleDelta().y()
        # Touchpads send many small steps, which are smooth already.
        if abs(turn) < 120 or event.modifiers() or not theme.duration():
            if not event.modifiers():  # Ctrl+wheel would change the text size.
                super().wheelEvent(event)
            return
        bar = self.verticalScrollBar()
        running = self._glide.state() == QAbstractAnimation.State.Running
        start = self._glide.endValue() if running else bar.value()
        end = max(bar.minimum(), min(bar.maximum(), start - turn * 72 // 120))
        self._glide.stop()
        self._glide.setDuration(theme.duration())
        self._glide.setStartValue(bar.value())
        self._glide.setEndValue(end)
        self._glide.start()
        event.accept()
