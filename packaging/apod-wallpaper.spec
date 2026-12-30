# Build with: pyinstaller packaging/apod-wallpaper.spec --noconfirm
import re
from pathlib import Path

from PyInstaller.utils.win32.versioninfo import (
    FixedFileInfo,
    StringFileInfo,
    StringStruct,
    StringTable,
    VarFileInfo,
    VarStruct,
    VSVersionInfo,
)

ROOT = Path(SPECPATH).parent
PACKAGE = ROOT / "src" / "apod_wallpaper"
VERSION = re.search(r'__version__ = "(.+?)"', (PACKAGE / "__init__.py").read_text())[1]
numbers = tuple(int(n) for n in VERSION.split(".")) + (0,)

version_info = VSVersionInfo(
    ffi=FixedFileInfo(filevers=numbers, prodvers=numbers),
    kids=[
        StringFileInfo(
            [
                StringTable(
                    "040904B0",
                    [
                        StringStruct("CompanyName", "APOD Wallpaper contributors"),
                        StringStruct("FileDescription", "APOD Wallpaper"),
                        StringStruct("FileVersion", VERSION),
                        StringStruct("LegalCopyright", "MIT License"),
                        StringStruct("OriginalFilename", "APOD Wallpaper.exe"),
                        StringStruct("ProductName", "APOD Wallpaper"),
                        StringStruct("ProductVersion", VERSION),
                    ],
                )
            ]
        ),
        VarFileInfo([VarStruct("Translation", [1033, 1200])]),
    ],
)

a = Analysis(
    [str(ROOT / "packaging" / "launcher.py")],
    pathex=[str(ROOT / "src")],
    datas=[(str(PACKAGE / "assets"), "apod_wallpaper/assets"), (str(ROOT / "LICENSE"), ".")],
    excludes=["tkinter", "unittest", "pydoc"],
)

# Leave out large Qt files the app never uses.
UNUSED = ("opengl32sw", "Qt6Pdf", "Qt6Qml", "Qt6Quick", "Qt6VirtualKeyboard", "translations")
a.binaries = [b for b in a.binaries if not any(u in b[0] for u in UNUSED)]
a.datas = [d for d in a.datas if not any(u in d[0] for u in UNUSED)]

exe = EXE(
    PYZ(a.pure),
    a.scripts,
    exclude_binaries=True,
    name="APOD Wallpaper",
    icon=str(PACKAGE / "assets" / "icon.ico"),
    version=version_info,
    console=False,
    upx=False,  # Compressed executables are often mistaken for malware.
)
COLLECT(exe, a.binaries, a.datas, name="APOD Wallpaper", upx=False)
