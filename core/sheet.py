"""Render sheets for Unity and Unreal (Godot's is sheet/ in the addon): the engine renders dead-on front, side and
top orthographic views of each subject and writes reports/gv/sheet_raw.json with the cameras, the subject's bounds,
its bones and its named points; this draws the bounds, bones, points, title and size on the views, puts them side by
side and saves reports/gv/sheet_<subject>[_<clip>].png, as Godot's sheet does.

sheet_raw.json: {"unit": metres per unit, "findings": [...], "subjects": [{"name", "scene", "clip", "box": [[min], [max]],
  "bones": [[[x, y, z], [x, y, z]], ...], "points": {"label": [x, y, z]},
  "views": [{"name": "front", "png": path, "centre": [..], "right": [..], "up": [..], "span": world width, "px": 512}]}]}
"""
import json
import os

import png
import report as core_report

F = core_report.finding

GLYPHS = {
    "0": "01110 10001 10011 10101 11001 10001 01110", "1": "00100 01100 00100 00100 00100 00100 01110",
    "2": "01110 10001 00001 00010 00100 01000 11111", "3": "11111 00010 00100 00010 00001 10001 01110",
    "4": "00010 00110 01010 10010 11111 00010 00010", "5": "11111 10000 11110 00001 00001 10001 01110",
    "6": "00110 01000 10000 11110 10001 10001 01110", "7": "11111 00001 00010 00100 01000 01000 01000",
    "8": "01110 10001 10001 01110 10001 10001 01110", "9": "01110 10001 10001 01111 00001 00010 01100",
    "A": "01110 10001 10001 11111 10001 10001 10001", "B": "11110 10001 10001 11110 10001 10001 11110",
    "C": "01110 10001 10000 10000 10000 10001 01110", "D": "11100 10010 10001 10001 10001 10010 11100",
    "E": "11111 10000 10000 11110 10000 10000 11111", "F": "11111 10000 10000 11110 10000 10000 10000",
    "G": "01110 10001 10000 10111 10001 10001 01111", "H": "10001 10001 10001 11111 10001 10001 10001",
    "I": "01110 00100 00100 00100 00100 00100 01110", "J": "00111 00010 00010 00010 00010 10010 01100",
    "K": "10001 10010 10100 11000 10100 10010 10001", "L": "10000 10000 10000 10000 10000 10000 11111",
    "M": "10001 11011 10101 10101 10001 10001 10001", "N": "10001 10001 11001 10101 10011 10001 10001",
    "O": "01110 10001 10001 10001 10001 10001 01110", "P": "11110 10001 10001 11110 10000 10000 10000",
    "Q": "01110 10001 10001 10001 10101 10010 01101", "R": "11110 10001 10001 11110 10100 10010 10001",
    "S": "01111 10000 10000 01110 00001 00001 11110", "T": "11111 00100 00100 00100 00100 00100 00100",
    "U": "10001 10001 10001 10001 10001 10001 01110", "V": "10001 10001 10001 10001 10001 01010 00100",
    "W": "10001 10001 10001 10101 10101 10101 01010", "X": "10001 10001 01010 00100 01010 10001 10001",
    "Y": "10001 10001 10001 01010 00100 00100 00100", "Z": "11111 00001 00010 00100 01000 10000 11111",
    " ": "00000 00000 00000 00000 00000 00000 00000", ".": "00000 00000 00000 00000 00000 01100 01100",
    ",": "00000 00000 00000 00000 01100 00100 01000", "-": "00000 00000 00000 11111 00000 00000 00000",
    "_": "00000 00000 00000 00000 00000 00000 11111", "(": "00010 00100 01000 01000 01000 00100 00010",
    ")": "01000 00100 00010 00010 00010 00100 01000", ":": "00000 01100 01100 00000 01100 01100 00000",
    "/": "00001 00001 00010 00100 01000 10000 10000",
}

YELLOW, CYAN, RED, PINK, WHITE = (255, 204, 26), (102, 230, 255), (255, 51, 77), (255, 102, 128), (255, 255, 255)


class Canvas:
    def __init__(self, w, h, rows):
        self.w, self.h, self.rows = w, h, rows

    def dot(self, x, y, c):
        x, y = int(round(x)), int(round(y))
        if 0 <= x < self.w and 0 <= y < self.h:
            self.rows[y][x * 4:x * 4 + 4] = bytes((c[0], c[1], c[2], 255))

    def disc(self, x, y, r, c):
        for dy in range(-r, r + 1):
            for dx in range(-r, r + 1):
                if dx * dx + dy * dy <= r * r:
                    self.dot(x + dx, y + dy, c)

    def line(self, a, b, c, width=1):
        steps = int(max(abs(b[0] - a[0]), abs(b[1] - a[1]), 1))
        if steps > 20000:
            return  # a point far off the picture
        for i in range(steps + 1):
            t = i / steps
            x, y = a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t
            if width <= 1:
                self.dot(x, y, c)
            else:
                self.disc(x, y, width // 2, c)

    def rect(self, x0, y0, x1, y1, c, width=2):
        for a, b in (((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)), ((x1, y1), (x0, y1)), ((x0, y1), (x0, y0))):
            self.line(a, b, c, width)

    def text(self, x, y, s, c, scale=2):
        for ch in s.upper():
            rows = GLYPHS.get(ch, GLYPHS[" "]).split()
            for ry, bits in enumerate(rows):
                for rx, bit in enumerate(bits):
                    if bit == "1":
                        for sy in range(scale):
                            for sx in range(scale):
                                self.dot(x + rx * scale + sx, y + ry * scale + sy, c)
            x += 6 * scale


def dot3(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def project(p, view):
    c, span, px = view["centre"], float(view["span"]), int(view.get("px", 512))
    d = (p[0] - c[0], p[1] - c[1], p[2] - c[2])
    return ((dot3(d, view["right"]) / span + 0.5) * px, (0.5 - dot3(d, view["up"]) / span) * px)


def draw_view(view, subject, unit, title):
    w, h, rows = png.read(view["png"])
    canvas = Canvas(w, h, rows)
    lo, hi = subject["box"]
    corners = [(x, y, z) for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])]
    pts = [project(p, view) for p in corners]
    canvas.rect(min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts), YELLOW)
    for a, b in subject.get("bones", []):
        canvas.line(project(a, view), project(b, view), CYAN, 3)
    for label, p in subject.get("points", {}).items():
        x, y = project(p, view)
        canvas.disc(x, y, 5, RED)
        canvas.text(x + 8, y - 10, label, PINK)
    size = [(hi[i] - lo[i]) * unit for i in range(3)]
    vw = sum(abs(size[i] * view["right"][i]) for i in range(3))
    vh = sum(abs(size[i] * view["up"][i]) for i in range(3))
    canvas.text(8, 8, "%s %s" % (title, view["name"]), WHITE)
    canvas.text(8, h - 24, "%.2f X %.2f M  BOX %.2f X %.2f X %.2f" % (vw, vh, size[0], size[1], size[2]), YELLOW)
    return w, h, canvas.rows


def main(project_dir, config_path=None):
    config = json.load(open(os.path.join(project_dir, config_path), encoding="utf-8")) if config_path else {}
    folder = os.path.join(project_dir, "reports", "gv")
    raw_path = os.path.join(folder, "sheet_raw.json")
    if not os.path.exists(raw_path):
        print("  the engine wrote no sheet_raw.json")
        print("SHEET NOT RUN")
        return 2
    with open(raw_path, encoding="utf-8") as fh:
        raw = json.load(fh)
    unit = float(raw.get("unit", 1.0))
    res = {"count": 0, "findings": list(raw.get("findings", [])), "lines": [], "data": {"sheets": []}}
    for subject in raw.get("subjects", []):
        name = subject["name"] + (("_" + subject["clip"].rsplit("/", 1)[-1]) if subject.get("clip") else "")
        lo, hi = subject["box"]
        size = "(%s)" % ", ".join("%.2f" % ((hi[i] - lo[i]) * unit) for i in range(3))
        views = [v for v in subject.get("views", []) if os.path.exists(v.get("png", ""))]
        if len(views) < len(subject.get("views", [])) or not views:
            res["lines"].append("%s  size %s m  not rendered%s" % (subject["scene"], size, (": " + raw["why"]) if raw.get("why") else ""))
            res["count"] += 1
            continue
        title = subject["scene"].rsplit("/", 1)[-1] + ((" " + subject["clip"].rsplit("/", 1)[-1]) if subject.get("clip") else "")
        pics = [draw_view(v, subject, unit, title) for v in views]
        h = max(p[1] for p in pics)
        w = sum(p[0] for p in pics)
        sheet = [bytearray(b"\x1f\x1f\x24\xff" * w) for _ in range(h)]
        x = 0
        for pw, ph, rows in pics:
            for y in range(ph):
                sheet[y][x * 4:(x + pw) * 4] = rows[y]
            x += pw
        out = os.path.join(folder, "sheet_%s.png" % name)
        png.write(out, w, h, sheet)
        for v in views:
            try:
                os.remove(v["png"])
            except OSError:
                pass
        res["lines"].append("%s  size %s m  %s" % (subject["scene"], size, os.path.abspath(out)))
        res["data"]["sheets"].append({"scene": subject["scene"], "clip": subject.get("clip", ""), "png": os.path.abspath(out)})
        res["count"] += 1
    res["looked_at"] = "Looked at %d subject(s)." % res["count"]
    return core_report.finish("sheet", res, config, os.path.join(folder, "sheet.md"))
