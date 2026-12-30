"""The design system: colours, type, spacing and the stylesheet built from them."""

from __future__ import annotations

from functools import cache
from importlib.resources import files

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QIcon, QPalette
from PySide6.QtWidgets import QApplication, QWidget

from .. import windows

BACKGROUND = "#101114"
SURFACE = "#191b20"
RAISED = "#23262c"
RAISED_HOVER = "#2b2f36"
RAISED_PRESSED = "#1e2126"
BORDER = "#30343b"
TEXT = "#f0f0f2"
BODY = "#d9dbe0"
SECONDARY = "#a3a7b0"
MUTED = "#888e99"
DISABLED = "#5c616b"
ACCENT = "#7ea6e8"
ACCENT_HOVER = "#8fb3ec"
ACCENT_PRESSED = "#6f95d3"
ON_ACCENT = "#0e131c"
LINK = "#9dbbe9"
ERROR = "#e79a90"

# Every margin and gap is one of these.
XS, S, M, L, XL, XXL = 4, 8, 12, 16, 24, 32

CONTROL_HEIGHT = 32
RADIUS = 6
IMAGE_RADIUS = 8
ANIMATION_MS = 160

# Qt can't pick the semibold weight of the variable font by number (it falls back to bold), but
# Windows also offers it as a family of its own.
TEXT_FONT = '"Segoe UI Variable Text", "Segoe UI"'
SEMIBOLD = '"Segoe UI Variable Text Semibold", "Segoe UI Semibold"'
DISPLAY = '"Segoe UI Variable Display Semibold", "Segoe UI Semibold"'

_ASSETS = files("apod_wallpaper") / "assets"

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
    "check": "\ue73e",
    "error": "\ue783",
}

STYLE = f"""
* {{ font-family: {TEXT_FONT}; font-size: 13px; color: {TEXT}; }}
QMainWindow, QDialog {{ background: {BACKGROUND}; }}
QToolTip {{ background: {RAISED}; color: {TEXT}; border: 1px solid {BORDER}; padding: 4px 6px;
            font-size: 12px; }}

#brand {{ font-family: {SEMIBOLD}; font-size: 15px; }}
#title {{ font-family: {DISPLAY}; font-size: 22px; }}
#heading {{ font-family: {DISPLAY}; font-size: 20px; }}
#section {{ font-family: {SEMIBOLD}; font-size: 14px; }}
#date, #credit, #secondary {{ color: {SECONDARY}; font-size: 12px; }}
#caption {{ color: {MUTED}; font-size: 12px; }}
#body {{ color: {BODY}; font-size: 14px; }}
#rule {{ background: {BORDER}; border: none; }}
#panel {{ background: {SURFACE}; border-top-left-radius: {IMAGE_RADIUS}px; }}
#explanation {{ background: transparent; border: none; color: {BODY}; font-size: 14px;
                selection-background-color: #3b5278; selection-color: {TEXT}; }}

QMenu, #selectList {{ background: {RAISED}; border: 1px solid {BORDER}; padding: 4px; outline: 0; }}
QMenu::item {{ padding: 6px 24px 6px 12px; border-radius: 4px; }}
QMenu::item:selected {{ background: #30343c; }}
QMenu::item:disabled {{ color: {MUTED}; }}
QMenu::separator {{ height: 1px; background: {BORDER}; margin: 4px 8px; }}
#selectList::item {{ height: 30px; padding-left: 8px; border-radius: 4px; color: {TEXT}; }}
#selectList::item:hover, #selectList::item:selected {{ background: #30343c; }}

QScrollBar:vertical {{ background: transparent; width: 12px; margin: 4px 0; }}
QScrollBar::handle:vertical {{ background: #434852; border-radius: 2px; min-height: 32px;
                               margin: 0 4px; }}
QScrollBar::handle:vertical:hover, QScrollBar::handle:vertical:pressed {{
    background: #656b77; border-radius: 3px; margin: 0 3px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}

QListView#gallery {{ background: transparent; border: none; outline: none; }}

#calendar {{ background: {RAISED}; border: 1px solid {BORDER}; }}
QCalendarWidget QWidget {{ background: {RAISED}; alternate-background-color: {RAISED}; }}
QCalendarWidget QToolButton {{ background: transparent; border-radius: 4px; padding: 6px 8px;
                               font-family: {SEMIBOLD}; }}
QCalendarWidget QToolButton:hover {{ background: #30343c; }}
QCalendarWidget QToolButton:focus {{ border: 1px solid {ACCENT}; }}
QCalendarWidget QToolButton::menu-indicator {{ image: none; }}
QCalendarWidget QSpinBox {{ background: {SURFACE}; border: 1px solid {BORDER}; padding: 3px; }}
QCalendarWidget QAbstractItemView {{ background: {RAISED}; outline: none;
    selection-background-color: {RAISED}; }}
QCalendarWidget QAbstractItemView:disabled {{ color: {DISABLED}; }}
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
        role.HighlightedText: ON_ACCENT,
        role.Link: LINK,
    }.items():
        colours.setColor(r, QColor(value))
    disabled = QPalette.ColorGroup.Disabled
    for r in (role.Text, role.WindowText, role.ButtonText):
        colours.setColor(disabled, r, QColor(DISABLED))
    return colours


def apply(app: QApplication) -> None:
    # Keeps the title bar and file dialogs dark too when Windows is in light mode.
    app.styleHints().setColorScheme(Qt.ColorScheme.Dark)
    app.setStyle("Fusion")
    app.setPalette(palette())
    app.setStyleSheet(STYLE)
    app.setWindowIcon(app_icon())


def match_title_bar(window: QWidget, show_title: bool = True) -> None:
    windows.style_title_bar(int(window.winId()), BACKGROUND, show_title)


def app_icon() -> QIcon:
    return QIcon(str(_ASSETS / "icon.ico"))


@cache
def _icon_family() -> str:
    installed = QFontDatabase.families()
    icon_fonts = ("Segoe Fluent Icons", "Segoe MDL2 Assets")
    return next((f for f in icon_fonts if f in installed), "Segoe UI Symbol")


def icon_font(size: int = 16) -> QFont:
    font = QFont(_icon_family())
    font.setPixelSize(size)
    return font


def duration() -> int:
    """How long a transition lasts, which is no time at all if Windows animations are off."""
    return ANIMATION_MS if windows.animations_enabled() else 0
