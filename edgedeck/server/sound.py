"""The popup sound. Played by this service (it runs on the host), so the Flatpak needs no audio permission.

A short chime ships in web/sounds/; the user can upload their own (MP3, Ogg, WAV, FLAC or Opus, up to
MAX_BYTES), kept in the config folder's sounds/. Played with the first of pw-play, paplay, ffplay or
gst-play that is installed and can play the file."""
import os
import shutil
import subprocess
import threading
import time

ROOT = os.path.dirname(os.path.abspath(__file__))
DEFAULT = os.path.join(ROOT, "web", "sounds", "chime.wav")
MAX_BYTES = 3 << 20
MAX_SECONDS = 8   # a long custom file is cut off here
TYPES = {"audio/mpeg": ".mp3", "audio/mp3": ".mp3", "audio/ogg": ".ogg", "audio/wav": ".wav", "audio/x-wav": ".wav",
         "audio/wave": ".wav", "audio/flac": ".flac", "audio/x-flac": ".flac", "audio/opus": ".opus"}

_last, _lock = 0.0, threading.Lock()


def folder(config_dir):
    return os.path.join(config_dir, "sounds")


def sniff(data):
    """The file type from its first bytes, or None: the upload's own Content-Type isn't trusted."""
    if data[:3] == b"ID3" or (len(data) > 1 and data[0] == 0xFF and data[1] & 0xE0 == 0xE0):
        return ".mp3"
    if data[:4] == b"OggS":
        return ".opus" if b"OpusHead" in data[:64] else ".ogg"
    if data[:4] == b"RIFF" and data[8:12] == b"WAVE":
        return ".wav"
    if data[:4] == b"fLaC":
        return ".flac"
    return None


def save_upload(config_dir, data):
    """Store an uploaded sound; returns its path. Older uploads are removed."""
    if not 0 < len(data) <= MAX_BYTES:
        raise ValueError("pick a sound file under 3 MB")
    ext = sniff(data)
    if not ext:
        raise ValueError("that isn't an MP3, Ogg, WAV, FLAC or Opus file")
    d = folder(config_dir)
    os.makedirs(d, exist_ok=True)
    for old in os.listdir(d):
        if old.startswith("custom-"):
            try:
                os.remove(os.path.join(d, old))
            except OSError:
                pass
    dest = os.path.join(d, f"custom-{int(time.time())}{ext}")
    with open(dest, "wb") as f:
        f.write(data)
    os.chmod(dest, 0o600)
    return dest


def chosen(cfg, config_dir):
    """The file to play: the user's own if it's set and still in our sounds folder, else the chime."""
    p = os.path.realpath(os.path.expanduser(str(cfg.get("alert_sound_file") or "")))
    if p and p.startswith(os.path.realpath(folder(config_dir)) + os.sep) and os.path.isfile(p):
        return p
    return DEFAULT


def _commands(path, vol):
    v = max(0.0, min(1.0, vol / 100))
    if shutil.which("pw-play"):
        yield ["pw-play", "--volume", f"{v:.2f}", path]
    if shutil.which("paplay"):
        yield ["paplay", f"--volume={int(v * 65536)}", path]
    if shutil.which("ffplay"):
        yield ["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet", "-volume", str(int(v * 100)), path]
    if shutil.which("gst-play-1.0"):
        yield ["gst-play-1.0", "--no-interactive", "-q", f"--volume={v:.2f}", path]


def _run(path, vol):
    for cmd in _commands(path, vol):
        try:
            p = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError:
            continue
        try:
            if p.wait(timeout=MAX_SECONDS) == 0:
                return
        except subprocess.TimeoutExpired:
            p.kill()
            return
        # this player can't read the file (pw-play/paplay without MP3 support): try the next one


def play(cfg, config_dir, test=False):
    """Play the popup sound in the background. At most one every 2 seconds, so a burst of popups is one chime."""
    global _last
    if not test and not cfg.get("alert_sound", True):
        return False
    with _lock:
        now = time.monotonic()
        if now - _last < 2:
            return False
        _last = now
    vol = cfg.get("alert_volume", 60)
    vol = vol if isinstance(vol, (int, float)) else 60
    threading.Thread(target=_run, args=(chosen(cfg, config_dir), vol), daemon=True).start()
    return True
