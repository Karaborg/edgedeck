# Roadmap

Ideas for future versions. Nothing here is promised yet.

## Done

| Version | What came |
| --- | --- |
| 0.2 | The Apps page with sandboxed plugins, and the Speed test and DNS leak test plugins |
| 0.3 | Plugin popups, Water reminder, Reminders |
| 0.4 – 0.6 | OBS, AWS (read-only diagram, optional actions), Steam |
| 0.7 – 0.10 | Pi-hole, Calendar (events beside the clock), Audio, Servers |
| 0.11 | Finance, Leagues, a plugin as the panel's main view, Calendar month view |
| 0.12 | Themes, Claude Code (sessions, permission requests, claude.ai/code on the panel), Notifications, favourite plugins and your own order, pinning a plugin |
| 0.13 – 0.14 | Reminders every week, month or year, with a warning before; a much lighter panel (about a third of the GPU and half the CPU) |
| 0.15 | Popups as notifications that slide down from the top and close with a swipe |
| 0.16 | Lighting (OpenRGB), Cooling (sensors, liquidctl curves, a picture or GIF on the Kraken's screen), Spotify, YouTube, Discord and Kick; a popup sound |
| 0.17 | Lyrics, video comments and stream chat beside the player |
| 0.18 – 0.19 | A live CPU + GPU dial and GIFs on the Kraken, previews, a 16:9 middle panel, ✕ to stop music and video |
| 0.20 – 0.21 | A quick look at your apps while a website plays; Lighting keeps your colours and profiles; Wallpaper Engine backgrounds; Game stats (Blitz, Tracker.gg) |
| 0.22 – 0.23 | Macros (Stream Deck style buttons, also as quick actions); a new look with theme-coloured glass cards; plugin screens rebuilt on shared controls; OBS laid out like OBS Studio; any plugin made the main view from the Apps page; a security and speed pass |
| 0.24 | Restart to Windows once (dual boot); shutting down no longer waits for the panel |
| 0.25 | Add and remove plugins in Settings, with search, categories and suggestions; new users start with four |

How plugins work and how to write one: [PLUGINS.md](PLUGINS.md). What each one does: [PLUGIN-GUIDE.md](PLUGIN-GUIDE.md).

## Windows and macOS

Separate builds next to the Linux Flatpak on each release.

## Plugin ideas

Each would be a tile on the Apps page and fill the middle panel when opened.

| Plugin | What it does | How it could work, and what to watch out for |
| --- | --- | --- |
| **Gaming tools** | FPS and frame times (MangoHud), FPS cap, GPU power profile, Game Mode status. | MangoHud reloads its config live; GPU profiles via `nvidia-smi` / sysfs where allowed. |
| **Home Assistant** | Rooms with their lights, scenes and sensors. | Home Assistant's REST/WebSocket API with a long-lived token kept in the plugin's folder. |
| **System updates** | Pending updates for the system (rpm-ostree / Bazzite, apt, dnf…) and Flatpaks, with an "update" button. | Asks the user's password through the normal system prompt (polkit), never stores it. |
| **Containers** | Docker / Podman / Distrobox containers: running or not, CPU and memory, start/stop. | Uses the `podman` / `docker` CLI on the host. |
| **Focus timer** | Pomodoro: 25/5 minute cycles with a ring on the panel and popups. | Uses plugin popups, like Reminders. |
| **Sensor history** | CPU/GPU temperature and load over days, and how long the computer was on. | The service already samples them; keep a small rolling file. |
| **Stream chat** | Twitch / YouTube live chat and viewer count next to OBS. | Twitch chat is readable anonymously; YouTube needs an API key. |
| **Soundboard** | Big buttons that play short sounds, optionally into Discord/OBS. | Plays through PipeWire; a virtual output can feed voice apps. |
| **GitHub** | Your PRs, review requests and CI status; a popup when a build fails. | A fine-grained read-only token. |
| **Clipboard history** | The last copied texts and pictures; tap one to copy it again. | Needs care with passwords: skips text copied from password managers. |
| **Network monitor** | Live ping to a few hosts (router, 1.1.1.1, a game server) with a graph and packet loss. | Complements Speed test; no internet service needed for local hosts. |

## Panel ideas

- **Free layout:** move and resize the cards, and add more pages.
- **Night mode:** after a while without a touch, a dim clock instead of the full panel.
- **Phone or tablet:** open the same panel on another device in your home network, with a pairing code.
