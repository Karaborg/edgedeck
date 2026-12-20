# Roadmap

Ideas for future versions. Nothing here is promised yet.

## Windows and macOS

Separate builds next to the Linux Flatpak on each release.

## Plugins: a swipeable apps page in the middle panel

**Done in 0.2.0:** the Apps page, sandboxed plugin screens with a backend bridge, plugin settings,
and the Speed test plugin (0.2.2: DNS leak test; 0.3.0: plugin popups, Water reminder, Reminders; 0.4.0: OBS; 0.5.0: AWS; 0.6.0: Steam; 0.7.0: Pi-hole; 0.8.0: Calendar; 0.9.0: Audio; 0.10.0: Servers). See [PLUGINS.md](PLUGINS.md). Next: the plugins below.

Swipe the big middle panel (CPU / GPU / RAM) sideways to an **Apps** page, the same way the media card
swipes to Devices. Each tile on that page is a plugin. Tapping a tile opens the plugin full-panel; a
back gesture returns.

- **Plugin shape:** a folder with a small manifest (name, icon, needed permissions), a web view for the
  panel (HTML/JS, like the rest of EdgeDeck), and an optional host-side Python part for data and actions.
- **Plugin settings** in the Settings window, per plugin.
- **Safety:** plugins only get what their manifest asks for, shown to the user before enabling.
  Destructive actions always need a hold plus a confirmation on the panel.

### First plugin idea: AWS

A live "diagram" view of your AWS account instead of tables, as if drawn in draw.io:

- VPCs and subnets as boxes, EC2 instances inside them, security groups as badges, and arrows for
  what can talk to what (security group rules, load balancers → targets).
- Colour for state (running, stopped, unhealthy) and a small CPU sparkline per instance.
- Hold an instance for actions: start, stop, reboot, terminate (terminate needs an extra confirmation).
- Credentials come from the user's existing AWS setup (`~/.aws` profiles / SSO), never stored in
  EdgeDeck's own config. A read-only IAM policy is recommended; actions are only offered when the
  profile allows them.

### More plugin ideas

Each would be a tile on the Apps page and fill the middle panel when opened.

| Plugin | What it does | How it could work, and what to watch out for |
| --- | --- | --- |
| **YouTube** | Browse, search and play videos; "full screen" fills the whole middle panel. | Open YouTube's own site in a built-in web view with a touch-friendly frame. Sign-in happens once in a normal browser window (Google blocks sign-in inside embedded browsers); the plugin then uses that session. |
| **OBS** | Scenes, start/stop recording and streaming, mic/desktop audio mute, stream health. | OBS has a built-in WebSocket API (Tools → WebSocket Server Settings); the user enters its password once. |
| **Spotify** | A real Spotify screen, not just the current song: home, library, playlists, albums, search, queue, devices. | Playback control already works through MPRIS. The rest uses the Spotify Web API with the user's own sign-in (OAuth); the plugin draws its own touch-friendly Spotify-style UI. |
| **Discord** | Mute, deafen, see who is in your voice channel, and more if possible. | Discord has no open API for controlling the desktop app; its local RPC needs an approved app. To look at: the "Discord Phoenix" project on GitHub (suggested by the maintainer; check how it works and its license first). Fallback: mute/deafen/leave via Discord's keybinds. |
| **Claude / OpenAI chat** | A chat on the panel. | Uses the user's own API key, kept in the system keyring (not in EdgeDeck's config). Typing uses the normal keyboard: tapping the chat box gives the panel keyboard focus, and the card frame glows soft white while it has focus (like the red low-battery glow), so it's clear where the keys go. No on-screen keyboard. |
| **Speed test** | Download, upload and ping, with a history graph. | Runs from the host service against a public speed-test service (e.g. Cloudflare's), no account needed. |
| **DNS leak test** | Shows which DNS servers really answer your lookups (and their provider and country), so you can check that a VPN or your own DNS (e.g. Pi-hole) isn't being bypassed. | Look up a few unique random names under a test domain whose name server records who asked (a public leak-test service with an API, e.g. bash.ws). The resolvers it saw are the ones you use. Flags a leak when they belong to your ISP while a VPN is on, or when they differ from the DNS you set. |

### Done since

- **Finance** (v0.11.0): currencies, Turkish gold, crypto, BIST 100 from Truncgil, Binance and the ECB.
- **Leagues** (v0.11.0): ESPN's public scoreboard data; tables, matches, followed teams, a popup at kick-off.
- **Main view** (v0.11.0): any plugin can be the panel's default middle view.
- **Claude Code**, **Notifications** and **themes** (v0.12.0), with ideas from looking at other dashboard apps.

### Even more plugin ideas

| Plugin | What it does | Notes |
| --- | --- | --- |
| **Pi-hole** | Queries today, % blocked, top blocked domains; "pause blocking 5 min" button. | Pi-hole v6 REST API with the app password, kept in the plugin's own folder. |
| **Steam** | Recently played games as big tiles: tap to launch. Download progress, friends online. | Reads Steam's local files (no account login needed for the library); friends need a Steam Web API key. |
| **Gaming tools** | MangoHud on/off, FPS cap (60/120/144/unlimited), GPU power profile, Game Mode status. | MangoHud reloads its config live; GPU profiles via `nvidia-smi` / sysfs where allowed. |
| **System updates** | Pending updates for the system (rpm-ostree / Bazzite, apt, dnf…) and Flatpaks, with an "update" button. | Asks the user's password through the normal system prompt (polkit), never stores it. |
| **Containers** | Docker / Podman / Distrobox containers: running or not, CPU and memory, start/stop. | Uses the `podman` / `docker` CLI on the host. |
| **Homelab** | Health of your own servers (Raspberry Pi, NAS…): up/down, CPU, temperature, disk. | Ping + an optional small exporter (e.g. node_exporter); no SSH keys stored. |
| **Focus timer** | Pomodoro: 25/5 minute cycles with a ring on the panel and popups. | Uses plugin popups, like Reminders. |
| **Calendar** | Today's and tomorrow's events, with a popup before each one. | Any calendar's ICS link (Google, Outlook, Nextcloud) or KDE's calendar. |
| **Stream chat** | Twitch / YouTube live chat and viewer count next to OBS. | Twitch chat is readable anonymously; YouTube needs an API key. |
| **Soundboard** | Big buttons that play short sounds, optionally into Discord/OBS. | Plays through PipeWire; a virtual output can feed voice apps. |
| **GitHub** | Your PRs, review requests and CI status; a popup when a build fails. | A fine-grained read-only token. |
| **Clipboard history** | The last copied texts and pictures; tap one to copy it again. | Needs care with passwords: skips text copied from password managers. |
| **Network monitor** | Live ping to a few hosts (router, 1.1.1.1, a game server) with a graph and packet loss. | Complements Speed test; no internet service needed for local hosts. |
