#!/usr/bin/env python3
"""Make docs/images/social-preview.png (1280x640), the picture GitHub shows when the repo link is shared.

Needs Pillow. Run from the repo root: python3 tools/social-preview.py
Upload the result in the repo's Settings -> General -> Social preview.
"""
import os
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H = 1280, 640
FONTS = "/usr/share/fonts/google-noto/"


def font(weight, size):
    for name in (f"NotoSans-{weight}.ttf", "NotoSans-Regular.ttf"):
        p = os.path.join(FONTS, name)
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default(size)


# Background: deep navy with two soft colour glows, like the panel's Aurora theme.
img = Image.new("RGB", (W, H), (9, 12, 24))
glow = Image.new("RGB", (W, H), (0, 0, 0))
g = ImageDraw.Draw(glow)
g.ellipse((-200, -260, 620, 380), fill=(40, 70, 170))
g.ellipse((760, 260, 1500, 900), fill=(120, 40, 150))
glow = glow.filter(ImageFilter.GaussianBlur(160))
img = Image.blend(img, glow, 0.55)
d = ImageDraw.Draw(img)

# Title and tagline.
d.text((64, 34), "EdgeDeck", font=font("Bold", 72), fill=(245, 247, 255))
d.text((68, 126), "Turn a touch screen into a control panel for your Linux desktop",
       font=font("Regular", 29), fill=(190, 200, 225))

# The panel screenshot, with rounded corners, a thin frame and a shadow.
shot = Image.open("docs/images/panel.webp").convert("RGB")
sw = W - 2 * 56
sh = round(shot.height * sw / shot.width)
shot = shot.resize((sw, sh), Image.LANCZOS)
x, y = 56, 190
r = 18
mask = Image.new("L", (sw, sh), 0)
ImageDraw.Draw(mask).rounded_rectangle((0, 0, sw - 1, sh - 1), r, fill=255)
shadow = Image.new("L", (W, H), 0)
ImageDraw.Draw(shadow).rounded_rectangle((x, y + 14, x + sw, y + sh + 14), r, fill=170)
shadow = shadow.filter(ImageFilter.GaussianBlur(22))
img.paste((0, 0, 0), (0, 0), shadow)
img.paste(shot, (x, y), mask)
d = ImageDraw.Draw(img)
d.rounded_rectangle((x - 1, y - 1, x + sw, y + sh), r, outline=(90, 105, 150), width=2)

# A row of chips under the screenshot.
chips = ["System monitor", "Media", "Plugins", "Themes", "Touch-friendly", "Flatpak", "Free & open source"]
cf = font("SemiBold", 22)
cx, cy = 56, y + sh + 26
for c in chips:
    tw = d.textlength(c, font=cf)
    d.rounded_rectangle((cx, cy, cx + tw + 32, cy + 42), 21, fill=(28, 34, 58), outline=(70, 82, 125))
    d.text((cx + 16, cy + 7), c, font=cf, fill=(215, 222, 245))
    cx += tw + 32 + 12

out = "docs/images/social-preview.png"
img.save(out, optimize=True)
print(out, os.path.getsize(out), "bytes")
