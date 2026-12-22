"""Discord: when you open it on the panel, start the Discord app on this computer in the background (minimized),
so voice channels work there; the panel itself shows Discord's web app for chats and channels."""
import os
import secrets
import shutil
import subprocess
import tempfile
import threading
import time

FLATPAKS = ("com.discordapp.Discord", "com.discordapp.DiscordCanary", "dev.vencord.Vesktop")
MINIMIZE_JS = """for (const w of workspace.windowList()) {
  const c = String(w.resourceClass) + " " + String(w.desktopFileName);
  if (/discord|vesktop/i.test(c)) w.minimized = true;
}"""


def _running():
    for pid in os.listdir("/proc"):
        if pid.isdigit():
            try:
                with open(f"/proc/{pid}/comm") as f:
                    name = f.read().strip().lower()
            except OSError:
                continue
            if name in ("discord", "discordcanary", "vesktop"):
                return True
    return False


def _command():
    for app in FLATPAKS:
        for base in ("/var/lib/flatpak", os.path.expanduser("~/.local/share/flatpak")):
            if os.path.isdir(os.path.join(base, "app", app)):
                return ["flatpak", "run", app, "--start-minimized"]
    exe = shutil.which("discord") or shutil.which("Discord") or shutil.which("vesktop")
    return [exe, "--start-minimized"] if exe else None


def _minimize_soon():
    """Discord usually honours --start-minimized; on KDE Plasma, make sure its window ends up minimized anyway."""
    bus = ["busctl", "--user", "call", "org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting"]
    fd, path = tempfile.mkstemp(prefix="edgedeck-discord-", suffix=".js")
    with os.fdopen(fd, "w") as f:
        f.write(MINIMIZE_JS)
    try:
        for wait in (3, 3, 4, 5):
            time.sleep(wait)
            name = f"edgedeck-discord-{secrets.token_hex(4)}"
            try:
                subprocess.run(bus + ["loadScript", "ss", path, name], capture_output=True, timeout=3)
                subprocess.run(bus + ["start"], capture_output=True, timeout=3)
                time.sleep(0.3)
                subprocess.run(bus + ["unloadScript", "s", name], capture_output=True, timeout=3)
            except (OSError, subprocess.SubprocessError):
                return
    finally:
        os.remove(path)


def handle(action, payload, ctx):
    if action == "app":
        if _running():
            return {"app": "running"}
        cmd = _command()
        if not cmd:
            return {"app": "missing"}
        subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        threading.Thread(target=_minimize_soon, daemon=True).start()
        return {"app": "started"}
    raise ValueError("unknown action")
