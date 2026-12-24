#!/usr/bin/env python3
"""Screenshots for the docs, from the browser demo (sample data only), drawn by WebKit like the panel.

Each shot opens the page at an exact size, runs its steps (JavaScript, with pauses), and saves what WebKit
drew: no window edges, nothing cut off; "full" saves the whole page however tall it is (the settings page).
Frames for an animation: a shot with "frames" saves that many pictures, one every "every" seconds.

Run inside the GNOME runtime (it has GTK 4 and WebKit):
  flatpak run --share=network --socket=wayland --socket=fallback-x11 --device=dri --filesystem=home \\
    --command=python3 org.gnome.Platform//51 tools/demo/shoot.py shots.json
shots.json: [{"url", "out", "w": 2560, "h": 720, "wait": 4, "steps": [[seconds, "js"], ...], "full": false,
             "frames": 0, "every": 0.1, "pipe": "a FIFO for raw frames (optional)", "start": seconds, "zoom": 1, "script": "js run first on every page (optional)"}]"""
import json
import os
import sys

import gi
gi.require_version("Gtk", "4.0")
gi.require_version("WebKit", "6.0")
from gi.repository import Gio, GLib, Gtk, WebKit  # noqa: E402


class Shooter(Gtk.Application):
    def __init__(self, shots):
        super().__init__(application_id="io.github.karaborg.EdgeDeck.Shoot", flags=Gio.ApplicationFlags.NON_UNIQUE)
        self.shots, self.i = shots, -1

    def do_activate(self):
        self.win = Gtk.Window(decorated=False)
        self.ucm = WebKit.UserContentManager()
        self.view = WebKit.WebView(user_content_manager=self.ucm)
        s = self.view.get_settings()
        s.set_media_playback_requires_user_gesture(False)
        s.set_hardware_acceleration_policy(WebKit.HardwareAccelerationPolicy.ALWAYS)
        self.win.set_child(self.view)
        self.hold()
        self.next()

    def next(self):
        self.i += 1
        if self.i >= len(self.shots):
            self.release(); self.quit()
            return
        sh = self.shots[self.i]
        self.win.set_default_size(sh.get("w", 2560), sh.get("h", 720))
        self.win.set_size_request(sh.get("w", 2560), sh.get("h", 720))
        self.win.present()
        self.ucm.remove_all_scripts()
        if sh.get("script"):
            self.ucm.add_script(WebKit.UserScript.new(sh["script"], WebKit.UserContentInjectedFrames.TOP_FRAME,
                                                      WebKit.UserScriptInjectionTime.START, None, None))
        self.view.set_zoom_level(sh.get("zoom", 1))  # zoom 0.5 in a half-size window: the same layout, smaller pictures
        self.view.load_uri(sh["url"])
        t = sh.get("wait", 4)
        for at, js in sh.get("steps", []):
            t += at
            GLib.timeout_add(int(t * 1000), lambda js=js: self.view.evaluate_javascript(js, -1, None, None, None, None, None) and False)
        start = sh["start"] if "start" in sh else t + sh.get("settle", 1.2)  # frames can start while the steps still run
        GLib.timeout_add(int(start * 1000), lambda: self.capture(sh, 0) and False)

    def capture(self, sh, n):
        region = WebKit.SnapshotRegion.FULL_DOCUMENT if sh.get("full") else WebKit.SnapshotRegion.VISIBLE
        frames = sh.get("frames", 0)
        out = sh["out"] if not frames else sh["out"] % n

        def done(view, res):
            try:
                tex = view.get_snapshot_finish(res)
                os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
                if sh.get("pipe"):  # frames as raw RGBA into a pipe (ffmpeg reads it); far quicker than writing pictures
                    from gi.repository import Gdk
                    if not getattr(self, "pipe", None):
                        self.pipe = open(sh["pipe"], "wb")
                    d = Gdk.TextureDownloader.new(tex)
                    d.set_format(Gdk.MemoryFormat.R8G8B8A8)
                    data, stride = d.download_bytes()
                    self.pipe.write(data.get_data())
                    if n + 1 >= frames:
                        self.pipe.close(); self.pipe = None
                else:
                    tex.save_to_png(out)
                print("saved", out, tex.get_width(), "x", tex.get_height(), f"at {GLib.get_monotonic_time() / 1e6:.3f}", flush=True)
            except GLib.Error as e:
                print("failed", out, e.message, flush=True)
            if frames and n + 1 < frames:
                GLib.timeout_add(int(sh.get("every", 0.1) * 1000), lambda: self.capture(sh, n + 1) and False)
            else:
                self.next()
        self.view.get_snapshot(region, WebKit.SnapshotOptions.NONE, None, done)


if __name__ == "__main__":
    Shooter(json.load(open(sys.argv[1]))).run([])
