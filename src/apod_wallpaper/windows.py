"""Everything that talks to Windows: wallpaper, start-up entry and system preferences."""

from __future__ import annotations

import ctypes
import logging
import os
import subprocess
import sys
import threading
import uuid
import winreg
from ctypes import wintypes
from pathlib import Path

from . import APP_NAME
from .layout import Layout

log = logging.getLogger(__name__)

# Set this while developing to leave the real desktop and start-up settings alone.
DRY_RUN = bool(os.environ.get("APOD_WALLPAPER_DRY_RUN"))

_POSITIONS = {
    Layout.CENTER: 0,
    Layout.TILE: 1,
    Layout.STRETCH: 2,
    Layout.FIT: 3,
    Layout.FILL: 4,
    Layout.SPAN: 5,
}
_lock = threading.Lock()


class _ComObject:
    """Just enough COM to call methods by their position in an interface's method table."""

    CLSID = IID = ""
    CONTEXT = 0x17  # CLSCTX_ALL

    def __enter__(self):
        self._ole = ctypes.OleDLL("ole32")
        self._ole.CoInitializeEx(None, 2)  # Apartment-threaded, as the shell expects.
        self._ptr = ctypes.c_void_p()
        clsid, iid = (ctypes.create_string_buffer(uuid.UUID(i).bytes_le, 16) for i in self._ids())
        try:
            self._ole.CoCreateInstance(clsid, None, self.CONTEXT, iid, ctypes.byref(self._ptr))
        except OSError:
            self._ole.CoUninitialize()
            raise
        return self

    def __exit__(self, *_exc) -> None:
        self._method(2, restype=ctypes.c_ulong)()  # Release
        self._ole.CoUninitialize()

    def _ids(self) -> tuple[str, str]:
        return self.CLSID, self.IID

    def _method(self, index: int, *argtypes, restype=ctypes.HRESULT):
        table = ctypes.cast(self._ptr, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
        function = ctypes.WINFUNCTYPE(restype, ctypes.c_void_p, *argtypes)(table[index])
        return lambda *args: function(self._ptr, *args)


class _DesktopWallpaper(_ComObject):
    """IDesktopWallpaper: controls the layout, and changes the picture without a transition."""

    CLSID = "{C2CF3110-460E-4FC1-B9D0-8A1C0C9CC4BD}"
    IID = "{B92B56A9-8B55-4E14-9A89-0199BBB6F93B}"

    def set_wallpaper(self, path: Path) -> None:
        # A null monitor ID means every monitor.
        self._method(3, wintypes.LPCWSTR, wintypes.LPCWSTR)(None, str(path))

    def position(self) -> int:
        value = ctypes.c_int()
        self._method(11, ctypes.POINTER(ctypes.c_int))(ctypes.byref(value))
        return value.value

    def set_layout(self, layout: Layout) -> None:
        if layout in (Layout.FIT, Layout.CENTER):
            self._method(8, wintypes.COLORREF)(0)  # Black suits space pictures.
        if self.position() != _POSITIONS[layout]:
            self._method(10, ctypes.c_int)(_POSITIONS[layout])


class _ActiveDesktop(_ComObject):
    """IActiveDesktop: old, but the only one of the two that makes Windows fade between pictures."""

    CLSID = "{75048700-EF1F-11D0-9888-006097DEACF9}"
    IID = "{F490EB00-1240-11D1-9888-006097DEACF9}"
    CONTEXT = 0x1  # CLSCTX_INPROC_SERVER
    APPLY = 0x7 | 0x10 | 0x20  # AD_APPLY_ALL | AD_APPLY_FORCE | AD_APPLY_BUFFERED_REFRESH

    def fade_to(self, path: Path) -> None:
        user32 = ctypes.windll.user32
        user32.FindWindowW.restype = wintypes.HWND
        progman = wintypes.HWND(user32.FindWindowW("Progman", None))
        # Has Explorer prepare the desktop window that it animates.
        user32.SendMessageTimeoutW(progman, 0x052C, 0, 0, 0, 500, None)
        self._method(5, wintypes.LPCWSTR, wintypes.DWORD)(str(path), 0)
        self._method(3, wintypes.DWORD)(self.APPLY)


def set_wallpaper(path: Path, layout: Layout) -> None:
    """Use the picture on every monitor. Raises OSError if Windows refuses."""
    if DRY_RUN:
        log.info("Dry run: would set %s (%s)", path, layout.value)
        return
    with _lock:
        with _DesktopWallpaper() as desktop:
            desktop.set_layout(layout)
        if animations_enabled():
            try:
                with _ActiveDesktop() as desktop:
                    desktop.fade_to(path)
                return
            except OSError:
                log.warning("Could not fade to the new wallpaper", exc_info=True)
        with _DesktopWallpaper() as desktop:
            desktop.set_wallpaper(path)


def is_wallpaper(path: Path | None) -> bool:
    """Whether Windows is still using this file, or something else has replaced it."""
    if DRY_RUN:
        return True
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Control Panel\Desktop") as key:
            current = winreg.QueryValueEx(key, "WallPaper")[0]
    except OSError:
        return False
    return path is not None and os.path.normcase(current) == os.path.normcase(path)


# Start with Windows

_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def _startup_command() -> str:
    if getattr(sys, "frozen", False):
        return subprocess.list2cmdline([sys.executable, "--background"])
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    return subprocess.list2cmdline([str(pythonw), "-m", "apod_wallpaper", "--background"])


def starts_with_windows() -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_KEY) as key:
            winreg.QueryValueEx(key, APP_NAME)
            return True
    except OSError:
        return False


def set_start_with_windows(enabled: bool) -> None:
    if DRY_RUN:
        log.info("Dry run: would set start with Windows to %s", enabled)
        return
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, _RUN_KEY) as key:
        if enabled:
            winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, _startup_command())
        else:
            try:
                winreg.DeleteValue(key, APP_NAME)
            except FileNotFoundError:
                pass


# System integration


def animations_enabled() -> bool:
    enabled = wintypes.BOOL(True)
    ctypes.windll.user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(enabled), 0)
    return bool(enabled.value)


def style_title_bar(hwnd: int, colour: str, show_title: bool = True) -> None:
    """Paint the standard title bar in our colour. Windows 10 keeps its plain dark one."""
    red, green, blue = (int(colour[i : i + 2], 16) for i in (1, 3, 5))
    if _set_window_attribute(hwnd, 35, blue << 16 | green << 8 | red) and not show_title:
        # The window shows its own name and icon. The taskbar still uses the title.
        options = (wintypes.DWORD * 2)(3, 3)  # WTNCA_NODRAWCAPTION | WTNCA_NODRAWICON
        ctypes.windll.uxtheme.SetWindowThemeAttribute(wintypes.HWND(hwnd), 1, options, 8)


def round_corners(hwnd: int) -> None:
    """Give a pop-up the small rounded corners of Windows 11's own menus."""
    _set_window_attribute(hwnd, 33, 3)  # DWMWCP_ROUNDSMALL


def _set_window_attribute(hwnd: int, attribute: int, value: int) -> bool:
    data = wintypes.DWORD(value)
    result = ctypes.windll.dwmapi.DwmSetWindowAttribute(
        wintypes.HWND(hwnd), attribute, ctypes.byref(data), 4
    )
    return result == 0


def register_app() -> int:
    """Group taskbar windows under our icon and let the installer see that the app is running."""
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("APODWallpaper.App")
    create_mutex = ctypes.windll.kernel32.CreateMutexW
    create_mutex.restype = wintypes.HANDLE
    return create_mutex(None, False, "APODWallpaper.Running")
