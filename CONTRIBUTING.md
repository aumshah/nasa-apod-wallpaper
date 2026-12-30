# Contributing

## Run from source

You need Windows and Python 3.11 or later. In PowerShell, from the project folder:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e .[dev]
python -m apod_wallpaper
```

To leave your own wallpaper and start-up settings alone while you work, first run:

```powershell
$env:APOD_WALLPAPER_DRY_RUN = "1"
```

## Check your changes

```powershell
ruff check .
ruff format .
pytest
```

The tests don't use the network or change your desktop.

## Where things are

| File | Purpose |
| --- | --- |
| `api.py` | Reads NASA's APOD feed |
| `storage.py` | Settings, favorites and saved pictures |
| `controller.py` | Decides what to show and when to change the wallpaper |
| `windows.py` | Wallpaper, start-up and other Windows features |
| `layout.py` | Works out where each layout places a picture |
| `ui/theme.py` | Colours, type and spacing used everywhere |
| `ui/controls.py` | Shared buttons, switches and text views |
| `ui/` | The windows themselves |

The older `api.nasa.gov/planetary/apod` API no longer works. The app uses the feed that replaced
it, which needs no key.

## Build the installer

Install [Inno Setup 6](https://jrsoftware.org/isinfo.php), then run:

```powershell
.\packaging\build.ps1 -Iscc "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe"
```

## Publish a release

1. Change `__version__` in `src/apod_wallpaper/__init__.py` and commit it.
2. Tag that commit and push the tag: `git tag v1.0.1`, then `git push origin v1.0.1`.

GitHub Actions then builds the app and publishes the release.
