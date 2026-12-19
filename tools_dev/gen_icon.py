"""Writes docs/images/icon.png (256x256): a magnifying glass with measuring ticks round its rim and a green check
in the lens (it looks inside and measures), drawn at 4x and scaled down. Run: python tools_dev/gen_icon.py"""
import math
import os

from PIL import Image, ImageDraw

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
S = 1024


def main():
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, S - 1, S - 1], radius=220, fill=(24, 29, 37))
    d.rounded_rectangle([18, 18, S - 19, S - 19], radius=204, outline=(44, 52, 64), width=10)
    cx, cy, r = 430, 430, 255
    # the handle, down to the right
    a = math.radians(45)
    ux, uy = math.cos(a), math.sin(a)
    px, py = -uy, ux
    def bar(t0, t1, w, fill):
        pts = [(cx + ux * t + px * s * w, cy + uy * t + py * s * w) for t, s in ((t0, -1), (t1, -1), (t1, 1), (t0, 1))]
        d.polygon(pts, fill=fill)
    bar(r + 20, r + 110, 46, (150, 160, 172))
    bar(r + 100, r + 400, 64, (71, 140, 191))
    bar(r + 100, r + 400, 22, (96, 166, 216))
    tip = (cx + ux * (r + 400), cy + uy * (r + 400))
    d.ellipse([tip[0] - 64, tip[1] - 64, tip[0] + 64, tip[1] + 64], fill=(71, 140, 191))
    # the lens: glass, a steel rim, ticks like a dial
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(34, 48, 62))
    d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=(200, 210, 220), width=46)
    for k in range(24):
        t = math.radians(k * 15)
        inner = r - (88 if k % 6 == 0 else 62)
        d.line([(cx + math.cos(t) * (r - 30), cy + math.sin(t) * (r - 30)), (cx + math.cos(t) * inner, cy + math.sin(t) * inner)],
               fill=(110, 126, 142), width=12 if k % 6 == 0 else 7)
    d.arc([cx - r + 60, cy - r + 60, cx + r - 60, cy + r - 60], 200, 250, fill=(90, 112, 134), width=16)
    # the check in the lens
    pts = [(cx - 105, cy + 5), (cx - 30, cy + 85), (cx + 115, cy - 75)]
    d.line(pts, fill=(63, 185, 80), width=62, joint="curve")
    for x, y in (pts[0], pts[2]):
        d.ellipse([x - 31, y - 31, x + 31, y + 31], fill=(63, 185, 80))
    out = os.path.join(ROOT, "docs", "images", "icon.png")
    img.resize((256, 256), Image.LANCZOS).save(out, optimize=True)
    print("wrote", out)


if __name__ == "__main__":
    main()
