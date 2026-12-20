# EdgeDeck

Turn a touch screen into a control panel for your Linux desktop.

![EdgeDeck on a 2560×720 touch screen](docs/screenshot.png)

EdgeDeck was made for the Corsair Xeneon Edge, but it works on any extra screen: a small touch
display, a portable monitor, or a screen you just want to keep stats on. Lying down or standing
upright: on an upright screen the panel stacks vertically.

> EdgeDeck is a community project. It isn't made by or affiliated with Corsair.

| | |
| --- | --- |
| ![Apps page with plugins](docs/screenshots/apps.png) | ![Speed test plugin](docs/screenshots/speedtest.png) |
| **Apps page:** swipe the middle panel to your plugins | **Speed test** with ratings and history |
| ![AWS plugin, sample diagram](docs/screenshots/aws.png) | ![Devices page](docs/screenshots/devices.png) |
| **AWS:** VPCs, subnets, instances and who can reach whom (sample) | **Devices:** swipe the media card for battery levels |

## What's on the panel

- **System:** CPU, GPU and memory usage with the top 3 processes for each, temperatures, power,
  clock speeds, per-core load, network speed, disks, a liquid cooler (NZXT Kraken and other
  coolers with a kernel driver) and uptime.
- **Clock and weather:** the time, today's weather and a forecast row you can swipe through for
  up to 15 days ahead. It slides back to tomorrow after 5 seconds. From
  [Open-Meteo](https://open-meteo.com), no account needed.
- **Media:** what's playing in any app (Spotify, browsers, VLC…) with cover art, a progress bar,
  play/pause, next and previous, plus a slim **volume slider** on the right edge (tap the speaker to mute).
- **Devices:** swipe the media card sideways to see the batteries of wireless mice, keyboards,
  headsets, gamepads and phones. Low batteries turn red, and a popup in the middle of the panel tells you (close it, or jump to the devices).
- **App buttons:** up to 8 apps. Tap to open one, or to bring it to the front if it's already open.
  Hold to close it. A green dot shows which apps are running.
- **Apps page (plugins):** swipe the middle panel sideways to open plugins. The first one is a
  **Speed test** (ping, download, upload, ratings, history) a **DNS leak test** (which DNS servers
  really answer your lookups, e.g. to check a VPN or Pi-hole), a **Water reminder** (a popup every
  couple of hours and a glass counter) **Reminders** (your own popups after
  a countdown or at a time) **OBS** (record, go live, scenes with a live preview, audio mutes; it
  connects by itself when OBS's WebSocket server is on) **Steam** (your games as big covers, most recent first; tap to
  play), **Pi-hole** (today's queries and blocking, top blocked domains and devices, clear logs), **Calendar**
  (Google, Outlook, iCloud or any iCal link; events beside the clock and a popup before each), **Audio**
  (every output, microphone and app with its own volume, default device, move apps between outputs),
  **Servers** (CPU, memory, temperature and disk of your Raspberry Pi or home server, over SSH or node_exporter),
  **Finance** (currencies, gold, crypto and Borsa Istanbul with how they moved; no account needed), **Leagues**
  (tables, this week's matches and live scores, and your teams' next and last games; football, NBA, NFL, NHL),
  **Claude Code** (your sessions, usage limits, permission requests answered with a tap, and claude.ai/code over
  the panel to continue a Remote Control session), **Notifications**
  (your desktop notifications as popups on the panel and a recent list) and **AWS** (a live diagram of your VPCs, subnets,
  EC2 instances and who can reach whom; read-only by default, see [docs/AWS.md](docs/AWS.md)). Writing your own: [docs/PLUGINS.md](docs/PLUGINS.md).
- **Themes:** Aurora, Midnight, Ember, Forest, Sakura, Neon or Mono, for the panel, its plugins and the
  moving background (Settings → Theme).
- **Main view:** the middle of the panel shows the system monitor by default. Pick any plugin instead
  (Steam, Finance, Leagues…) in Settings → Behaviour: it takes the system monitor's place as the first page,
  swipe it sideways for the Apps page, where the system monitor then has its own tile. The panel goes back
  to the main view after a while without touches.
- **Quick actions:** mute the mic, switch the audio output, take a screenshot, turn the screens off,
  lock, play/pause, sleep, restart, shut down, or run your own command. Each one is Tap or Hold
  (a 1-second press, so a stray touch does nothing).

Long lists stay tidy: names are cut with "…", and more than 3 disks or 4 devices show in pages
(tap, or wait, to turn the page). Nearly full disks are always on the first page.

Everything is set up in a settings window. No terminal or config file needed. On KDE Plasma the
panel stays out of the taskbar, and a tray icon next to the clock opens Settings or quits EdgeDeck.

## Install

EdgeDeck runs on Linux today. Windows and macOS versions may come later (see the [roadmap](docs/ROADMAP.md)).

### Linux

Any distribution with Flatpak works: Fedora, Bazzite, Ubuntu, Debian, Linux Mint, Arch, openSUSE and
others. Ubuntu and Debian don't include Flatpak out of the box: install it first.

```bash
sudo apt install flatpak
```

```bash
flatpak remote-add --user --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo
```

1. Download `EdgeDeck-<version>-linux-x86_64.flatpak` from the [latest release](https://github.com/Karaborg/edgedeck/releases/latest).
2. Double-click it to install it with your software center (Discover, GNOME Software…), or run
   `flatpak install --user EdgeDeck-<version>-linux-x86_64.flatpak`.
   The first install also downloads the GNOME runtime from Flathub (a few hundred MB, shared with other apps).
3. Start **EdgeDeck** from your app menu.

The first time, the settings window opens. Pick your panel screen (EdgeDeck guesses the touch screen
for you), add some app buttons, search your city, then press **Save**. The panel appears on that
screen. To change something later, click the tray icon or open EdgeDeck from the app menu again.

### Updates

Open Settings and press **Check for updates**. When a newer version exists, the button turns into
**Update to …**. EdgeDeck downloads it from GitHub, checks its SHA-256 checksum, installs it and
restarts itself. Your settings stay.

### Requirements

- Linux with Flatpak, on Wayland or X11.
- `python3` on the system. Almost every distribution has it.
- **KDE Plasma** gets everything. On other desktops everything works except: bringing an already-open
  app to the front (EdgeDeck starts the app again instead, which brings most apps forward), hiding
  the panel from the taskbar, keeping new windows off the panel screen, and rotating the screen.
  The tray icon needs a desktop with a system tray (on GNOME, the AppIndicator extension).
- **CPU:** AMD and Intel: temperature, clock, per-core load, and package power where the system allows reading it.
- **GPU:** NVIDIA (needs `nvidia-smi`, which comes with the driver) and AMD: usage, VRAM, temperature,
  power, clock and top processes (NVIDIA). Intel: clock, plus temperature and power where the driver
  shares them. Intel's busy % needs root, so it isn't shown.
- **Device batteries:** Bluetooth devices and most wireless receivers work on their own (UPower).
  For more, install any of these and EdgeDeck uses them by itself:
  - [Solaar](https://github.com/pwr-Solaar/Solaar): Logitech Bolt keyboards and mice, Logitech headsets.
  - [HeadsetControl](https://github.com/Sapd/HeadsetControl): wireless gaming headsets (Logitech, SteelSeries, Corsair, HyperX, Roccat…).
  - [KDE Connect](https://kdeconnect.kde.org): your phone's or tablet's battery over Wi-Fi.

## Settings

| Setting | What it does |
| --- | --- |
| Panel screen | The screen the panel fills: your small touch screen, not the monitor you work on. You get a warning if you pick your biggest screen. |
| Orientation | Automatic (keep the system's rotation), landscape, portrait turned left or right, or upside down. On KDE Plasma EdgeDeck rotates the screen for you. |
| App buttons | Up to 8 apps from your app menu, in the order you like. |
| Plugins | Turn plugins on or off; each shows what it needs (internet, apps, accounts) first. |
| Quick actions | Up to 8 buttons, in your order, each Tap or Hold. Add your own command with a label. |
| Weather | Search your city. °C or °F, 24- or 12-hour clock, and the language for dates. |
| Disks | Which disks to show, short names (up to 12 letters), and the order (as listed, or fullest first). |
| Devices | Short names, icons, which devices to show, and the battery level that counts as low. |
| Card above the quick actions | Media player, devices, or both (swipe to switch). |
| Audio outputs | Short names for the Output button, for example "Headphones". |
| Screenshot tool | Automatic, Flameshot, Spectacle, GNOME Screenshot, ksnip (native or Flatpak), or your own command. |
| Keep new windows off the panel screen | KDE Plasma: tapping the panel moves the cursor there, so new windows would open on it. This moves them to your biggest screen. It does nothing if the panel is on your biggest screen. |
| Start EdgeDeck when I log in | Starts the panel at login, in the background. |
| Back to the main view | After this long without a touch (30 s to 5 min, or never), the panel closes plugins and swipes back to the stats and media. |
| Background | Use one of your own pictures. Drag and zoom it in a frame shaped like your panel screen. |
| Cards | Card opacity from see-through to solid, optional frosted glass, moving background, accent colours. |

Settings are saved in `~/.var/app/io.github.karaborg.EdgeDeck/config/edgedeck/config.json` and stay
there across restarts and updates.

**Settings profile:** **Export settings…** saves everything, including the background picture, to one
file in your Downloads folder. **Import settings…** loads it again, also on another computer; press
Save to use it.

## Uninstall

Open Settings and press **Remove EdgeDeck…** at the bottom. After you confirm, it removes everything
EdgeDeck set up (its KDE helper script and settings in `kwinrc`, the start-at-login entry, the update
cache), then uninstalls the app together with its settings and pictures. Export your settings first
if you might want them back.

## How it works

The Flatpak app (GTK 4 + WebKitGTK) shows the panel full screen on the chosen screen, and the
settings window. The stats and buttons need things a sandboxed app can't do: read `/proc` and
`/sys`, start and close other apps, change audio settings, and talk to the desktop over D-Bus. So
the app copies a small service (Python, standard library only) to its data folder and starts it
on your system with `flatpak-spawn --host`. The service stops when the app quits, and also stops
by itself if the app disappears. That's why the Flatpak asks for the `org.freedesktop.Flatpak`
permission.

The service only listens on `127.0.0.1`. Every action needs a secret token that the app creates
each time it starts, and requests with a foreign `Host` header are refused, so web pages and other
programs can't press the buttons. Network use: the weather (Open-Meteo) and the update check and
download (GitHub). See [SECURITY.md](SECURITY.md) for details.

## Build from source

```bash
git clone https://github.com/Karaborg/edgedeck.git
cd edgedeck
flatpak install --user flathub org.gnome.Sdk//51 org.gnome.Platform//51 org.flatpak.Builder
flatpak run org.flatpak.Builder --user --install --force-clean build-dir flatpak/io.github.karaborg.EdgeDeck.yml
flatpak run io.github.karaborg.EdgeDeck
```

Without Flatpak, if your system has GTK 4, WebKitGTK 6 and PyGObject: `python3 edgedeck/app.py`.
Add `--debug` for the web inspector (right-click the panel).

Releases are built by GitHub Actions ([`.github/workflows/flatpak.yml`](.github/workflows/flatpak.yml)):
every push builds the Flatpak, and a `v*` tag publishes it on the release page.

Project layout:

```
edgedeck/app.py          GTK app: panel and settings windows, starts the service
edgedeck/tray.py         tray icon (StatusNotifierItem over D-Bus)
edgedeck/server/         the service, runs on the host
  server.py              HTTP API on 127.0.0.1, config, KDE integration, profile, uninstall
  stats.py               CPU / GPU / memory / sensors / disks / processes
  devices.py             device batteries: UPower, Solaar, HeadsetControl, KDE Connect
  apps.py                app buttons from .desktop files
  actions.py             quick actions, volume, screenshot tools
  updater.py             update check and install from GitHub releases
  plugins.py             plugin loader and the bridge to plugin backends
  plugins/               built-in plugins (speedtest/)
  web/                   panel (index.html, app.js, style.css), settings (settings.*), plugin SDK
  kwin/                  KDE script: hides the panel from the taskbar, keeps windows off it
flatpak/                 Flatpak manifest
data/                    desktop file and AppStream metadata (the icon is edgedeck/server/web/icon.svg)
docs/                    screenshot and roadmap
```

## Troubleshooting

- **The panel is on the wrong screen:** click the tray icon (or open EdgeDeck from the app menu) and pick the right one under Panel screen.
- **The panel is sideways:** pick the other Portrait option under Orientation.
- **A device's battery doesn't show:** see the device sources under Requirements.
- **An app button doesn't show as running:** some apps start under a different process name.
  Add `"process": "<name>"` to that app in the config file.
- **Something else doesn't work:** the service log is at `~/.var/app/io.github.karaborg.EdgeDeck/cache/edgedeck/service.log`.
  Please [open an issue](https://github.com/Karaborg/edgedeck/issues) with it.

## Contributing

Issues and pull requests are welcome; see [CONTRIBUTING.md](CONTRIBUTING.md). Plans and plugin ideas are in the [roadmap](docs/ROADMAP.md).

## License

MIT. See [LICENSE](LICENSE).
