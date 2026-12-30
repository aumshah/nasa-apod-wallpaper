"""Colours, stylesheet and icons shared by every window."""

from __future__ import annotations

from importlib.resources import files

from PySide6.QtCore import QRect, QSize, Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QIcon, QPainter, QPalette, QPixmap

BACKGROUND = "#0c0f17"
SURFACE = "#151a26"
RAISED = "#1f2636"
BORDER = "#2b3447"
TEXT = "#edf0f7"
MUTED = "#9da8bd"
ACCENT = "#7ea6ff"
HEART = "#ff6f91"
OK = "#7bd8a4"
ERROR = "#ff9a8a"

_ASSETS = files("apod_wallpaper") / "assets"
_CHECK = str(_ASSETS / "check.png").replace("\\", "/")

# Glyphs from the icon font that ships with Windows (Segoe Fluent Icons, or MDL2 on Windows 10).
GLYPHS = {
    "back": "\ue76b",
    "forward": "\ue76c",
    "calendar": "\ue787",
    "heart": "\ueb51",
    "heart-full": "\ueb52",
    "settings": "\ue713",
    "save": "\ue74e",
    "globe": "\ue774",
    "play": "\ue768",
    "chevron": "\ue70d",
}

STYLE = f"""
* {{ font-family: "Segoe UI Variable Text", "Segoe UI"; font-size: 14px; color: {TEXT}; }}
QMainWindow, QDialog {{ background: {BACKGROUND}; }}
QToolTip {{ background: {RAISED}; color: {TEXT}; border: 1px solid {BORDER}; padding: 4px; }}

#brand {{ font-size: 15px; font-weight: 600; }}
#title {{ font-family: "Segoe UI Variable Display", "Segoe UI"; font-size: 25px;
          font-weight: 600; }}
#heading {{ font-family: "Segoe UI Variable Display", "Segoe UI"; font-size: 22px;
            font-weight: 600; }}
#date {{ color: {ACCENT}; font-weight: 600; }}
#muted, #credit {{ color: {MUTED}; font-size: 13px; }}
#panel {{ background: {SURFACE}; border-radius: 14px; }}
#explanation {{ background: transparent; border: none; font-size: 15px; }}

QPushButton {{ background: {RAISED}; border: 1px solid {BORDER}; border-radius: 8px;
               padding: 8px 14px; }}
QPushButton:hover {{ background: #2a3348; }}
QPushButton:pressed {{ background: #191f2d; }}
QPushButton:disabled {{ color: #56607a; background: {SURFACE}; border-color: #1f2636; }}
QPushButton:focus {{ border-color: {ACCENT}; }}
QPushButton#primary {{ background: {ACCENT}; color: #0b1020; border-color: {ACCENT};
                       font-weight: 600; }}
QPushButton#primary:hover {{ background: #98b8ff; }}
QPushButton#primary:focus {{ border-color: white; }}
QPushButton#primary:disabled {{ background: {SURFACE}; color: {MUTED}; border-color: {BORDER}; }}
QPushButton#quiet {{ background: transparent; border-color: transparent; }}
QPushButton#quiet:hover {{ background: {RAISED}; }}
QPushButton#quiet:focus {{ border-color: {ACCENT}; }}
QPushButton#layout {{ padding: 7px 12px; }}
QPushButton#layout:checked {{ background: #2b3c66; border-color: {ACCENT}; }}

QCheckBox {{ spacing: 10px; padding: 4px 0; }}
QCheckBox:focus {{ color: {ACCENT}; }}
QCheckBox::indicator {{ width: 18px; height: 18px; border: 1px solid #66728c; border-radius: 5px;
                        background: {SURFACE}; }}
QCheckBox::indicator:hover {{ border-color: {ACCENT}; }}
QCheckBox::indicator:checked {{ background: {ACCENT}; border-color: {ACCENT};
                                image: url("{_CHECK}"); }}

QMenu {{ background: {RAISED}; border: 1px solid {BORDER}; padding: 5px; }}
QMenu::item {{ padding: 7px 22px; border-radius: 5px; }}
QMenu::item:selected {{ background: #2f3a54; }}
QMenu::item:disabled {{ color: {MUTED}; }}
QMenu::separator {{ height: 1px; background: {BORDER}; margin: 5px 8px; }}

QScrollBar:vertical {{ background: transparent; width: 10px; margin: 0; }}
QScrollBar::handle:vertical {{ background: #3a455e; border-radius: 4px; min-height: 30px;
                               margin: 1px; }}
QScrollBar::handle:vertical:hover {{ background: #52607f; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}

QListWidget {{ background: transparent; border: none; outline: none; }}
QListWidget::item {{ padding: 8px; border-radius: 10px; }}
QListWidget::item:hover {{ background: {SURFACE}; }}
QListWidget::item:selected {{ background: {RAISED}; color: {TEXT}; }}

#calendar {{ background: {SURFACE}; border: 1px solid {BORDER}; }}
QCalendarWidget QWidget {{ background: {SURFACE}; alternate-background-color: {SURFACE}; }}
QCalendarWidget QToolButton {{ background: transparent; border-radius: 6px; padding: 6px 10px;
                               font-weight: 600; }}
QCalendarWidget QToolButton:hover {{ background: {RAISED}; }}
QCalendarWidget QToolButton::menu-indicator {{ image: none; }}
QCalendarWidget QSpinBox {{ background: {RAISED}; border: 1px solid {BORDER}; padding: 3px; }}
QCalendarWidget QAbstractItemView {{ background: {SURFACE}; outline: none;
    selection-background-color: {ACCENT}; selection-color: #0b1020; }}
QCalendarWidget QAbstractItemView:disabled {{ color: #465069; }}
"""


def palette() -> QPalette:
    colours = QPalette()
    role = QPalette.ColorRole
    for r, value in {
        role.Window: BACKGROUND,
        role.Base: SURFACE,
        role.AlternateBase: SURFACE,
        role.Button: RAISED,
        role.Text: TEXT,
        role.WindowText: TEXT,
        role.ButtonText: TEXT,
        role.Highlight: ACCENT,
        role.HighlightedText: "#0b1020",
        role.Link: ACCENT,
    }.items():
        colours.setColor(r, QColor(value))
    disabled = QPalette.ColorGroup.Disabled
    for r in (role.Text, role.WindowText, role.ButtonText):
        colours.setColor(disabled, r, QColor("#465069"))
    return colours


def app_icon() -> QIcon:
    return QIcon(str(_ASSETS / "icon.ico"))


def icon(name: str, colour: str = TEXT, size: int = 18) -> QIcon:
    """Render a glyph as an icon, with a dimmed version for disabled buttons."""
    installed = QFontDatabase.families()
    icon_fonts = ("Segoe Fluent Icons", "Segoe MDL2 Assets")
    family = next((f for f in icon_fonts if f in installed), "Segoe UI Symbol")
    result = QIcon()
    for mode, tint in ((QIcon.Mode.Normal, colour), (QIcon.Mode.Disabled, "#56607a")):
        pixmap = QPixmap(QSize(size, size) * 3)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        font = QFont(family)
        font.setPixelSize(size * 3 - 6)
        painter.setFont(font)
        painter.setPen(QColor(tint))
        painter.drawText(
            QRect(0, 0, size * 3, size * 3), Qt.AlignmentFlag.AlignCenter, GLYPHS[name]
        )
        painter.end()
        result.addPixmap(pixmap, mode)
    return result
