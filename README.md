# EdgeDeck

Turn a touch screen into a control panel for your Linux desktop.

![EdgeDeck on a 2560×720 touch screen](docs/screenshot.png)

EdgeDeck was made for the Corsair Xeneon Edge, but it works on any extra screen: a small
touch display, a portable monitor, or a screen you just want to keep stats on. It works
with the screen lying down or standing upright: on an upright screen the panel stacks vertically.

- **System:** CPU, GPU and memory usage with the top 3 processes for each, temperatures, power,
  network speed, disks, liquid cooler (NZXT Kraken and other coolers with a kernel driver) and uptime.
- **Clock and weather:** the time, today's weather and the next 6 days (from [Open-Meteo](https://open-meteo.com), no account needed).
- **Media:** what's playing in any app (Spotify, browsers, VLC…), with play, pause, next and previous.
- **Devices:** swipe the media card sideways to see the batteries of wireless mice, keyboards, headsets,
  gamepads and phones. Bluetooth and most wireless receivers work on their own (UPower). If installed,
  EdgeDeck also uses Solaar (Logitech Bolt devices and headsets), HeadsetControl (wireless gaming headsets
  from Logitech, SteelSeries, Corsair, HyperX…) and KDE Connect (your phone's battery over Wi-Fi). Low batteries turn red, and a badge
  shows on the media page too.
- **App buttons:** tap to open an app, or to bring it to the front if it's already open. Hold to close it.
  A green dot shows which apps are running.
- **Quick actions:** mute the mic, switch audio output, take a screenshot, turn the screens off,
  lock, sleep, restart, shut down, or run your own command. Sleep, restart and shut down need a
  1-second hold, so a stray touch does nothing.

Everything is set up in a settings window. No terminal or config file needed.

> EdgeDeck is a community project. It isn't made by or affiliated with Corsair.

## Install

EdgeDeck runs on Linux today. Windows and macOS versions may come later.

### Linux

Any distribution with Flatpak works: Fedora, Bazzite, Ubuntu, Debian, Linux Mint, Arch, openSUSE and others.
Ubuntu and Debian don't include Flatpak out of the box: install it first with `sudo apt install flatpak`
and add Flathub (`flatpak remote-add --user --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo`).

1. Download `EdgeDeck-<version>-linux-x86_64.flatpak` from the [latest release](https://github.com/Karaborg/edgedeck/releases/latest).
2. Double-click it to install it with your software center (Discover, GNOME Software…).
   Or in a terminal: `flatpak install --user EdgeDeck.flatpak`
3. Start **EdgeDeck** from your app menu.

The first time, the settings window opens: pick your touch screen, add some app buttons, choose
your city, then press **Save**. The panel appears on the touch screen. To change something later,
open EdgeDeck from the app menu again.

### Updates

Open Settings and press **Check for updates**. When a newer version exists, the button turns into
**Update to …**: EdgeDeck downloads it from GitHub, checks it, installs it and restarts itself.

### Requirements

- Linux with Flatpak, on Wayland or X11.
- `python3` on the system. Almost every distribution has it (Fedora, Bazzite, Ubuntu, Arch, openSUSE…).
- **KDE Plasma** gets everything. On other desktops, everything works except bringing an
  already-open app to the front (EdgeDeck starts the app again instead, which brings most apps forward)
  and keeping new windows off the touch screen.
- CPU: AMD and Intel (temperature, clock, per-core load; package power where the system allows reading it).
- GPU: NVIDIA (needs `nvidia-smi`, which comes with the driver), AMD, and Intel (clock, and temperature and
  power where the driver shares them; Intel's busy % needs root, so it isn't shown).

## Settings

| Setting | What it does |
| --- | --- |
| Panel screen | The screen the panel fills: your small touch screen, not the monitor you work on. |
| Orientation | Landscape or portrait (turned left or right). EdgeDeck rotates the screen for you on KDE Plasma; Automatic keeps the system's rotation. |
| App buttons | Any app from your app menu, in the order you like. |
| Quick actions | Up to 8 buttons, each set to Tap or Hold (a 1-second press). Add your own command with a label. |
| Weather | Search your city. °C or °F, 24- or 12-hour clock, and the language for dates. |
| Disks | Which disks to show, with short names (up to 12 letters) and their order. More than 3 show in pages. |
| Devices | Short names, icons and which devices to show; the battery level that counts as low. |
| Card above the quick actions | Media player, devices, or both (swipe to switch). |
| Audio outputs | Short names for the Output button, for example "Headphones". |
| Keep new windows off the touch screen | KDE Plasma: when you tap the panel, new windows would open there. This moves them to your main screen. |
| Start EdgeDeck when I log in | Starts the panel at login. |
| Background | Pick one of your own pictures and drag or zoom it to choose the part that fills the panel. |
| Cards | Card opacity from see-through to solid, optional frosted glass, moving background, accent colours. |

The settings are saved in `~/.var/app/io.github.karaborg.EdgeDeck/config/edgedeck/config.json` and stay
there across restarts and updates. **Export settings…** saves everything, including the background picture,
to one file in your Downloads folder; **Import settings…** loads it again, also on another computer.

## Uninstall

Open Settings and press **Remove EdgeDeck…** at the bottom. It uninstalls the app and deletes everything it
set up: settings, pictures, the start-at-login entry and the KDE helper script.

## How it works

The Flatpak app shows the panel and the settings window. The buttons and stats need things a
sandboxed app can't do: read `/proc` and `/sys`, start and close other apps, change audio
settings and talk to the desktop over D-Bus. So the app starts a small service on your system
(Python, standard library only) with `flatpak-spawn --host`, and stops it when the app quits.
That's why the Flatpak asks for the `org.freedesktop.Flatpak` permission.

The service only listens on `127.0.0.1`. Buttons work only with a secret token that the app creates
each time it starts, so web pages and other programs can't press them. The only network request
EdgeDeck makes is for the weather, to Open-Meteo.

## Build from source

```bash
git clone https://github.com/Karaborg/edgedeck.git
cd edgedeck
flatpak install --user flathub org.gnome.Sdk//51 org.gnome.Platform//51
flatpak-builder --user --install --force-clean build-dir flatpak/io.github.karaborg.EdgeDeck.yml
flatpak run io.github.karaborg.EdgeDeck
```

Without Flatpak, if your system has GTK 4, WebKitGTK 6 and PyGObject: `python3 edgedeck/app.py`.
Add `--debug` for the web inspector (right-click the panel).

Project layout:

```
edgedeck/app.py         GTK app: panel window, settings window, starts the service
edgedeck/server/        the service: stats, apps, quick actions, web pages
  server.py             HTTP API on 127.0.0.1
  stats.py              CPU / GPU / memory / sensors / processes
  apps.py               app buttons from .desktop files
  actions.py            quick actions
  web/                  panel (index.html) and settings (settings.html)
  kwin/                 KDE script that keeps new windows off the touch screen
flatpak/                Flatpak manifest
data/                   desktop file, AppStream metadata (the icon is edgedeck/server/web/icon.svg)
```

## Troubleshooting

- **The panel is on the wrong screen:** open EdgeDeck from the app menu (or click the tray icon) and pick the right one under Panel screen.
- **Something doesn't work:** the service log is at `~/.var/app/io.github.karaborg.EdgeDeck/cache/edgedeck/service.log`.
- **An app button doesn't show as running:** some apps start under a different process name.
  Add `"process": "<name>"` to that app in the config file.

## License

MIT. See [LICENSE](LICENSE).
