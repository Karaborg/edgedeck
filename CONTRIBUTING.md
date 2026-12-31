# Contributing

Thanks for wanting to help! EdgeDeck is still young and changes quickly, so the most useful things right now
are reports from setups other than mine, bug reports, and plugins.

## Ways to help

- **Try it on your setup and tell me how it went.** It's built and tested on Bazzite with KDE Plasma 6, Wayland
  and an NVIDIA card. GNOME, other desktops, AMD and Intel graphics, X11, other screens: all of these need
  testing. Use the **Works on my setup / doesn't work** issue form, even if everything worked.
- **Report a bug** with the bug form. Say your distro, desktop and graphics card; most problems depend on them.
- **Write a plugin.** A plugin is a folder with an HTML screen and, if it needs one, a small Python backend.
  See [Writing a plugin](docs/PLUGINS.md). Plugins that need an account or the internet say so in their
  `plugin.json`, and their screens should work with a finger (big targets, no hover-only controls).
- **Suggest an idea** with the idea form. [The roadmap](docs/ROADMAP.md) lists what's already planned.
- **Tell me what gets in your way.** [ACCESSIBILITY.md](ACCESSIBILITY.md) lists what's known to be hard to use, and help with it is very welcome.
- **Security problems:** please don't open a public issue. See [SECURITY.md](SECURITY.md).

Everyone taking part follows the [code of conduct](CODE_OF_CONDUCT.md).

## About AI-written code

Much of EdgeDeck is written with Claude Code (see [Made with AI](README.md#made-with-ai)). Pull requests written
with AI help are welcome too: say so in the description, make sure you understand and have tried the change,
and keep the rules below. They go through the same review.

## Before you send a pull request

- Open an issue first for bigger changes, so we can agree on the idea before you spend time on it.
- Fork the repo, make your change on a branch, and open a pull request against `main`.
- Every pull request is reviewed and merged by the maintainer. Nobody else can push to `main` or create
  releases. GitHub Actions don't run on pull requests from new contributors until the maintainer approves them.

## How the code is laid out

| Folder | What's in it |
| --- | --- |
| `edgedeck/app.py` | The Flatpak app: a GTK4 window with a WebKit view, full screen on the chosen display. It starts the host service. |
| `edgedeck/server/` | The service that runs on the host (outside the sandbox) on 127.0.0.1: system stats, actions, settings, plugins. |
| `edgedeck/server/web/` | The panel and settings pages: plain HTML, CSS and JavaScript, no build step. |
| `edgedeck/server/plugins/` | The built-in plugins, one folder each. |
| `flatpak/` | The Flatpak manifest and its launcher script. |
| `tools/demo/` | The browser demo: the real panel with recorded sample answers. |
| `tests/` | A smoke test that starts the service in a throwaway home folder. |

## Rules of thumb

- **The host service uses only the Python standard library**, and must run on Python 3.8, which Ubuntu 20.04
  ships. Optional extras (like PyGObject for Notifications) are loaded only when present.
- **No build step** for the web pages and no npm packages: plain JavaScript that runs in WebKitGTK.
- **Every action needs the token**, and new endpoints that change something go through the same checks as
  the existing ones. Plugins never see the token; they talk to their own backend through the SDK.
- **Passwords and keys** stay in the plugin's own folder with `0600` permissions and never go into exported
  settings.
- **Destructive or power actions need a hold**, not a single tap, because a touch screen gets bumped.
- **Screenshots in the repo use sample data only:** no real names, addresses, devices or locations.

## Testing a change without building the Flatpak

Run the app from your checkout inside the GNOME runtime (quit an installed EdgeDeck first, they share the app id):

```bash
flatpak run --socket=wayland --socket=fallback-x11 --socket=pulseaudio --device=dri --share=network --share=ipc \
  --socket=session-bus --talk-name=org.freedesktop.Flatpak --filesystem=home \
  --env=EDGEDECK_SERVER_SRC=$PWD/edgedeck/server --command=python3 org.gnome.Platform//51 edgedeck/app.py
```

The panel pages are plain HTML/JS in `edgedeck/server/web/`; you can also open them in a browser at the
service's `http://127.0.0.1:<port>/` (read-only without the token).

The same checks the CI runs:

```bash
python3 tests/smoke_service.py
```

```bash
for f in edgedeck/server/web/*.js; do node --check "$f"; done
```

To try your change in the browser demo:

```bash
python3 tools/demo/build.py site && python3 -m http.server -d site
```
