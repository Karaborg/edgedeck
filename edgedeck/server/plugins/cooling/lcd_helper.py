"""EdgeDeck's pump-screen helper. Runs with liquidctl's own Python (it needs liquidctl and Pillow), keeps the
cooler open, and takes one JSON command per line on stdin:

  {"cmd": "gauge", "cpu": 52, "gpu": 47, "liquid": 31.5, "cpu_load": 12, "gpu_load": 3}   the CPU / GPU dial: new values
                                                         glide in over a few frames; nothing is drawn while nothing moves
  {"cmd": "gif", "path": "..."}                            play an animated GIF (frame by frame on firmware 2.x)
  {"cmd": "static", "path": "..."}  {"cmd": "liquid"}  {"cmd": "brightness", "value": 80}  {"cmd": "orientation", "value": 90}

It answers "ok" or "err <why>" per command. Started and fed by backend.py; exits when stdin closes.
On Kraken 2023 firmware 2.x a "static" image goes straight to the screen's frame buffer (nothing is stored),
which is also how NZXT CAM plays animations: so the dial and GIF frames are sent the same way."""
import json
import os
import sys
import tempfile
import threading
import time

from liquidctl import find_liquidctl_devices
from PIL import Image, ImageDraw, ImageFont, ImageMath, ImageSequence

FONTS = ("/usr/share/fonts/google-noto/NotoSans-Bold.ttf", "/usr/share/fonts/noto/NotoSans-Bold.ttf",
         "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf", "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf",
         "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/dejavu-sans-fonts/DejaVuSans-Bold.ttf")
def _own_dir(path):
    """Our own private folder: not a link, owned by us, 0700 (another user could have made one first)."""
    try:
        os.mkdir(path, 0o700)
    except FileExistsError:
        pass
    st = os.lstat(path)
    import stat as _s
    if not _s.S_ISDIR(st.st_mode) or st.st_uid != os.getuid():
        return tempfile.mkdtemp(prefix="edgedeck-lcd-")
    os.chmod(path, 0o700)
    return path


TMP = _own_dir(os.path.join(tempfile.gettempdir(), f"edgedeck-lcd-{os.getuid()}"))

dev = next(iter(find_liquidctl_devices(match=sys.argv[1] if len(sys.argv) > 1 else "kraken")), None)
if dev is None:
    print("err no cooler found", flush=True)
    sys.exit(1)
dev.connect()
try:
    dev.initialize(direct_access=True)
except Exception:
    pass
W, H = getattr(dev, "lcd_resolution", (240, 240))
lock = threading.Lock()
anim = {"gen": 0, "thread": None}


def stop_anim():
    """Stop a GIF that's playing and wait for its last frame, so the next command's answer isn't mixed up."""
    anim["gen"] += 1
    t = anim["thread"]
    if t and t.is_alive():
        t.join(timeout=3)
    anim["thread"] = None


def fw2():
    try:
        if dev.device.product_id != 0x300E:
            return False
        dev._get_fw_version()
        return dev._fw[0] == 2
    except Exception:
        return False


FW2 = fw2()


def font(size):
    for f in FONTS:
        if os.path.exists(f):
            return ImageFont.truetype(f, size)
    return ImageFont.load_default(size)


def colour(t, base):
    if t is None:
        return (90, 90, 100)
    if t >= 85:
        return (248, 113, 113)
    if t >= 72:
        return (251, 146, 60)
    return base


_bg = {}
FONT_CACHE = {}


def _font(size):
    if size not in FONT_CACHE:
        FONT_CACHE[size] = font(size)
    return FONT_CACHE[size]


S = 2  # drawn at twice the size, then scaled down: smooth edges


def _background():
    """What never changes (the empty rings, the labels), drawn once."""
    if "img" in _bg:
        return _bg["img"]
    img = Image.new("RGB", (W * S, H * S), (0, 0, 0))
    d = ImageDraw.Draw(img)
    for lo, hi in ((94, 266), (-86, 86)):
        d.arc(_box(6), lo, hi, fill=(38, 40, 50), width=13 * S)
        d.arc(_box(24), lo, hi, fill=(26, 28, 36), width=4 * S)
    cx, cy = W * S // 2, H * S // 2
    d.line((cx, cy - 58 * S, cx, cy + 40 * S), fill=(50, 54, 66), width=2 * S)
    for label, x, base in (("CPU", cx - 52 * S, (94, 234, 212)), ("GPU", cx + 52 * S, (167, 139, 250))):
        d.text((x, cy - 46 * S), label, font=_font(17 * S), fill=base, anchor="mm")
    _bg["img"] = img
    return img


def _box(inset):
    return (inset * S, inset * S, W * S - inset * S, H * S - inset * S)


def dial(v):
    """A round dial like NZXT's: the left half for the CPU, the right half for the GPU, filled by temperature; the
    thin inner rings show how busy each is."""
    img = _background().copy()
    d = ImageDraw.Draw(img)
    cx, cy = W * S // 2, H * S // 2
    for t, load, left, base in ((v["cpu"], v["cpu_load"], True, (94, 234, 212)), (v["gpu"], v["gpu_load"], False, (167, 139, 250))):
        lo, hi = (94, 266) if left else (-86, 86)
        for value, inset, width, col, full in ((t, 6, 13, colour(t, base), 100), (load, 24, 4, tuple(int(c * .75) for c in base), 100)):
            if value is None:
                continue
            span = (hi - lo) * max(0.0, min(1.0, value / full))
            if span > 0.5:
                d.arc(_box(inset), *((lo, lo + span) if left else (hi - span, hi)), fill=col, width=width * S)
        x = cx - 52 * S if left else cx + 52 * S
        d.text((x, cy + 4 * S), "--" if t is None else str(int(round(t))), font=_font(62 * S), fill=(240, 243, 250), anchor="mm")
        d.text((x, cy + 40 * S), "°C" if load is None else f"°C · {int(round(load))}%", font=_font(14 * S), fill=(150, 156, 172), anchor="mm")
    if v["liquid"] is not None:
        d.text((cx, cy + 74 * S), f"LIQUID {v['liquid']:.1f}°", font=_font(15 * S), fill=(120, 190, 255), anchor="mm")
    return img.resize((W, H), Image.BILINEAR)


def rgb16(img):
    """The screen's pixel format (RGB565, high byte first), done by Pillow: a few ms instead of a Python loop."""
    img = img.convert("RGB").rotate(dev.orientation * -90) if getattr(dev, "orientation", 0) else img.convert("RGB")
    r, g, b = img.split()
    hi = ImageMath.lambda_eval(lambda a: (a["r"] & 0xF8) | (a["g"] >> 5), r=r, g=g).convert("L")
    lo = ImageMath.lambda_eval(lambda a: ((a["g"] << 3) & 0xE0) | (a["b"] >> 3), g=g, b=b).convert("L")
    return Image.merge("LA", (hi, lo)).tobytes()


def send_frame(data):
    dev._send_2023_data_fw2(data, [0x06, 0x0, 0x0, 0x0] + list(len(data).to_bytes(4, "little")))


KEYS = ("cpu", "gpu", "liquid", "cpu_load", "gpu_load")
gauge = {"on": False, "target": dict.fromkeys(KEYS), "shown": dict.fromkeys(KEYS), "thread": None, "first": True}


def _gauge_loop():
    """Up to 8 frames a second while values glide to their new numbers; nothing while they stand still."""
    while gauge["on"]:
        tgt, cur = gauge["target"], gauge["shown"]
        moving = False
        for k in KEYS:
            t = tgt[k]
            if t is None or cur[k] is None:
                moving |= cur[k] != t
                cur[k] = t
            elif abs(t - cur[k]) > 0.05:
                cur[k] += (t - cur[k]) * 0.35
                moving = True
            else:
                cur[k] = t
        if not FW2:  # other screens store each picture: only when a shown number changes, no gliding
            key = tuple(None if tgt[k] is None else round(tgt[k], 1 if k == "liquid" else 0) for k in KEYS)
            moving = key != gauge.get("key")
            gauge["key"] = key
            cur.update(tgt)
        if moving or gauge["first"]:
            img = dial(cur)
            with lock:
                if not gauge["on"]:
                    break
                if FW2 and not gauge["first"]:
                    send_frame(rgb16(img))
                else:
                    show_image(img)  # the first one the normal way (also reads the orientation)
                gauge["first"] = False
            if time.monotonic() - gauge.get("saved", 0) > 1:  # for EdgeDeck's preview
                img.save(os.path.join(TMP, "frame.png"))
                gauge["saved"] = time.monotonic()
            time.sleep(0.12 if FW2 else 2)
        else:
            time.sleep(0.25)


def set_gauge(c):
    for k in KEYS:
        v = c.get(k)
        gauge["target"][k] = float(v) if isinstance(v, (int, float)) else None
    if not gauge["on"]:
        gauge.update(on=True, first=True)
        gauge["thread"] = threading.Thread(target=_gauge_loop, daemon=True)
        gauge["thread"].start()


def stop_gauge():
    gauge["on"] = False
    t = gauge["thread"]
    if t and t.is_alive():
        t.join(timeout=3)
    gauge["thread"] = None


def show_image(img):
    path = os.path.join(TMP, "frame.png")
    img.save(path)
    dev.set_screen("lcd", "static", path)


def play(path, gen):
    """Frame by frame through the frame buffer (firmware 2.x), each frame for as long as the GIF says."""
    frames = []
    with Image.open(path) as g:
        for i, fr in enumerate(ImageSequence.Iterator(g)):
            if i >= 300:
                break
            frames.append((rgb16(fr.convert("RGB").resize((W, H))), max(0.04, (fr.info.get("duration") or 80) / 1000)))
    if not frames:
        return
    while anim["gen"] == gen:
        for data, wait in frames:
            if anim["gen"] != gen:
                return
            t = time.monotonic()
            with lock:
                send_frame(data)
            time.sleep(max(0.0, wait - (time.monotonic() - t)))


def run(c):
    cmd = c.get("cmd")
    if cmd == "gauge":
        set_gauge(c)
        return
    stop_gauge()
    with lock:
        try:  # replies to frames sent just before would be read as the answer to this command
            time.sleep(0.15)
            dev.device.clear_enqueued_reports()
        except Exception:
            pass
        if False:
            pass
        elif cmd == "static":
            dev.set_screen("lcd", "static", c["path"])
        elif cmd == "gif":
            if FW2:
                dev.set_screen("lcd", "static", c["path"])  # first frame at once (and reads the orientation)
                anim["thread"] = threading.Thread(target=play, args=(c["path"], anim["gen"]), daemon=True)
                anim["thread"].start()
            else:
                dev.set_screen("lcd", "gif", c["path"])
        elif cmd == "liquid":
            dev.set_screen("lcd", "liquid", None)
        elif cmd in ("brightness", "orientation"):
            dev.set_screen("lcd", cmd, int(c["value"]))
        else:
            raise ValueError("unknown command")


for line in sys.stdin:
    try:
        c = json.loads(line)
        if c.get("cmd") != "gauge" or anim["thread"]:
            stop_anim()  # any other command ends a GIF that's playing
        try:
            run(c)
        except ValueError:
            raise
        except Exception:
            time.sleep(0.4)  # a reply from the frame before got in the way: once more
            run(c)
        print("ok", flush=True)
    except Exception as ex:
        print("err " + str(ex).replace("\n", " ")[:200], flush=True)
anim["gen"] += 1
stop_gauge()
try:
    dev.disconnect()
except Exception:
    pass
