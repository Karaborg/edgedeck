#!/usr/bin/env python3
"""EdgeDeck app: shows the panel full screen on the touch screen and the settings window.

Inside Flatpak it copies the host service (server/) to its data folder, which the host can read,
and starts it on the host with flatpak-spawn --host. The service stops when the app quits.
"""
import hashlib
import json
import os
import secrets
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.request

# GTK's Vulkan renderer falls back to software (lavapipe) when the Flatpak has no matching Vulkan
# driver, e.g. NVIDIA, and then draws the panel on the CPU. OpenGL works everywhere and is fast.
os.environ.setdefault("GSK_RENDERER", "gl")

import gi  # noqa: E402
gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("WebKit", "6.0")
from gi.repository import Gdk, Gio, GLib, Gtk, WebKit  # noqa: E402

APP_ID = "io.github.karaborg.EdgeDeck"
HERE = os.path.dirname(os.path.abspath(__file__))
IN_FLATPAK = os.path.exists("/.flatpak-info")


def flatpak_app_id():
    try:
        for line in open("/.flatpak-info"):
            if line.startswith("name="):
                return line.split("=", 1)[1].strip()
    except OSError:
        pass
    return ""
SERVER_SRC = os.environ.get("EDGEDECK_SERVER_SRC") or ("/app/share/edgedeck/server" if IN_FLATPAK else os.path.join(HERE, "server"))
CONFIG = os.path.join(GLib.get_user_config_dir(), "edgedeck", "config.json")
LOG = os.path.join(GLib.get_user_cache_dir(), "edgedeck", "service.log")


def free_port(start=47815):
    for port in range(start, start + 20):
        with socket.socket() as s:
            try:
                s.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    raise SystemExit("No free port for the EdgeDeck service")


def tree_hash(root):
    h = hashlib.sha256()
    for d, dirs, files in sorted(os.walk(root)):
        dirs[:] = sorted(x for x in dirs if x != "__pycache__")
        for name in sorted(files):
            p = os.path.join(d, name)
            h.update(os.path.relpath(p, root).encode())
            with open(p, "rb") as f:
                h.update(f.read())
    return h.hexdigest()


def read_config():
    try:
        with open(CONFIG) as f:
            return json.load(f)
    except Exception:
        return {}


class EdgeDeck(Gtk.Application):
    def __init__(self, background):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.DEFAULT_FLAGS)
        self.background = background
        self.server = None
        self.token = secrets.token_urlsafe(24)
        self.port = 0
        self.argv = None
        self.stopping = False
        self.checking = threading.Lock()
        self.restarts = 0      # in a row, without the service answering in between
        self.restart_at = 0
        self.panel = None
        self.settings = None
        self.screen = None
        self.config_mtime = 0
        self.autostart = None
        self.first_activation = True
        self.held = False

    # ---------- service ----------
    def server_dir(self):
        """Copy the service where the host can read it (Flatpak's /app isn't visible to the host)."""
        if not IN_FLATPAK:
            return SERVER_SRC
        dest = os.path.join(GLib.get_user_data_dir(), "edgedeck", "server")
        digest = tree_hash(SERVER_SRC)
        try:
            same = open(os.path.join(dest, ".hash")).read() == digest
        except OSError:
            same = False
        if not same:
            shutil.rmtree(dest, ignore_errors=True)
            shutil.copytree(SERVER_SRC, dest, ignore=shutil.ignore_patterns("__pycache__"))
            with open(os.path.join(dest, ".hash"), "w") as f:
                f.write(digest)
        return dest

    def host(self, argv, **kw):
        cmd = ["flatpak-spawn", "--host", *argv] if IN_FLATPAK else argv
        return subprocess.run(cmd, capture_output=True, text=True, timeout=10, **kw)

    def start_server(self):
        try:
            check = self.host(["python3", "-c", "import sys; print('%d.%d' % sys.version_info[:2])"])
            ver = check.stdout.strip() if check.returncode == 0 else ""
        except (OSError, subprocess.SubprocessError):  # no python3 at all (outside Flatpak)
            ver = ""
        if not ver or tuple(int(x) for x in ver.split(".")) < (3, 8):
            have = f"It found Python {ver}, which is too old." if ver else "It couldn't find the python3 command."
            self.fatal("EdgeDeck needs Python 3.8 or newer on your system (outside Flatpak) for its background service. "
                       f"{have}\n\nInstall it with your package manager, for example:\n"
                       "  Ubuntu, Debian, Mint:  sudo apt install python3\n"
                       "  Fedora:  sudo dnf install python3\n"
                       "  Arch:  sudo pacman -S python\n"
                       "  openSUSE:  sudo zypper install python3\n\nThen start EdgeDeck again.")
            return False
        self.port = free_port()
        script = os.path.join(self.server_dir(), "server.py")
        argv = ["python3", "-u", script, "--config", CONFIG, "--port", str(self.port), "--watchdog", "30", "--token-stdin"]
        os.makedirs(os.path.dirname(LOG), exist_ok=True)
        self.argv = argv
        self.run_server("w")
        for _ in range(60):
            try:
                urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{self.port}/api/layout",
                                                              headers={"X-EdgeDeck-Token": self.token}), timeout=1).read()
                return True
            except Exception:
                if self.server.poll() is not None:
                    break
                time.sleep(0.2)
        self.fatal(f"The EdgeDeck service didn't start. Details are in {LOG}")
        return False

    def run_server(self, mode):
        """The token goes through the service's standard input: every account on the computer can read command lines."""
        argv = self.argv
        log = open(LOG, mode)
        if IN_FLATPAK:
            extra = [f"--env={k}={os.environ[k]}" for k in ("EDGEDECK_CLAUDE_SETTINGS",) if os.environ.get(k)]  # tests only
            cmd = ["flatpak-spawn", "--host", "--watch-bus", *extra, *argv]
        else:
            cmd = argv
        self.server = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=log, stderr=subprocess.STDOUT)
        log.close()  # the service has its own handle
        try:
            self.server.stdin.write(self.token.encode() + b"\n")
            self.server.stdin.close()
        except OSError:  # it ended right away; whoever started it notices
            pass

    def revive_server(self):
        """The service ended while the app runs: start it again at the same address with the same token, so the open
        panel simply carries on. If it keeps ending, try less and less often (at most once a minute)."""
        if self.stopping or not self.server or self.server.poll() is None or time.monotonic() < self.restart_at:
            return
        self.restarts += 1
        self.restart_at = time.monotonic() + min(60, 5 * 2 ** (self.restarts - 1))
        print(f"the service ended ({self.server.returncode}), starting it again", flush=True)
        try:
            self.run_server("a")
        except OSError as ex:
            print("service:", ex, flush=True)

    def url(self, page=""):
        return f"http://127.0.0.1:{self.port}/{page}#token={self.token}"

    def fatal(self, text):
        d = Gtk.AlertDialog(message="EdgeDeck can't start", detail=text)
        win = Gtk.ApplicationWindow(application=self)
        d.choose(win, None, lambda *a: self.quit())

    # ---------- app lifecycle ----------
    def do_startup(self):
        Gtk.Application.do_startup(self)
        Gtk.Window.set_default_icon_name(APP_ID)
        if not self.start_server():
            return
        os.makedirs(os.path.dirname(CONFIG), exist_ok=True)
        mons = Gdk.Display.get_default().get_monitors()
        mons.connect("items-changed", lambda *a: (self.watch_monitors(), self.place_panel()))
        self.watch_monitors()
        GLib.timeout_add_seconds(2, self.watch_config)
        GLib.timeout_add_seconds(5, self.ping)
        try:
            from tray import Tray
            self.tray = Tray(self, APP_ID, lambda: self.show_settings(), self.quit_all)
        except Exception as ex:  # no tray on this desktop: EdgeDeck still works from the app menu
            print("tray:", ex, flush=True)

    def do_activate(self):
        if not self.port:
            return
        first = self.first_activation
        self.first_activation = False
        if first:
            self.apply_config(force=True)
            if self.background and read_config().get("screen"):
                return
            if read_config().get("screen") and os.path.exists(CONFIG):
                return  # normal start: just the panel; open the app again for settings
        self.show_settings(first_run=not os.path.exists(CONFIG))

    def do_shutdown(self):
        self.stopping = True
        with self.checking:  # not while it's being started again
            pass
        if self.server and self.server.poll() is None:
            self.server.terminate()
            try:
                self.server.wait(3)
            except Exception:
                self.server.kill()
        Gtk.Application.do_shutdown(self)

    def ping(self):
        def go():
            if not self.checking.acquire(blocking=False):
                return
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{self.port}/api/ping", timeout=2).read()
                self.restarts = 0
            except Exception:
                self.revive_server()
            finally:
                self.checking.release()
        threading.Thread(target=go, daemon=True).start()
        return True

    # ---------- config ----------
    def watch_config(self):
        self.apply_config()
        return True

    def apply_config(self, force=False):
        try:
            mtime = os.path.getmtime(CONFIG)
        except OSError:
            mtime = 0
        if not force and mtime == self.config_mtime:
            return
        self.config_mtime = mtime
        cfg = read_config()
        self.screen = cfg.get("screen") or None
        self.place_panel()
        if self.screen and not self.held:
            self.hold()  # keep running in the background with the panel
            self.held = True
        elif not self.screen and self.held:
            self.release()
            self.held = False
        want = cfg.get("autostart", True) and bool(self.screen)
        if want != self.autostart:
            self.autostart = want
            self.set_autostart(want)

    def set_autostart(self, enable):
        if flatpak_app_id() != APP_ID:  # only the installed app (not a test run) sets up autostart
            return
        try:
            bus = Gio.bus_get_sync(Gio.BusType.SESSION)
            opts = {"reason": GLib.Variant("s", "Show the EdgeDeck panel when you log in"),
                    "autostart": GLib.Variant("b", enable),
                    "commandline": GLib.Variant("as", ["edgedeck", "--background"]),
                    "dbus-activatable": GLib.Variant("b", False)}
            bus.call("org.freedesktop.portal.Desktop", "/org/freedesktop/portal/desktop",
                     "org.freedesktop.portal.Background", "RequestBackground",
                     GLib.Variant("(sa{sv})", ("", opts)), None, Gio.DBusCallFlags.NONE, -1, None, None)
        except Exception as ex:
            print("autostart:", ex, flush=True)

    # ---------- windows ----------
    def monitors(self):
        m = Gdk.Display.get_default().get_monitors()
        return [m.get_item(i) for i in range(m.get_n_items())]

    def watch_monitors(self):
        """A screen turned upright changes its size: put the panel back so it fills the new shape."""
        for m in self.monitors():
            if not getattr(m, "_edgedeck_watched", False):
                m.connect("notify::geometry", lambda *a: GLib.timeout_add(300, lambda: self.place_panel() and False))
                m._edgedeck_watched = True

    def place_panel(self):
        mon = next((m for m in self.monitors() if m.get_connector() == self.screen), None) if self.screen else None
        if not mon:
            if self.panel:
                self.panel.set_visible(False)
            return
        if not self.panel:
            self.panel = self.make_panel()
        self.panel.fullscreen_on_monitor(mon)
        self.panel.present()

    def make_web(self, ucm=None):
        web = WebKit.WebView(user_content_manager=ucm) if ucm else WebKit.WebView()
        s = web.get_settings()
        s.set_enable_developer_extras("--debug" in sys.argv)
        s.set_hardware_acceleration_policy(WebKit.HardwareAccelerationPolicy.ALWAYS)
        web.connect("context-menu", lambda *a: "--debug" not in sys.argv)  # no right-click menu
        black = Gdk.RGBA()
        black.parse("#07080c")
        web.set_background_color(black)
        return web

    def make_panel(self):
        win = Gtk.ApplicationWindow(application=self, title="EdgeDeck Panel")
        win.set_decorated(False)
        win.set_deletable(False)
        ucm = WebKit.UserContentManager()
        ucm.register_script_message_handler("edgedeck", None)
        ucm.connect("script-message-received::edgedeck", self.on_panel_message)
        web = self.make_web(ucm)
        # developer aid: EDGEDECK_OPEN=<plugin id> opens that plugin when the panel starts
        extra = f"&open={os.environ['EDGEDECK_OPEN']}" if os.environ.get("EDGEDECK_OPEN") else ""
        web.load_uri(self.url() + extra)
        self.panel_web = web
        self.overlay = Gtk.Overlay(child=web)
        win.set_child(self.overlay)
        win.connect("close-request", self.on_panel_close)
        return win

    def on_panel_close(self, win):
        """The panel can't be closed by accident, but it mustn't refuse either: when you log out or shut down, KDE
        asks every window to close and waits for the ones that don't. So it goes away and comes straight back: KDE
        only waits for the windows it asked, and the panel can still show what's going on (and "Hold to force")."""
        win.set_visible(False)
        GLib.timeout_add(300, lambda: self.place_panel() and False)
        return True

    # ---------- a real website over the middle of the panel (e.g. claude.ai/code) ----------
    # Only these sites, chosen here, never by a page: a plugin asks for one by name.
    # name: (start page, title, the sites a tapped link may open inside it; anything else goes to your browser)
    GOOGLE_SIGNIN = ("accounts.google.com", "google.com", "gstatic.com", "googleusercontent.com")
    SITES = {
        "claude": ("https://claude.ai/code", "Claude",
                   ("claude.ai", "claude.com", "anthropic.com", "appleid.apple.com", "apple.com") + GOOGLE_SIGNIN),
        "youtube": ("https://www.youtube.com/", "YouTube",
                    ("youtube.com", "youtu.be", "youtube-nocookie.com") + GOOGLE_SIGNIN),
        "discord": ("https://discord.com/app", "Discord", ("discord.com", "discordapp.com", "discord.gg")),
        # Following first: Kick's signed-in home page is a ~1 MB stream its servers sometimes take a minute or two to
        # send; the Following page is half that and opens in seconds (and is what you came for)
        "kick": ("https://kick.com/following", "Kick", ("kick.com",) + GOOGLE_SIGNIN),
        # game stats (Valorant, League, CS2...): the trackers' own sites; Riot's sign-in links your account
        "blitz": ("https://blitz.gg/valorant", "Blitz", ("blitz.gg", "riotgames.com") + GOOGLE_SIGNIN),
        "tracker": ("https://tracker.gg/valorant", "Tracker.gg", ("tracker.gg", "riotgames.com") + GOOGLE_SIGNIN),
    }

    def on_panel_message(self, ucm, value):
        try:
            msg = json.loads(value.to_string())
        except Exception:
            return
        if msg.get("type") == "site" and msg.get("site") in self.SITES:
            r = msg.get("rect") or {}
            card = str(msg.get("card") or "10,12,18")
            if not all(p.strip().isdigit() for p in card.split(",")) or card.count(",") != 2:
                card = "10,12,18"
            self.site_pause = bool(msg.get("pause"))  # Settings: pause a video or song when you leave the site
            self.open_site(msg["site"], *(int(max(0, float(r.get(k, 0)))) for k in ("x", "y", "w", "h")),
                           radius=int(min(60, max(0, float(msg.get("radius") or 24)))), card=card)
        elif msg.get("type") == "settings":  # the Apps page's "Add plugins"
            self.show_settings(at="plugins" if msg.get("at") == "plugins" else "")
        elif msg.get("type") == "site_close":
            self.close_site()
        elif msg.get("type") == "site_peek":
            self.peek_site(bool(msg.get("away")))

    def allowed_host(self, uri, hosts):
        try:
            host = (GLib.Uri.peek_scheme(uri) in ("https",) and GLib.Uri.parse(uri, GLib.UriFlags.NONE).get_host()) or ""
        except GLib.Error:
            return False
        return any(host == h or host.endswith("." + h) for h in hosts)

    SITE_CSS = """
    .edgedeck-site { border-radius: %(r)dpx; background: rgba(%(card)s, 0.985); border: 1px solid rgba(255,255,255,0.12);
                     box-shadow: 0 12px 40px rgba(0,0,0,0.5); }
    .edgedeck-site .bar { padding: 8px 10px 6px; background: transparent; }
    .edgedeck-site .bar button { border-radius: 999px; padding: 4px 14px; min-height: 0; background: rgba(255,255,255,0.08);
                                 color: #eef1f6; border: 1px solid rgba(255,255,255,0.10); box-shadow: none; font-weight: 600; }
    .edgedeck-site .bar button:active { background: rgba(255,255,255,0.18); }
    .edgedeck-site .bar .title { color: rgba(238,241,246,0.55); font-weight: 600; letter-spacing: 2px; }
    .edgedeck-site .page { border-radius: 0 0 %(r2)dpx %(r2)dpx; margin: 0 6px 6px; }
    .edgedeck-site.full { background: #000; }
    .edgedeck-site .lift { margin-bottom: 4px; }
    .edgedeck-site .lift .pill { min-width: 120px; min-height: 7px; border-radius: 999px; background: rgba(238,241,246,0.5);
                                 box-shadow: 0 0 6px rgba(0,0,0,0.6); }
    .edgedeck-site.full .page { border-radius: %(r)dpx; margin: 0; }
    .edgedeck-site.full .lift .pill { background: rgba(238,241,246,0.28); }
    """

    def style_site(self, radius, card):
        css = self.SITE_CSS % {"r": radius, "r2": max(0, radius - 6), "card": card}
        if not getattr(self, "site_css", None):
            self.site_css = Gtk.CssProvider()
            Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), self.site_css,
                                                      Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self.site_css.load_from_string(css)

    def open_site(self, name, x, y, w, h, radius=24, card="10,12,18"):
        if getattr(self, "unload_timer", 0):  # back before the idle ones were unloaded: keep them
            GLib.source_remove(self.unload_timer)
            self.unload_timer = 0
        url, title, hosts = self.SITES[name]
        self.style_site(radius, card)
        if not getattr(self, "site_box", None):
            data = os.path.join(GLib.get_user_data_dir(), "edgedeck", "web")
            cache = os.path.join(GLib.get_user_cache_dir(), "edgedeck", "web")
            self.site_session = WebKit.NetworkSession.new(data, cache)  # keeps the sign-ins between restarts
            self.site_session.get_cookie_manager().set_persistent_storage(os.path.join(data, "cookies.sqlite"),
                                                                          WebKit.CookiePersistentStorage.SQLITE)
            bar = Gtk.Box(spacing=8)
            bar.add_css_class("bar")
            back = Gtk.Button(label="‹  Back")
            back.connect("clicked", lambda *a: self.close_site())
            stop = Gtk.Button(label="✕")
            stop.set_tooltip_text("Close it: stops the video or stream")
            stop.connect("clicked", lambda *a: self.stop_site())
            reload_ = Gtk.Button(label="Reload")
            reload_.connect("clicked", lambda *a: self.site_views[self.site_name].reload() if self.site_name else None)
            self.site_title = Gtk.Label(hexpand=True)
            self.site_title.add_css_class("title")
            full = Gtk.Button(label="⛶  Full screen")
            full.set_tooltip_text("The video fills the middle panel; tap it to come back")
            full.connect("clicked", lambda *a: self.video_full(True))
            apps = Gtk.Button(label="⌃  Apps")
            apps.set_tooltip_text("Your apps for a moment; this keeps playing (or swipe up)")
            apps.connect("clicked", lambda *a: self.peek_site(True))
            bar.append(back); bar.append(stop); bar.append(apps); bar.append(self.site_title); bar.append(full); bar.append(reload_)
            self.site_bar = bar
            self.site_stack = Gtk.Stack(vexpand=True)
            # Swipe up (on the bar, or the little handle at the bottom): the site slides away and the panel's
            # apps page is there for a quick look, while the site keeps playing underneath (see sitePeek in app.js).
            lift = Gtk.Box(halign=Gtk.Align.CENTER, valign=Gtk.Align.END)
            lift.add_css_class("lift")
            lift.set_size_request(320, 44)
            pill = Gtk.Box(halign=Gtk.Align.CENTER, valign=Gtk.Align.END, hexpand=True)
            pill.add_css_class("pill")
            lift.append(pill)
            lift.set_tooltip_text("Swipe up for your apps; this keeps playing")
            self.site_lift = lift
            stack_ov = Gtk.Overlay(child=self.site_stack, vexpand=True)
            stack_ov.add_overlay(lift)
            for w_, tap_too in ((bar, False), (lift, True)):
                self.add_lift_gesture(w_, tap_too)
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            box.add_css_class("edgedeck-site")
            box.set_overflow(Gtk.Overflow.HIDDEN)  # clip to the rounded corners, like the panel's cards
            box.append(bar)
            box.append(stack_ov)
            # the box slides up and away (and back) inside this
            wrap = Gtk.Revealer(transition_type=Gtk.RevealerTransitionType.SLIDE_UP, transition_duration=260, reveal_child=True)
            wrap.set_child(box)
            wrap.set_halign(Gtk.Align.START); wrap.set_valign(Gtk.Align.START)
            self.site_box, self.site_wrap, self.site_views, self.site_name = box, wrap, {}, None
            self.site_peek = False
            self.overlay.add_overlay(wrap)
        if name not in self.site_views:  # each site keeps its own page, so a video goes on where you left it
            ucm = WebKit.UserContentManager()
            feed = os.path.join(SERVER_SRC, "sites", name + ".js")  # comments / chat for the player card
            if name in self.FEEDS and os.path.isfile(feed):
                with open(feed) as f:
                    # at the start: it only uses the site's API, and a page that's slow to arrive mustn't hold the chat up
                    ucm.add_script(WebKit.UserScript.new(f.read(), WebKit.UserContentInjectedFrames.TOP_FRAME,
                                                         WebKit.UserScriptInjectionTime.START, None, None))
                ucm.register_script_message_handler("edgedeckSite", None)
                ucm.connect("script-message-received::edgedeckSite", lambda m, v, n=name: self.on_site_feed(n, v))
            if os.environ.get("EDGEDECK_DEBUG_SITES"):  # (tests) every fetch/XHR with its time, in the log
                ucm.add_script(WebKit.UserScript.new("""(() => { const t0 = performance.now(); const f = window.fetch;
                  window.fetch = function (u, o) { const url = String(u && u.url || u).slice(0, 140), s = performance.now();
                    console.log('FETCH start ' + url); return f.apply(this, arguments).then((r) => { console.log('FETCH ' + r.status + ' ' + Math.round(performance.now() - s) + 'ms ' + url); return r; },
                    (e) => { console.log('FETCH FAIL ' + url + ' ' + e); throw e; }); };
                  const o = XMLHttpRequest.prototype.open; XMLHttpRequest.prototype.open = function (m, u) { const url = String(u).slice(0, 140), s = performance.now();
                    this.addEventListener('loadend', () => console.log('XHR ' + this.status + ' ' + Math.round(performance.now() - s) + 'ms ' + url)); return o.apply(this, arguments); };
                  window.addEventListener('error', (e) => console.log('ERR ' + e.message));
                  window.__parse = []; new MutationObserver((ms) => { const t = Math.round(performance.now());
                    for (const m of ms) for (const n of m.addedNodes) if (n.nodeType === 1 && window.__parse.length < 5000)
                      window.__parse.push([t, n.tagName, String(n.src || n.href || n.id || n.className || '').slice(0, 100)]); })
                    .observe(document, { childList: true, subtree: true });
                  window.addEventListener('unhandledrejection', (e) => console.log('REJ ' + (e.reason && e.reason.message || e.reason)));
                })()""", WebKit.UserContentInjectedFrames.TOP_FRAME, WebKit.UserScriptInjectionTime.START, None, None))
            view = WebKit.WebView(network_session=self.site_session, user_content_manager=ucm)
            view.get_settings().set_hardware_acceleration_policy(WebKit.HardwareAccelerationPolicy.ALWAYS)
            if os.environ.get("EDGEDECK_SITE_UA"):  # (tests) try another user agent
                view.get_settings().set_user_agent(os.environ["EDGEDECK_SITE_UA"])
            view.get_settings().set_enable_write_console_messages_to_stdout(bool(os.environ.get("EDGEDECK_DEBUG_SITES")))  # (tests)
            view.get_settings().set_enable_developer_extras(bool(os.environ.get("EDGEDECK_DEBUG_SITES")))  # (tests) Web Inspector
            view.get_settings().set_media_playback_requires_user_gesture(not os.environ.get("EDGEDECK_SITE_FULL"))  # (tests: autoplay)
            view._hosts, view._name = hosts, name
            view.connect("decide-policy", self.on_site_policy)
            log = lambda *a: print("site:", *a, flush=True)
            view.connect("load-changed", lambda v, e: log(e.value_nick, v.get_uri()))
            view.connect("load-changed", self.on_site_load)
            view.connect("load-failed", lambda v, e, uri, err: log("failed", uri, err.message) and False)
            view.connect("web-process-terminated", lambda v, r: log("web process ended", r.value_nick))
            view.connect("create", self.on_site_popup)  # e.g. "Sign in with Google": a real popup, so it can report back
            view.connect("permission-request", self.on_site_permission)
            view.add_css_class("page")
            view.set_overflow(Gtk.Overflow.HIDDEN)
            self.site_stack.add_named(view, name)
            self.site_views[name] = view
            # developer aid for tests and screenshots: EDGEDECK_SITE_START="youtube=https://www.youtube.com/watch?v=..."
            start = os.environ.get("EDGEDECK_SITE_START", "")
            if start.startswith(name + "=") and self.allowed_host(start.split("=", 1)[1], hosts):
                url = start.split("=", 1)[1]
            view.load_uri(url)
        if getattr(self, "site_full", False):
            self.video_full(False)
        self.site_geom = (x, y, w, h)
        self.site_wrap.set_margin_start(x); self.site_wrap.set_margin_top(y)
        self.site_box.set_size_request(w, h)
        self.site_peek = False
        self.site_wrap.set_reveal_child(True)
        self.site_title.set_label(title.upper())
        # Laid out as if a little wider: below ~1300 px sites switch to narrow layouts (Kick hides its chat)
        self.site_views[name].set_zoom_level(self.site_zoom(w))
        if os.environ.get("EDGEDECK_SITE_FULL"):  # developer aid (tests): full screen after a few seconds
            v = self.site_views[name]
            GLib.timeout_add_seconds(max(1, int(os.environ["EDGEDECK_SITE_FULL"]) - 6), lambda: v.evaluate_javascript(
                "document.querySelector('.ytp-large-play-button, [aria-label*=Play i]')?.click(); document.querySelector('video')?.play()",
                -1, None, None, None, None, None) and False)
            GLib.timeout_add_seconds(int(os.environ["EDGEDECK_SITE_FULL"]), lambda: self.video_full(True) and False)
        self.site_stack.set_visible_child_name(name)
        self.site_name = name
        self.site_box.set_visible(True)
        # its comments or chat for the player card again (the panel dropped them when you left)
        self.site_views[name].evaluate_javascript("window.__edgedeckResend && __edgedeckResend()", -1, None, None, None, None, None)
        self.site_views[name].grab_focus()

    # what each site's page script may hand to the panel's player card
    FEEDS = {"youtube": ("comments", "none"), "kick": ("chat", "none")}

    def on_site_feed(self, name, value):
        """A site's page script found comments or chat: check its shape, then pass it to the panel."""
        try:
            raw = value.to_string()
            if len(raw) > 400_000:
                return
            msg = json.loads(raw)
        except Exception:
            return
        if not isinstance(msg, dict) or msg.get("kind") not in self.FEEDS.get(name, ()):
            return
        clip = lambda v, n: str(v if isinstance(v, (str, int, float)) else "")[:n]
        out = {"kind": msg["kind"], "id": clip(msg.get("id"), 60), "title": clip(msg.get("title"), 200),
               "count": clip(msg.get("count"), 40), "viewers": clip(msg.get("viewers"), 12),
               "loading": bool(msg.get("loading")), "error": bool(msg.get("error")), "off": bool(msg.get("off")), "replay": bool(msg.get("replay")), "items": []}
        for it in (msg.get("items") if isinstance(msg.get("items"), list) else [])[:60]:
            if isinstance(it, dict):
                out["items"].append({k: clip(it.get(k), 2000 if k == "t" else 300) for k in ("a", "av", "t", "when", "likes", "replies", "u", "c", "id")})
        if getattr(self, "panel_web", None):
            self.panel_web.evaluate_javascript(f"window.siteFeed && siteFeed({json.dumps(name)}, {json.dumps(out)})",
                                               -1, None, None, None, None, None)

    def on_site_permission(self, view, request):
        """Websites over the panel get no camera, microphone, location or notifications: deny them all.
        (Voice chat couldn't work anyway: the runtime's WebKit is built without WebRTC.)"""
        request.deny()
        return True

    def on_site_popup(self, view, action):
        uri = action.get_request().get_uri() or ""
        if uri and not uri.startswith("about:") and not self.allowed_host(uri, view._hosts):
            self.open_in_browser(uri)  # a popup to another site: your normal browser, not the panel
            return None
        popup = WebKit.WebView(related_view=view)
        popup._hosts, popup._name = view._hosts, ""
        popup.connect("decide-policy", self.on_site_policy)
        popup.connect("permission-request", self.on_site_permission)

        def show(*_):
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            box.add_css_class("edgedeck-site"); box.set_overflow(Gtk.Overflow.HIDDEN)
            bar = Gtk.Box(spacing=8)
            bar.add_css_class("bar")
            cancel = Gtk.Button(label="Cancel sign-in")
            cancel.connect("clicked", lambda *a: done())
            bar.append(cancel)
            box.append(bar)
            popup.set_vexpand(True)
            popup.add_css_class("page"); popup.set_overflow(Gtk.Overflow.HIDDEN)
            box.append(popup)
            box.set_halign(Gtk.Align.START); box.set_valign(Gtk.Align.START)
            box.set_margin_start(self.site_wrap.get_margin_start()); box.set_margin_top(self.site_wrap.get_margin_top())
            box.set_size_request(*self.site_box.get_size_request())
            self.overlay.add_overlay(box)
            popup._box = box
            popup.grab_focus()

        def done(*_):
            if getattr(popup, "_box", None):
                self.overlay.remove_overlay(popup._box)
                popup._box = None
        popup.connect("ready-to-show", show)
        popup.connect("close", done)  # the sign-in finished and closed itself
        return popup

    SITE_MIN_WIDTH = 1330  # CSS px a site page gets at least; the page is zoomed out to fit

    def site_zoom(self, w):
        return max(0.7, min(1.0, (w - 12) / self.SITE_MIN_WIDTH))

    FULL_JS = """(() => {
      const v = [...document.querySelectorAll('video')].filter((x) => x.readyState > 0 || x.src || x.currentSrc)
        .sort((a, b) => b.clientWidth * b.clientHeight - a.clientWidth * a.clientHeight)[0];
      if (!v) return 'none';
      let st = document.getElementById('edgedeck-full');
      if (!st) { st = document.createElement('style'); st.id = 'edgedeck-full'; document.documentElement.appendChild(st); }
      st.textContent = '[data-edgedeck-full]{position:fixed!important;inset:0!important;left:0!important;top:0!important;width:100vw!important;height:100vh!important;' +
        'max-width:none!important;max-height:none!important;z-index:2147483647!important;background:#000!important;object-fit:contain!important;' +
        'transform:none!important;margin:0!important;visibility:visible!important;opacity:1!important}' +
        // the players' own boxes clip their video (contain, transform, overflow): lifted while full screen
        '[data-edgedeck-up]{contain:none!important;transform:none!important;filter:none!important;will-change:auto!important;' +
        'overflow:visible!important;clip-path:none!important;z-index:2147483646!important;perspective:none!important}' +
        'html.edgedeck-full,html.edgedeck-full body{overflow:hidden!important}';
      for (let a = v.parentElement; a && a !== document.documentElement; a = a.parentElement) a.setAttribute('data-edgedeck-up', '1');
      v.setAttribute('data-edgedeck-full', '1');
      document.documentElement.classList.add('edgedeck-full');
      return 'ok';
    })()"""
    UNFULL_JS = """(() => { document.getElementById('edgedeck-full')?.remove(); document.documentElement.classList.remove('edgedeck-full');
      document.querySelectorAll('[data-edgedeck-full]').forEach((v) => v.removeAttribute('data-edgedeck-full'));
      document.querySelectorAll('[data-edgedeck-up]').forEach((a) => a.removeAttribute('data-edgedeck-up')); })()"""

    def video_full(self, on):
        """⛶: the page's video fills the middle panel, without the bar (EdgeDeck's own full screen: a site's own
        button hides too quickly on a touch screen, and would take the whole screen). A tap brings the site back."""
        name = getattr(self, "site_name", None)
        view = self.site_views.get(name) if name else None
        if not view:
            return
        if not getattr(self, "site_tap", None):
            # full screen: a tap comes back (on release, so a swipe isn't also a tap), a swipe up anywhere on the
            # video goes straight to the quick look
            tap = Gtk.GestureClick()
            tap.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
            tap.connect("released", self.on_full_tap)
            self.site_box.add_controller(tap)
            self.site_tap = tap
            drag = Gtk.GestureDrag()
            drag.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)

            def moved(g, dx, dy):
                if getattr(self, "site_full", False) and dy < -30 and abs(dy) > abs(dx) * 1.3:
                    g.set_state(Gtk.EventSequenceState.CLAIMED)
                    tap.reset()
                    self.peek_site(True)
            drag.connect("drag-update", moved)
            self.site_box.add_controller(drag)
        if on:
            def done(v, res, *_):
                try:
                    found = v.evaluate_javascript_finish(res).to_string() == "ok"
                except GLib.Error:
                    found = False
                if not found:  # no video on this page: nothing to show full screen
                    return
                self.site_full = True
                self.site_bar.set_visible(False)  # the video fills the middle panel; the rest of the panel stays
                # the handle stays, faint: swipe up (or tap it) for the quick look from full screen too
                self.site_box.add_css_class("full")
            view.evaluate_javascript(self.FULL_JS, -1, None, None, None, done, None)  # (zoom unchanged: a wider page would widen the view)
        else:
            self.site_full = False
            view.evaluate_javascript(self.UNFULL_JS, -1, None, None, None, None, None)
            self.site_bar.set_visible(True)
            self.site_lift.set_visible(True)
            self.site_box.remove_css_class("full")

    def on_full_tap(self, gesture, n, x, y):
        if getattr(self, "site_full", False):
            gesture.set_state(Gtk.EventSequenceState.CLAIMED)  # the tap only leaves full screen
            w, h = self.site_box.get_width(), self.site_box.get_height()
            if y > h - 50 and abs(x - w / 2) < 170:  # on the handle: the quick look
                self.peek_site(True)
            else:
                self.video_full(False)

    def add_lift_gesture(self, widget, tap_too):
        """A swipe up on this (or a tap, for the handle) lifts the site away for a quick look at the panel.
        Seen first (capture), so a swipe that starts on one of the bar's buttons counts too, and it goes as
        soon as the finger has moved up a little: a button would otherwise take the touch and the swipe be lost."""
        drag = Gtk.GestureDrag()
        drag.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)

        def moved(g, dx, dy):
            if dy < -22 and abs(dy) > abs(dx):
                g.set_state(Gtk.EventSequenceState.CLAIMED)  # the button under the finger doesn't also click
                self.peek_site(True)
        drag.connect("drag-update", moved)
        widget.add_controller(drag)
        if tap_too:
            tap = Gtk.GestureClick()
            tap.connect("released", lambda *a: self.peek_site(True))
            widget.add_controller(tap)

    def peek_site(self, on):
        """Slide the site up and away (it keeps playing; the panel shows its apps page for a quick look), or
        back down. The panel decides when it comes back: a swipe down, its ▾ button, or a while untouched."""
        if not getattr(self, "site_box", None) or not self.site_box.get_visible() or on == self.site_peek:
            return
        if on and getattr(self, "site_full", False):
            self.video_full(False)
        self.site_peek = on
        self.site_wrap.set_reveal_child(not on)
        if on:
            title = (self.SITES.get(self.site_name) or ("", "", ""))[1]
            self.panel_web.evaluate_javascript(f"window.sitePeek && sitePeek({json.dumps(title)})", -1, None, None, None, None, None)
        elif self.site_name in self.site_views:
            self.site_views[self.site_name].grab_focus()

    def stop_site(self):
        """✕: throw the site's page away, so nothing keeps playing; it starts fresh next time."""
        name = getattr(self, "site_name", None)
        view = self.site_views.pop(name, None) if name else None
        self.close_site()
        if view:
            self.site_stack.remove(view)
            view.try_close()
        self.site_name = None

    def close_site(self):
        if getattr(self, "site_full", False):
            self.video_full(False)
        if getattr(self, "site_box", None) and self.site_box.get_visible():
            self.site_box.set_visible(False)
            self.site_peek = False
            self.site_wrap.set_reveal_child(True)
            if getattr(self, "site_pause", False):  # Settings → "When you leave a website": pause
                for v in self.site_views.values():
                    v.evaluate_javascript("document.querySelectorAll('video, audio').forEach((m) => m.pause())",
                                          -1, None, None, None, None, None)
            # tell the panel (its own Back button doesn't go through the page)
            self.panel_web.evaluate_javascript("window.siteClosed && siteClosed()", -1, None, None, None, None, None)
            # a site left alone for a while, playing nothing, is unloaded (its own web process and memory go);
            # your sign-in stays, the page loads again next time
            if getattr(self, "unload_timer", 0):
                GLib.source_remove(self.unload_timer)
            self.unload_timer = GLib.timeout_add_seconds(self.UNLOAD_AFTER, self.unload_idle_sites)

    UNLOAD_AFTER = 600

    def unload_idle_sites(self):
        self.unload_timer = 0
        if getattr(self, "site_box", None) and self.site_box.get_visible():
            return False  # one is up again
        for name, view in list(self.site_views.items()):
            def done(v, res, name=name):
                try:
                    playing = v.evaluate_javascript_finish(res).to_boolean()
                except Exception:
                    playing = False
                if playing or self.site_box.get_visible() or self.site_views.get(name) is not v:
                    return
                print("site: unloaded", name, "(closed and idle)", flush=True)
                self.site_stack.remove(v)
                del self.site_views[name]
                v.terminate_web_process()
            view.evaluate_javascript("[...document.querySelectorAll('video, audio')].some((m) => !m.paused && !m.ended)",
                                     -1, None, None, None, done, None)
        return False

    # bot checks a site may send the whole page through
    BOT_HOSTS = ("challenges.cloudflare.com", "hcaptcha.com", "recaptcha.net")

    def on_site_load(self, view, event):
        """The page itself (not its frames) only goes to the allowed sites, even when a script or a redirect
        takes it elsewhere: the panel shows no address bar, so a look-alike sign-in page couldn't be told apart."""
        if event not in (WebKit.LoadEvent.STARTED, WebKit.LoadEvent.REDIRECTED, WebKit.LoadEvent.COMMITTED):
            return
        uri = view.get_uri() or ""
        if not uri or uri.startswith(("about:", "blob:", "data:")) or self.allowed_host(uri, view._hosts + self.BOT_HOSTS):
            return
        print("site: blocked a page outside the allowed sites:", uri.split("?")[0][:120], flush=True)
        view.stop_loading()
        if view.can_go_back():
            view.go_back()
        else:
            view.load_uri(self.SITES[view._name][0])

    def on_site_policy(self, view, decision, kind):
        if kind not in (WebKit.PolicyDecisionType.NAVIGATION_ACTION, WebKit.PolicyDecisionType.NEW_WINDOW_ACTION):
            return False
        action = decision.get_navigation_action()
        uri = action.get_request().get_uri()
        # Only links you tap (not the site's own frames, e.g. its bot check) are kept to the allowed sites
        tapped = kind == WebKit.PolicyDecisionType.NEW_WINDOW_ACTION or action.get_navigation_type() == WebKit.NavigationType.LINK_CLICKED
        if not tapped or uri.startswith(("about:", "blob:", "data:")) or self.allowed_host(uri, getattr(view, "_hosts", ())):
            return False
        decision.ignore()  # anything else opens in your normal browser (web links only)
        self.open_in_browser(uri)
        return True

    def open_in_browser(self, uri):
        if GLib.Uri.peek_scheme(uri) in ("http", "https"):
            Gtk.UriLauncher.new(uri).launch(self.panel, None, None, None)

    def show_settings(self, first_run=False, at=""):
        if self.settings:
            self.settings.present()
            if at:
                self.settings_web.evaluate_javascript(f"goTo({json.dumps(at)})", -1, None, None, None, None)
            return
        ucm = WebKit.UserContentManager()
        mons = [{"connector": m.get_connector(), "model": m.get_model() or "", "width": m.get_geometry().width,
                 "height": m.get_geometry().height} for m in self.monitors()]
        ucm.add_script(WebKit.UserScript.new(
            f"window.EDGEDECK = {json.dumps({'monitors': mons, 'firstRun': first_run})};",
            WebKit.UserContentInjectedFrames.TOP_FRAME, WebKit.UserScriptInjectionTime.START, None, None))
        ucm.register_script_message_handler("edgedeck", None)
        ucm.connect("script-message-received::edgedeck", self.on_message)
        win = Gtk.ApplicationWindow(application=self, title="EdgeDeck Settings")
        # developer aid for documentation shots: EDGEDECK_SETTINGS_SHOT="<height>:<scroll>"
        shot = os.environ.get("EDGEDECK_SETTINGS_SHOT", "")
        h, _, scroll = shot.partition(":")
        win.set_default_size(1120, int(h) if h.isdigit() else 860)
        if h.isdigit():
            win.set_size_request(1120, int(h))
        web = self.make_web(ucm)
        web.load_uri(self.url("settings.html") + (f"&scroll={int(scroll)}" if scroll.isdigit() else "") + (f"&goto={at}" if at else ""))
        self.settings_web = web
        win.set_child(web)
        win.connect("close-request", self.on_settings_closed)
        self.settings = win
        win.present()

    def quit_all(self):
        if self.held:
            self.release()
            self.held = False
        self.quit()

    def on_settings_closed(self, win):
        self.settings = None
        return False

    def on_message(self, ucm, value):
        try:
            msg = json.loads(value.to_string())
        except Exception:
            return
        if msg.get("type") == "quit":
            self.quit_all()
        elif msg.get("type") == "saved":
            self.apply_config(force=True)


def main():
    background = "--background" in sys.argv
    argv = [a for a in sys.argv if a not in ("--background", "--debug")]
    return EdgeDeck(background).run(argv)


if __name__ == "__main__":
    sys.exit(main())
