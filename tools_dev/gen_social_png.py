"""Writes docs/images/social.png (1280x640), the picture GitHub shows when the repository is linked
(Settings > Social preview). Needs Pillow. Run: python tools_dev/gen_social_png.py"""
import json
import os
import sys

from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
W, H = 1280, 640
TITLE = "Game-Dev-Verify"
BG, FG, MUTED, GREEN, RED = (13, 17, 23), (230, 237, 243), (139, 148, 158), (126, 231, 135), (255, 123, 114)


def font(names, size):
    dirs = [os.path.join(os.environ.get("WINDIR", "C:/Windows"), "Fonts"), "/usr/share/fonts/truetype/dejavu", "/Library/Fonts"]
    for n in names:
        for d in dirs:
            p = os.path.join(d, n)
            if os.path.exists(p):
                return ImageFont.truetype(p, size)
    return ImageFont.load_default(size)


def version():
    """The release this picture is for: the first numbered section of CHANGELOG.md."""
    import re
    m = re.search(r"^## (\d+\.\d+\.\d+)", open(os.path.join(ROOT, "CHANGELOG.md"), encoding="utf-8").read(), re.M)
    return "v" + m.group(1) if m else ""


def main():
    bold = lambda s: font(["segoeuib.ttf", "DejaVuSans-Bold.ttf", "Arial Bold.ttf"], s)
    reg = lambda s: font(["segoeui.ttf", "DejaVuSans.ttf", "Arial.ttf"], s)
    mono = lambda s: font(["consola.ttf", "DejaVuSansMono.ttf", "Menlo.ttc"], s)
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    for y in range(H):  # a faint glow from the top left
        t = max(0.0, 1 - y / H)
        d.line([(0, y), (W, y)], fill=(int(13 + 10 * t), int(17 + 14 * t), int(23 + 22 * t)))
    icon = Image.open(os.path.join(ROOT, "docs", "images", "icon.png")).convert("RGBA").resize((150, 150), Image.LANCZOS)
    img.paste(icon, (80, 78), icon)
    d.text((262, 86), TITLE, font=bold(76), fill=FG)
    d.text((266, 184), "AI agents can write your game. They can't see it.", font=reg(32), fill=MUTED)
    d.text((80, 270), "Checks that look inside the running engine and answer with numbers.", font=reg(30), fill=FG)

    runs = {e: json.load(open(os.path.join(ROOT, "tests", "planted", e + ".json"), encoding="utf-8")) for e in ("godot", "unity", "unreal")}
    bugs = sum(sum(sum(r["fails"].values()) for r in v) for v in runs.values())
    x = 80
    for name, colour in (("Godot 4.7+", (71, 140, 191)), ("Unity 6", (200, 208, 216)), ("Unreal 5.9", (201, 166, 255))):
        w = d.textlength(name, font=bold(30)) + 48
        d.rounded_rectangle([x, 340, x + w, 396], radius=28, outline=colour, width=3)
        d.text((x + 24, 346), name, font=bold(30), fill=colour)
        x += w + 20

    lines = [("level  ", "FAIL", " door_clearance: 0.42 m for a 0.6 m body"), ("anim   ", "FAIL", " held_through_body: the rifle 0.11 m in the chest"),
             ("coop   ", "FAIL", " coop_desync: client1 painted 0, the host 1"), ("fit    ", "pass", " in the hand, pointing forward")]
    y = 432
    d.rounded_rectangle([80, y - 14, W - 80, y + 4 * 34 + 6], radius=14, fill=(22, 27, 34))
    for name, verdict, rest in lines:
        d.text((104, y), name, font=mono(24), fill=FG)
        vx = 104 + d.textlength(name, font=mono(24))
        d.text((vx, y), verdict, font=mono(24), fill=RED if verdict == "FAIL" else GREEN)
        d.text((vx + d.textlength(verdict, font=mono(24)), y), rest, font=mono(24), fill=MUTED)
        y += 34
    stat = "43 checks · 27 skills · %d planted bugs caught · MIT" % bugs
    d.text(((W - d.textlength(stat, font=reg(24))) / 2, 596), stat, font=reg(24), fill=MUTED)
    tag = version()
    if tag:  # a pill after the title
        tx = 262 + d.textlength(TITLE, font=bold(76)) + 28
        tw = d.textlength(tag, font=bold(28)) + 40
        d.rounded_rectangle([tx, 116, tx + tw, 164], radius=24, fill=(46, 160, 67))
        d.text((tx + 20, 119), tag, font=bold(28), fill=(255, 255, 255))
    out = os.path.join(ROOT, "docs", "images", "social.png")
    img.save(out, optimize=True)
    print("wrote", out)


if __name__ == "__main__":
    sys.exit(main())
