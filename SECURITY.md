# Security

The short version, in plain words: [edgedeck.karaborg.com/security](https://edgedeck.karaborg.com/security/).

EdgeDeck runs a small service on your computer, so here is what it does and doesn't do:

- It listens only on `127.0.0.1` (your own machine), never on the network.
- Everything the service answers or does under `/api/` needs a secret token the app creates each time it
  starts, so web pages and other accounts on the computer can't press buttons or read your data. The one
  exception is `/api/ping`, which only says that EdgeDeck is there. The token goes to the service through its
  standard input, never on a command line, where other accounts could read it. Pictures (app icons, the
  background, album art, wallpapers) open with a key in their address that is made from the token and opens nothing else.
  Requests with a foreign `Host` header are refused, which blocks DNS-rebinding tricks.
- The panel and the settings page only run their own scripts (a Content-Security-Policy) and can't be put inside
  another page. Plugin screens and web wallpapers run cut off from the panel.
- Commands only come from your own settings file. Importing a settings file leaves out every command in it (app
  buttons, custom quick actions, the screenshot button), shows them to you in full, and keeps them only if you say so.
- Pi-hole's certificate is usually self-signed, so nobody can vouch for it. EdgeDeck remembers it the first time it
  connects and doesn't send the password if the address later shows a different one, until you say you trust it.
  With an `http://` address nothing is encrypted; use that only on a network you trust.
- Only the plugins you add run. Removing one stops it, and can also delete everything it saved.
- Plugin folders are readable only by you. Text a Macros button types goes through the clipboard marked as
  sensitive, so clipboard managers (KDE's Klipper and others) leave it out of their history.
- To read device batteries it runs local tools only if you have them installed: `solaar show`,
  `headsetcontrol -o json`, and KDE Connect over D-Bus. Nothing is sent anywhere.
- Plugins that sign in to something (AWS, Pi-hole, Calendar links, Servers) keep their keys, passwords and
  links only in their own folder under `~/.var/app/io.github.karaborg.EdgeDeck/config/edgedeck/plugins/`,
  readable only by you, never in exported settings. The Servers plugin runs one read-only script over SSH and
  keeps its own known_hosts file, so `~/.ssh` isn't changed.
- Other programs can send events to a plugin that asks for it (`"hooks"` permission) at
  `POST /api/hook/<plugin>`, with a separate key kept in `config/edgedeck/hook.json` (readable only by you).
  That key can only deliver events to such a plugin; it can't press buttons or change settings.
- Claude Code plugin: **Connect** edits `~/.claude/settings.json` (a backup is saved as
  `settings.json.edgedeck-backup`) to add EdgeDeck's hook and status line; **Disconnect** removes them and
  puts your own status line back. A permission request is only answered when you tap Allow or Deny on the
  panel; with no tap, or with EdgeDeck closed, Claude Code asks you as usual. Session snippets (your last
  prompt and Claude's last reply, shortened) stay in the plugin's folder for three days.
- Websites on the panel: the app can show claude.ai/code over the middle of the panel (Claude Code plugin). The
  list of sites is fixed in the app, a plugin can only ask for its own, and links to other sites open in your
  normal browser. A page can't take the view to another site by itself either (a script or redirect is
  stopped), since the panel shows no address bar to tell a look-alike page apart. Websites get no camera,
  microphone, location or notifications. Its sign-in is kept in EdgeDeck's own folder (`~/.var/app/io.github.karaborg.EdgeDeck/data/edgedeck/web`).
- Notifications plugin: it watches desktop notifications over D-Bus (only listening, unless you let it show
  them because nothing else does). Notifications stay in memory only and are never written to disk.
- Network access: weather from Open-Meteo, and the update check/download from GitHub releases.
  Updates come only from this repository's releases and are verified against the SHA-256 checksum GitHub
  publishes before they're installed; a release without a checksum isn't installed.
- All code is in this repository. Release files are built by GitHub Actions from the tagged commit
  (see `.github/workflows/flatpak.yml`), so you can check exactly what went into them.

## Reporting a problem

Please report security issues privately via **Security → Report a vulnerability** on GitHub,
not in a public issue.
