<p align="center"><img src="assets/pixadock-logo-acik-zemin.png" alt="PixaDock" width="420"></p>

<p align="center"><b>English</b> · <a href="README.tr.md">Türkçe</a></p>

# PixaDock

PixaDock is a floating taskbar for Windows that you can place anywhere on your screen. It brings your shortcuts, now-playing media, weather, clock and quick settings together in one sleek bar, with dark and light themes, scaling, multi-monitor support and an English or Turkish interface.

![The PixaDock bar](assets/screenshots/en/cubuk.png)

## Features

Most bar options are in the right-click menu, the **Bar settings** panel (icons, info areas, behavior) and the **Appearance and settings** panel.

| Area | What it does |
|---|---|
| Bar | Drag it anywhere; snaps to the top or bottom edge and can auto-hide. Drag icons to reorder them. |
| Shortcuts | Add folders, files and apps (from the menu or by drag and drop). A desktop `.lnk` shortcut is linked to its real target, so it keeps working even if you delete the desktop shortcut. |
| Start menu | Search, pinned apps, all apps and a power menu. Resizable from its edges and corners. |
| Quick settings | Turn Wi-Fi and Bluetooth on or off, network name and signal, volume and output device, brightness, Do not disturb. |
| Info | Weather (with city search), clock and calendar, battery, gamepad battery, now playing, AI usage meters. |
| System monitor | CPU and RAM on the bar; click for 60-second graphs of CPU, memory and network speed. |
| Timer | Countdown, Pomodoro and stopwatch. The icon shows the minutes left; a sound plays when time is up. |
| Calculator | A simple built-in calculator: keypad or keyboard, percent, parentheses, click the result to copy it. |
| Screenshot | Click to select an area (copied to the clipboard); right-click to save the whole display as a PNG. |
| Game and full screen | The bar hides while a game or video is full screen; game mode pauses background polling. |
| Animations | Icons grow on hover and bounce on click; can be turned off. |
| Appearance | Dark, light or system theme, accent color, transparency, Acrylic/Mica effect, 70–200% scaling. |
| Displays | Optionally a separate bar on each display; position and snapping are kept per display. |
| Work area | Optional (off by default): reserves a strip at the edge of a snapped bar so maximized windows don't go under it. |
| Language | English and Turkish; a change applies after a restart. |
| Settings transfer | Export your settings to a single `.zip` and import them on another PC. |
| Updates | Checks once a day; the `.exe` version downloads, verifies with SHA-256 and installs. |

## Screenshots

Captured from the app itself with sample data. Fonts and file icons look slightly different on Windows.

| | |
|---|---|
| ![Start menu](assets/screenshots/en/baslat-menusu.png) Start menu | ![Quick settings](assets/screenshots/en/hizli-ayarlar.png) Quick settings |
| ![Weather and calendar](assets/screenshots/en/takvim-ve-hava-durumu.png) Weather and calendar | ![Appearance and settings](assets/screenshots/en/gorunum-paneli.png) Appearance and settings |
| ![Light theme](assets/screenshots/en/acik-tema.png) Light theme | ![Timer, calculator and system monitor](assets/screenshots/en/araclar.png) Timer, calculator and system monitor |

## Promo video

A 40-second tour: the bar, Start menu, quick settings, weather and calendar, and switching theme and language. Click the image to watch.

[![PixaDock promo video](assets/video/promo-poster-en.jpg)](assets/video/pixadock-promo-en.mp4)

## Installation

PixaDock runs on Windows 10 and Windows 11.

1. Download `PixaDock-Setup.exe` and double-click it.
2. If Windows SmartScreen shows "Windows protected your PC", click **More info** → **Run anyway**. This warning is normal because the program is not signed.
3. Choose the setup language, confirm the install folder and click **Install**.
4. Optionally tick "Start with Windows" and "Create a desktop shortcut".
5. Click **Finish**; PixaDock starts right away.

Drag the bar to move it, and use the gear icon to change the theme, language and other settings. If an older version (Taskbar Dock) is installed, setup upgrades it automatically and keeps your settings.

**Uninstall:** Settings → Apps → PixaDock → Uninstall.

**Run from source (optional):** requires Python 3.10 or later. In this folder run:

```
pip install PyQt6
python pixadock.py
```

**Build the installer yourself:** install Python 3.10+ and [Inno Setup 6](https://jrsoftware.org/isdl.php), then run `build.bat`. `PixaDock-Setup.exe` is created in the `installer_output` folder.

Developer notes (module map, tests, translations, releases): [DEVELOPMENT.md](DEVELOPMENT.md).
