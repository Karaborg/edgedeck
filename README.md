<div align="center">

<a href="https://edgedeck.karaborg.com/"><img src="edgedeck/server/web/icon.svg" width="96" height="96" alt="EdgeDeck"></a>

# EdgeDeck

**Turn a touch screen or a spare monitor into a control panel for your Linux desktop.**

<a href="https://edgedeck.karaborg.com/demo/"><img src="docs/images/button-demo.svg" height="44" alt="Try the live demo"></a>&nbsp; <a href="https://github.com/Karaborg/edgedeck/releases/latest"><img src="docs/images/button-download.svg" height="44" alt="Download for Linux"></a>

[Website](https://edgedeck.karaborg.com/) · [Plugins](https://edgedeck.karaborg.com/plugins/) · [Security](https://edgedeck.karaborg.com/security/) · [Install](#install) · [Türkçe](https://edgedeck.karaborg.com/tr/) · [Deutsch](https://edgedeck.karaborg.com/de/) · [Français](https://edgedeck.karaborg.com/fr/) · [Español](https://edgedeck.karaborg.com/es/) · [Русский](https://edgedeck.karaborg.com/ru/)

<a href="https://edgedeck.karaborg.com/demo/"><img src="docs/images/demo.webp" alt="EdgeDeck in action: the panel, the Apps page, Finance, Leagues, Macros, OBS, Spotify with lyrics, Cooling, Lighting, YouTube with comments, a popup and the themes"></a>

<sub>The live demo is the real panel with sample data, in your browser. Nothing to install.</sub>

</div>

EdgeDeck was made for the Corsair Xeneon Edge, but it works on any extra screen: a small touch
display, a portable monitor, or an ordinary second monitor you want to keep stats on. The layout follows
the screen's shape:

- **Wide strips** (Xeneon Edge, 32:9): three columns, as above; the middle one is 16:9, so a video fills it.
- **Ultrawide monitors** (21:9): the same three columns, taller.
- **Usual monitors** (16:9, 16:10, 4:3, 5:4): clock and the system monitor on top; media under the clock, buttons under the system monitor.
- **Upright monitors:** clock, media and buttons on top, the system monitor below with CPU, GPU and memory stacked.
- **Very tall strips** (an upright Xeneon Edge): everything in one column.

> EdgeDeck is a community project. It isn't made by or affiliated with Corsair.

| | |
| --- | --- |
| ![Apps page with favourite plugins first](docs/images/apps.webp) | [![Finance plugin](docs/images/plugins/finance.webp)](https://edgedeck.karaborg.com/plugins/#finance) |
| **Apps page:** your plugins, favourites first, in your own order | **Finance:** currencies, gold, crypto and stocks |
| [![Leagues plugin](docs/images/plugins/leagues.webp)](https://edgedeck.karaborg.com/plugins/#leagues) | [![Claude Code plugin](docs/images/plugins/claude.webp)](https://edgedeck.karaborg.com/plugins/#claude) |
| **Leagues:** tables, live scores and your teams | **Claude Code:** sessions, usage limits and permission requests |
| [![Macros plugin](docs/images/plugins/macros.webp)](https://edgedeck.karaborg.com/plugins/#macros) | [![OBS plugin laid out like OBS Studio](docs/images/plugins/obs.webp)](https://edgedeck.karaborg.com/plugins/#obs) |
| **Macros:** Stream Deck style buttons for shortcuts, text, apps and commands | **OBS:** laid out like OBS Studio: scenes, sources, mixer and controls |
| [![Spotify plugin with lyrics beside the player](docs/images/plugins/spotify.webp)](https://edgedeck.karaborg.com/plugins/#spotify) | [![YouTube on the panel with the video's comments](docs/images/plugins/youtube.webp)](https://edgedeck.karaborg.com/plugins/#youtube) |
| **Spotify:** your library, with the song's lyrics beside the player | **YouTube:** the real site on the panel, the video's comments beside it |
| [![Lighting plugin](docs/images/plugins/lighting.webp)](https://edgedeck.karaborg.com/plugins/#lighting) | [![Steam plugin](docs/images/plugins/steam.webp)](https://edgedeck.karaborg.com/plugins/#steam) |
| **Lighting:** your RGB devices as shapes, effects, colours and profiles | **Steam:** your games as big covers, most recent first |

All screenshots use sample data. Every plugin, with pictures and how to set it up:
**[Plugin guide](docs/PLUGIN-GUIDE.md)**. Every setting explained: **[Settings guide](docs/SETTINGS.md)**.

## What's on the panel

- **Clock and weather:** the time, today's weather and a forecast row you can swipe through for up to
  15 days ahead. From [Open-Meteo](https://open-meteo.com), no account needed.
- **System monitor:** CPU, GPU and memory with the top processes for each, temperatures, power, clock
  speeds, per-core load, network speed, disks, a liquid cooler and uptime.
- **Media:** what's playing in any app (Spotify, browsers, VLC…) with cover art, a progress bar,
  play/pause, next and previous, and a volume slider on the right edge.
- **Devices:** swipe the media card sideways for the batteries of wireless mice, keyboards, headsets,
  gamepads and phones. A popup tells you when one runs low.
- **App buttons:** up to 8 apps. Tap to open one, bring it to the front, or (when it's already in front)
  minimize it; hold to close it.
- **Quick actions:** mute the mic, switch the audio output, screenshot, screens off, lock, play/pause,
  sleep, restart, shut down, restart to Windows once (dual boot), your own command, or any button from the
  Macros plugin. Each one is Tap or Hold, so a stray touch does nothing.
- **Apps page:** swipe the middle panel sideways for the plugins. Star the ones you use most to keep
  them first, and hold a tile to move it, like on a phone. Pin an open plugin to keep it on the panel
  instead of going back to the main view.
- **Main view:** the middle of the panel shows the system monitor by default. Pick any plugin instead
  (Macros, Steam, Finance…): hold a tile on the Apps page and tap **Make main view**, or choose it in Settings.
- **Websites on the panel:** YouTube, Kick, Discord, claude.ai and the game trackers open over the middle of
  the panel. Swipe one up (or tap **⌃ Apps**) for a quick look at your apps while it keeps playing; it comes
  back down by itself. Full screen fills the middle with the video.
- **Popups:** low batteries, reminders, calendar events, your desktop notifications and Claude's
  permission questions slide down from the top like a phone notification, with buttons to answer them.
  Swipe one up to close it. A short, soft chime plays with each (or your own sound, or none).
- **Beside the player:** the song's lyrics in time with the music, the comments of the YouTube video you're
  watching on the panel, or a Kick stream's live chat, on a page that comes and goes by itself.

### Plugins

| Plugin | What it does |
| --- | --- |
| **[Audio](https://edgedeck.karaborg.com/plugins/#audio)** | Every output, microphone and app with its own volume and mute; tap a device to use it, pick the output each app plays on. |
| **[AWS](https://edgedeck.karaborg.com/plugins/#aws)** | A live diagram of your VPCs, subnets and EC2 instances, and who can reach whom. Read-only by default. |
| **[Calendar](https://edgedeck.karaborg.com/plugins/#calendar)** | Google, Outlook, iCloud or any iCal link: the month, upcoming events beside the clock, a popup before each. |
| **[Claude Code](https://edgedeck.karaborg.com/plugins/#claude)** | Your sessions and usage limits, permission requests you answer with a tap, and claude.ai/code on the panel. |
| **[Cooling](https://edgedeck.karaborg.com/plugins/#cooling)** | CPU, coolant, RAM and drive temperatures, pump and fan speeds; Silent to Performance curves, and a CPU + GPU dial or your own picture, GIF or short video on the pump screen of an AIO cooler like NZXT Kraken, with a preview (with liquidctl). |
| **[Discord](https://edgedeck.karaborg.com/plugins/#discord)** | Discord's own web app over the panel: servers, channels, chats and DMs; starts the Discord app in the background for voice. |
| **[DNS leak test](https://edgedeck.karaborg.com/plugins/#dnsleak)** | Which DNS servers really answer your lookups, for checking a VPN or Pi-hole. |
| **[Finance](https://edgedeck.karaborg.com/plugins/#finance)** | Currencies, gold, crypto and Borsa Istanbul with how they moved. No account needed. |
| **[Game stats](https://edgedeck.karaborg.com/plugins/#gamestats)** | Blitz or Tracker.gg over the panel: match history, ranks and stats for Valorant, League, CS2 and more. |
| **[Kick](https://edgedeck.karaborg.com/plugins/#kick)** | Kick's own site over the panel: live streams, followed channels, and the live chat beside the player. |
| **[Leagues](https://edgedeck.karaborg.com/plugins/#leagues)** | Football, NBA, NFL and NHL tables, this week's matches with live scores, your teams' next and last games. |
| **[Lighting](https://edgedeck.karaborg.com/plugins/#lighting)** | RGB on your motherboard, RAM, cooler and more (ASUS Aura, Corsair, NZXT, MSI, ...): colours, effects and profiles, through OpenRGB. |
| **[Macros](https://edgedeck.karaborg.com/plugins/#macros)** | Stream Deck style buttons: shortcuts, typed text, apps, links, commands, media keys and EdgeDeck actions, in the order you set. Nice as the main view, and any button can be a quick action. |
| **[Notifications](https://edgedeck.karaborg.com/plugins/#notifications)** | Your desktop notifications as popups on the panel, and a list of recent ones. |
| **[OBS](https://edgedeck.karaborg.com/plugins/#obs)** | Laid out like OBS Studio: a live preview, scenes, sources you can show or hide, an audio mixer with faders, and Start Streaming, Start Recording (with pause) and the virtual camera. |
| **[Pi-hole](https://edgedeck.karaborg.com/plugins/#pihole)** | Today's queries and blocking, top blocked domains and devices, clear the logs. |
| **[Reminders](https://edgedeck.karaborg.com/plugins/#reminders)** | Your own popups after a countdown or at a time: once, or every day, week, month or year, with an optional warning before. |
| **[Servers](https://edgedeck.karaborg.com/plugins/#servers)** | CPU, memory, temperature and disk of your Raspberry Pi or home server, over SSH or node_exporter. |
| **[Speed test](https://edgedeck.karaborg.com/plugins/#speedtest)** | Ping, download and upload with ratings and a history. |
| **[Spotify](https://edgedeck.karaborg.com/plugins/#spotify)** | Playlists, followed podcasts, albums, liked songs, search, the queue and devices, with your own free Spotify app; starts Spotify in the background when nothing is open. |
| **[Steam](https://edgedeck.karaborg.com/plugins/#steam)** | Your games as big covers, most recent first, with search. Tap one to play. |
| **[Water reminder](https://edgedeck.karaborg.com/plugins/#water)** | A gentle popup to drink some water every couple of hours, and a glass counter. |
| **[YouTube](https://edgedeck.karaborg.com/plugins/#youtube)** | YouTube's own site over the panel, signed in with your Google account if you like. |

Writing your own plugin: [docs/PLUGINS.md](docs/PLUGINS.md).

### Themes

Seven themes colour the panel, its plugins and the moving background: Aurora, Midnight, Ember, Forest,
Sakura, Neon and Mono (Settings → Theme). You can also use your own picture as the background.

How much of the theme's colour the cards carry is up to you (none, subtle or strong), and a faint dot
pattern on the cards, which moves as you swipe, can be switched off.

| | |
| --- | --- |
| ![Midnight theme](docs/images/themes/midnight.webp) | ![Ember theme](docs/images/themes/ember.webp) |
| Midnight | Ember |
| ![Forest theme](docs/images/themes/forest.webp) | ![Sakura theme](docs/images/themes/sakura.webp) |
| Forest | Sakura |
| ![Neon theme](docs/images/themes/neon.webp) | ![Mono theme](docs/images/themes/mono.webp) |
| Neon | Mono |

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
**Update to …**. EdgeDeck downloads it from this project's GitHub releases, checks its SHA-256 checksum
(a release without one isn't installed), installs it and restarts itself. Your settings stay.

### Requirements

- Linux with Flatpak, on Wayland or X11.
- `python3` 3.8 or newer on the system (outside Flatpak), for the background service. Ubuntu, Debian, Mint,
  Fedora, openSUSE and Bazzite have it out of the box; on Arch install `python`. If it's missing, EdgeDeck
  says so and shows the command to install it.
- **KDE Plasma** gets everything. On other desktops everything works except: bringing an already-open
  app to the front (EdgeDeck starts the app again instead, which brings most apps forward), hiding
  the panel from the taskbar, keeping new windows off the panel screen, and rotating the screen.
  The tray icon needs a desktop with a system tray (on GNOME, the AppIndicator extension).
- **CPU:** AMD and Intel: temperature, clock, per-core load, and package power where the system allows reading it.
- **GPU:** NVIDIA (read straight from the driver; `nvidia-smi` is used if that isn't possible) and AMD: usage, VRAM, temperature,
  power, clock and top processes (NVIDIA). Intel: clock, plus temperature and power where the driver
  shares them. Intel's busy % needs root, so it isn't shown.
- **Device batteries:** Bluetooth devices and most wireless receivers work on their own (UPower).
  For more, install any of these and EdgeDeck uses them by itself:
  - [Solaar](https://github.com/pwr-Solaar/Solaar): Logitech Bolt keyboards and mice, Logitech headsets.
  - [HeadsetControl](https://github.com/Sapd/HeadsetControl): wireless gaming headsets (Logitech, SteelSeries, Corsair, HyperX, Roccat…).
  - [KDE Connect](https://kdeconnect.kde.org): your phone's or tablet's battery over Wi-Fi.
- **Notifications plugin:** PyGObject (`python3-gobject`) on the system, which most desktops have.

#### Extra programs some plugins use

EdgeDeck itself needs nothing more. These plugins work with free programs you install yourself; each one
says on its screen what's missing:

| Plugin | Needs | Install (Bazzite / Fedora / Ubuntu, Debian / Arch) |
| --- | --- | --- |
| **Lighting** | [OpenRGB](https://openrgb.org) with its SDK server on, and its udev rules (and `i2c` access for RAM) | Flathub `org.openrgb.OpenRGB` or `ujust openrgb install` on Bazzite; the rules come with the `openrgb` / `openrgb-udev-rules` package, or from OpenRGB's site |
| **Cooling** (speeds, pump screen) | [liquidctl](https://github.com/liquidctl/liquidctl) and its udev rules (`71-liquidctl.rules`), so it works without root. Reading temperatures and speeds needs nothing. | `brew install liquidctl` / `sudo dnf install liquidctl` / `sudo apt install liquidctl` / `sudo pacman -S liquidctl`; Homebrew puts the rules in `$(brew --prefix liquidctl)/lib/udev/rules.d/`: copy them to `/etc/udev/rules.d/` and run `sudo udevadm control --reload && sudo udevadm trigger` |
| **Spotify** | Your own free app on [developer.spotify.com](https://developer.spotify.com/dashboard); Spotify Premium for playback control | Nothing to install |
| **OBS** | OBS Studio with its WebSocket server on (Tools → WebSocket Server Settings) | Flathub `com.obsproject.Studio` |
| **Steam** | Steam | Flathub `com.valvesoftware.Steam` or your distro's package |
| **Servers** | SSH access, or `node_exporter` on the server | On the server |
| **Cooling** (a video on the pump screen) | `ffmpeg`, to turn it into a GIF | Most systems have it; else your distro's `ffmpeg` package |
| **Macros** (keys and text) | Write access to `/dev/uinput` (most desktops give it to you), and `wl-clipboard` for typing text on Wayland | `wl-clipboard` from your distro; Bazzite and Fedora KDE have it |
| **Popup sound** | `pw-play` or `paplay` (PipeWire / PulseAudio), which desktops have | Already there |

If a device is missing in Lighting, check that no empty `60-openrgb.rules` file in `/etc/udev/rules.d/`
is hiding the system's OpenRGB rules (an empty file there switches them off).

### Tested on

- **Every change:** the background service starts and answers on the Pythons of Ubuntu 20.04 and 24.04,
  Debian 12, Fedora, Arch Linux and openSUSE Tumbleweed (GitHub Actions, see
  [`.github/workflows/check.yml`](.github/workflows/check.yml)).
- **By hand:** Bazzite (Fedora based) with KDE Plasma 6 on Wayland, an NVIDIA GPU and a Xeneon Edge. The other
  screen shapes were checked in a virtual screen at 2560×1080, 1920×1080, 1280×1024, 1080×1920 and 720×2560, among others.
- Not tried by hand yet: GNOME, AMD and Intel GPUs, X11. Reports are very welcome.

## Settings

Everything is set up in the settings window: no terminal or config file needed. The
**[Settings guide](docs/SETTINGS.md)** explains every section with pictures.

Settings are saved in `~/.var/app/io.github.karaborg.EdgeDeck/config/edgedeck/config.json` and stay
there across restarts and updates. **Export settings…** saves everything, including the background
picture, to one file; **Import settings…** loads it again, also on another computer.

## Uninstall

Open Settings and press **Remove EdgeDeck…** at the bottom. After you confirm, it removes everything
EdgeDeck set up (its KDE helper script and settings in `kwinrc`, the start-at-login entry, the update
cache), then uninstalls the app together with its settings and pictures. If you connected the Claude
Code plugin, press its **Disconnect** first so your `~/.claude/settings.json` is put back.

## How it works

The Flatpak app (GTK 4 + WebKitGTK) shows the panel full screen on the chosen screen, and the
settings window. The stats and buttons need things a sandboxed app can't do: read `/proc` and
`/sys`, start and close other apps, change audio settings, and talk to the desktop over D-Bus. So
the app copies a small service (Python, standard library only) to its data folder and starts it
on your system with `flatpak-spawn --host`. The service stops when the app quits, and also stops
by itself if the app disappears. That's why the Flatpak asks for the `org.freedesktop.Flatpak`
permission.

The service only listens on `127.0.0.1`. Every action and every read needs a secret
token that the app creates each time it starts, and requests with a foreign `Host` header are refused, so
web pages and other programs can't press the buttons or read your settings. Plugins run in sandboxed frames and can only reach their own
backend. The [security page](https://edgedeck.karaborg.com/security/) explains it in plain words, and [SECURITY.md](SECURITY.md) lists everything EdgeDeck touches.

## Build from source

```bash
git clone https://github.com/Karaborg/edgedeck.git
cd edgedeck
flatpak install --user flathub org.gnome.Sdk//51 org.gnome.Platform//51 org.flatpak.Builder
flatpak run org.flatpak.Builder --user --install --force-clean build-dir flatpak/io.github.karaborg.EdgeDeck.yml
flatpak run io.github.karaborg.EdgeDeck
```

Without Flatpak, if your system has GTK 4, WebKitGTK 6 and PyGObject: `python3 edgedeck/app.py`.
Add `--debug` for the web inspector (right-click the panel). `EDGEDECK_OPEN=<plugin id>` opens a
plugin when the panel starts.

Releases are built by GitHub Actions ([`.github/workflows/flatpak.yml`](.github/workflows/flatpak.yml)):
every push builds the Flatpak, and a `v*` tag publishes it on the release page.

Project layout:

```
edgedeck/app.py          GTK app: panel and settings windows, starts the service, the claude.ai view
edgedeck/tray.py         tray icon (StatusNotifierItem over D-Bus)
edgedeck/server/         the service, runs on the host
  server.py              HTTP API on 127.0.0.1, config, KDE integration, profile, uninstall
  stats.py               CPU / GPU / memory / sensors / disks / processes
  devices.py             device batteries: UPower, Solaar, HeadsetControl, KDE Connect
  apps.py                app buttons from .desktop files
  actions.py             quick actions, volume, screenshot tools, power
  updater.py             update check and install from GitHub releases
  plugins.py             plugin loader and the bridge to plugin backends
  plugins/               built-in plugins, one folder each
  web/                   panel (index.html, app.js, style.css), settings, themes, plugin SDK
  kwin/                  KDE script: hides the panel from the taskbar, keeps windows off it
website/                 edgedeck.karaborg.com, with the demo below in demo/
tools/demo/              the browser demo (sample answers) and the screenshot tools for the docs
flatpak/                 Flatpak manifest
data/                    desktop file and AppStream metadata (the icon is edgedeck/server/web/icon.svg)
docs/                    guides, screenshots and the roadmap
```

## Troubleshooting

- **The panel is on the wrong screen:** click the tray icon (or open EdgeDeck from the app menu) and pick the right one under Panel screen.
- **The panel is sideways:** pick the other Portrait option under Orientation.
- **A device's battery doesn't show:** see the device sources under Requirements.
- **An app button doesn't show as running:** some apps start under a different process name.
  Add `"process": "<name>"` to that app in the config file.
- **A plugin says it can't reach something:** the plugin guide has what each one needs.
- **Something else doesn't work:** the service log is at `~/.var/app/io.github.karaborg.EdgeDeck/cache/edgedeck/service.log`.
  Please [open an issue](https://github.com/Karaborg/edgedeck/issues) with it.

## Contributing

Issues and pull requests are welcome; see [CONTRIBUTING.md](CONTRIBUTING.md) and the
[code of conduct](CODE_OF_CONDUCT.md). What's still hard to use with a disability is in [ACCESSIBILITY.md](ACCESSIBILITY.md). Plans and plugin ideas are in the [roadmap](docs/ROADMAP.md).

The easiest way to help: try EdgeDeck on your setup and [tell how it went](https://github.com/Karaborg/edgedeck/issues/new?template=setup-report.yml),
especially on GNOME, X11, or with an AMD or Intel graphics card ([open testing issues](https://github.com/Karaborg/edgedeck/labels/needs%20testing)).

## Made with AI

EdgeDeck is built together with an AI: most of its code, tests and documentation were written by
[Claude Code](https://claude.com/claude-code) (Anthropic's coding assistant), steered, tried on real
hardware and reviewed by the maintainer, who decides what goes in. Commits made this way carry a
`Co-Authored-By: Claude` line. Bug reports are just as welcome either way, and everything here is checked by
the same tests and CI as any other code.

## License

MIT. See [LICENSE](LICENSE).
