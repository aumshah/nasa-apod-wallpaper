<div align="center">

<img src="src/apod_wallpaper/assets/icon.png" width="96" alt="">

# APOD Wallpaper

**A new view of the universe on your Windows desktop, every day.**

[**Download for Windows**](../../releases/latest) · [Report a problem](../../issues)

![The app showing Uranus and its rings next to an explanation of the picture](docs/screenshot.png)

</div>

APOD Wallpaper sets your desktop background to the
[Astronomy Picture of the Day](https://science.nasa.gov/apod/) and tells you the story behind it.
There is no account to create and no API key to find.

## Features

- **Daily pictures:** your wallpaper updates by itself when a new picture is published.
- **A daily introduction:** a notification tells you what today's picture is. Select it to read more.
- **The story behind each one:** read the official explanation, written by professional astronomers.
- **Every day since 1995:** browse with the arrows or pick a date. Your wallpaper only
  changes when you select **Set as wallpaper**, and it fades smoothly.
- **Your choice of layout:** Fill, Fit, Stretch, Center, Tile or Span, previewed before you apply it.
- **Favorites:** keep the pictures you love and return to them in one click.
- **Out of your way:** it runs quietly by the clock, and pictures you've seen work offline.

Some days feature a video. On those days you can watch it from the app, and your wallpaper uses the
most recent still picture.

## Install

1. Download **APOD-Wallpaper-Setup** from the [latest release](../../releases/latest).
2. Open it and follow the steps. You don't need administrator rights.

You need 64-bit Windows 10 (version 1809 or later) or Windows 11. If you'd rather not install
anything, download the **Portable** zip, extract it and open `APOD Wallpaper.exe`.

### Windows says it "protected your PC"

Windows shows this message for new apps that don't have a paid signing certificate. If you
downloaded the app from this page, select **More info**, then **Run anyway**.

You don't have to take that on trust. Every release is built from this source code by GitHub
Actions, and you can check that your download is the same file:

```powershell
# Compare the result with SHA256SUMS.txt in the release
Get-FileHash .\APOD-Wallpaper-Setup-1.2.0.exe

# Or, with the GitHub CLI, verify where it was built
gh attestation verify .\APOD-Wallpaper-Setup-1.2.0.exe --repo aumshah/nasa-apod-wallpaper
```

## Keyboard shortcuts

| Key | Action |
| --- | --- |
| <kbd>←</kbd> / <kbd>→</kbd> | Previous or next day |
| <kbd>Home</kbd> | Today's picture |
| <kbd>W</kbd> | Set the picture as your wallpaper |
| <kbd>F</kbd> | Add to or remove from favorites |
| <kbd>Ctrl</kbd>+<kbd>S</kbd> | Save a copy of the picture |

## Privacy

The app has no tracking, ads or accounts. It connects only to NASA's website, to fetch pictures and
their descriptions. Links and videos open in your browser.

Settings are stored in `%APPDATA%\APOD Wallpaper` and downloaded pictures in
`%LOCALAPPDATA%\APOD Wallpaper`.

## Contributing

Bug reports, ideas and pull requests are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md) to run the
app from source.

## Credits and license

The code is available under the [MIT License](LICENSE).

This is an independent project. It is not affiliated with or endorsed by NASA. APOD is written and
edited by Robert Nemiroff and Jerry Bonnell. **Many of its pictures are copyrighted** by the people
credited in the app, so ask them before using a picture for anything beyond your own desktop.

Picture in the screenshot: NASA, ESA, CSA, STScI.
