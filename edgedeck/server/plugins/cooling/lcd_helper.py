"""EdgeDeck's pump-screen helper. Runs with liquidctl's own Python (it needs liquidctl and Pillow), keeps the
cooler open, and takes one JSON command per line on stdin:

  {"cmd": "gauge", "cpu": 52, "gpu": 47, "liquid": 31.5}   draw the CPU / GPU dial and show it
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
from PIL import Image, ImageDraw, ImageFont, ImageSequence

FONTS = ("/usr/share/fonts/google-noto/NotoSans-Bold.ttf", "/usr/share/fonts/noto/NotoSans-Bold.ttf",
         "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf", "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf",
         "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/dejavu-sans-fonts/DejaVuSans-Bold.ttf")
TMP = os.path.join(tempfile.gettempdir(), f"edgedeck-lcd-{os.getuid()}")
os.makedirs(TMP, mode=0o700, exist_ok=True)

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


def dial(cpu, gpu, liquid):
    """A round dial like NZXT's: the left half for the CPU, the right half for the GPU, filled by temperature."""
    s = 3  # drawn larger, then scaled down: smooth edges
    img = Image.new("RGB", (W * s, H * s), (0, 0, 0))
    d = ImageDraw.Draw(img)
    box = (6 * s, 6 * s, W * s - 6 * s, H * s - 6 * s)
    ring = 13 * s
    gap = 4
    for frac_t, left, base in ((cpu, True, (94, 234, 212)), (gpu, False, (167, 139, 250))):
        lo, hi = (90 + gap, 270 - gap) if left else (-90 + gap, 90 - gap)
        d.arc(box, lo, hi, fill=(38, 40, 50), width=ring)
        if frac_t is not None:
            f = max(0.0, min(1.0, frac_t / 100))
            span = (hi - lo) * f
            if span > 0.5:
                if left:
                    d.arc(box, lo, lo + span, fill=colour(frac_t, base), width=ring)
                else:
                    d.arc(box, hi - span, hi, fill=colour(frac_t, base), width=ring)
    cx, cy = W * s // 2, H * s // 2
    d.line((cx, cy - 58 * s, cx, cy + 42 * s), fill=(50, 54, 66), width=2 * s)
    big, small, tiny = font(62 * s), font(17 * s), font(15 * s)
    for value, label, x, base in ((cpu, "CPU", cx - 52 * s, (94, 234, 212)), (gpu, "GPU", cx + 52 * s, (167, 139, 250))):
        d.text((x, cy - 46 * s), label, font=small, fill=base, anchor="mm")
        txt = "--" if value is None else str(int(round(value)))
        d.text((x, cy + 4 * s), txt, font=big, fill=(240, 243, 250), anchor="mm")
        d.text((x, cy + 40 * s), "°C", font=tiny, fill=(150, 156, 172), anchor="mm")
    if liquid is not None:
        d.text((cx, cy + 74 * s), f"LIQUID {liquid:.0f}°", font=tiny, fill=(120, 190, 255), anchor="mm")
    return img.resize((W, H), Image.LANCZOS)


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
            p = os.path.join(TMP, f"f{i}.png")
            fr.convert("RGB").resize((W, H)).save(p)
            frames.append((dev._prepare_static_file_rgb16(p, dev.orientation), max(0.04, (fr.info.get("duration") or 80) / 1000)))
            os.remove(p)
    if not frames:
        return
    while anim["gen"] == gen:
        for data, wait in frames:
            if anim["gen"] != gen:
                return
            t = time.monotonic()
            with lock:
                dev._send_2023_data_fw2(data, [0x06, 0x0, 0x0, 0x0] + list(len(data).to_bytes(4, "little")))
            time.sleep(max(0.0, wait - (time.monotonic() - t)))


def run(c):
    cmd = c.get("cmd")
    with lock:
        if cmd == "gauge":
            show_image(dial(c.get("cpu"), c.get("gpu"), c.get("liquid")))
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
        stop_anim()  # any command ends a GIF that's playing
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
try:
    dev.disconnect()
except Exception:
    pass
