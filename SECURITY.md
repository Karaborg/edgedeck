# Security

EdgeDeck runs a small service on your computer, so here is what it does and doesn't do:

- It listens only on `127.0.0.1` (your own machine), never on the network.
- Every action (button presses, saving settings, updates) needs a secret token the app creates
  each time it starts. Web pages and other programs can't press the buttons. Requests with a
  foreign `Host` header are refused, which blocks DNS-rebinding tricks.
- Commands only come from your own settings file.
- To read device batteries it runs local tools only if you have them installed: `solaar show`,
  `headsetcontrol -o json`, and KDE Connect over D-Bus. Nothing is sent anywhere.
- Plugins that sign in to something (AWS, Pi-hole, Calendar links, Servers) keep their keys, passwords and
  links only in their own folder under `~/.var/app/io.github.karaborg.EdgeDeck/config/edgedeck/plugins/`,
  readable only by you, never in exported settings. The Servers plugin runs one read-only script over SSH and
  keeps its own known_hosts file, so `~/.ssh` isn't changed.
- Network access: weather from Open-Meteo, and the update check/download from GitHub releases.
  Updates are verified against the SHA-256 checksum GitHub publishes before they're installed.
- All code is in this repository. Release files are built by GitHub Actions from the tagged commit
  (see `.github/workflows/flatpak.yml`), so you can check exactly what went into them.

## Reporting a problem

Please report security issues privately via **Security → Report a vulnerability** on GitHub,
not in a public issue.
