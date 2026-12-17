"""Accessibility check, for any engine: colour pairs under colour-blind vision, subtitle timing, and
colour-blind views of screenshots. Standard library only.

    python a11y.py PROJECT CONFIG.json [--out reports/gv/a11y.md]

Config:
  {"colors": [{"name": "teams", "colors": ["#d03030", "#30a030"], "min_delta": 15}],
   "images": ["verify/baselines/*.png"],            paths relative to the project (res:// allowed)
   "subtitles": [{"file": "subs/intro.srt", "max_cps": 17, "min_seconds": 1.0,
                  "max_line_chars": 42, "max_lines": 2}]}       .srt, .json [{start, end, text}] or .csv
Findings: a11y_colors (fail), a11y_sub_fast, a11y_sub_short, a11y_sub_long, a11y_sub_overlap (warn).
Writes the report (docs/report-format.md) and reports/gv/.last; exit 0 passed, 1 failed, 2 not run.
"""
import csv
import glob
import io
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import png  # noqa: E402

# Machado, Oliveira and Fernandes (2009), full severity, on linear RGB.
CVD = {
    "deuteranopia": (0.367322, 0.860646, -0.227968, 0.280085, 0.672501, 0.047413, -0.011820, 0.042940, 0.968881),
    "protanopia": (0.152286, 1.052583, -0.204868, 0.114503, 0.786281, 0.099216, -0.003882, -0.048116, 1.051998),
    "tritanopia": (1.255528, -0.076749, -0.178779, -0.078411, 0.930809, 0.147602, 0.004733, 0.691367, 0.303900),
}
KINDS = ("normal", "deuteranopia", "protanopia", "tritanopia")


def finding(check, level, fixer, text, node=""):
    return {"check": check, "level": level, "fixer": fixer, "text": text, "node": node}


def hex_rgb(h):
    h = h.strip().lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4))


def lin(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def srgb(c):
    c = min(max(c, 0.0), 1.0)
    return c * 12.92 if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055


def simulate(rgb, kind):
    if kind not in CVD:
        return rgb
    m = CVD[kind]
    r, g, b = (lin(c) for c in rgb)
    return (srgb(m[0] * r + m[1] * g + m[2] * b), srgb(m[3] * r + m[4] * g + m[5] * b), srgb(m[6] * r + m[7] * g + m[8] * b))


def lab(rgb):
    r, g, b = (lin(c) for c in rgb)
    x = (0.4124 * r + 0.3576 * g + 0.1805 * b) / 0.95047
    y = 0.2126 * r + 0.7152 * g + 0.0722 * b
    z = (0.0193 * r + 0.1192 * g + 0.9505 * b) / 1.08883
    f = lambda t: t ** (1 / 3) if t > 0.008856 else 7.787 * t + 16 / 116  # noqa: E731
    fx, fy, fz = f(x), f(y), f(z)
    return (116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz))


def delta(a, b):
    """CIE76 colour difference: about 2 is just noticeable; under 10 looks alike at a glance."""
    return sum((p - q) ** 2 for p, q in zip(lab(a), lab(b))) ** 0.5


def check_colors(name, colors, min_delta):
    out = []
    for i in range(len(colors)):
        for j in range(i + 1, len(colors)):
            a, b = hex_rgb(colors[i]), hex_rgb(colors[j])
            d, kind = min((delta(simulate(a, k), simulate(b, k)), k) for k in KINDS)
            if delta(a, b) < min_delta:
                d, kind = delta(a, b), "normal"
            if d < min_delta:
                who = "to everyone" if kind == "normal" else "with " + kind
                out.append(finding("a11y_colors", "fail", "ui", "%s: %s and %s look alike %s (difference %.1f, needs %.0f): add a shape, "
                                   "icon or pattern, or pick colours that differ in brightness" % (name, colors[i], colors[j], who, d, min_delta), name))
    return out


def seconds(t):
    t = str(t).strip().replace(",", ".")
    try:
        return float(t)
    except ValueError:
        total = 0.0
        for part in t.split(":"):
            total = total * 60 + float(part)
        return total


def read_subtitles(path):
    if not os.path.exists(path):
        return []
    text = open(path, encoding="utf-8-sig").read().replace("\r", "")
    ext = os.path.splitext(path)[1].lower()
    out = []
    if ext == ".json":
        for row in json.loads(text):
            out.append({"start": seconds(row.get("start", 0)), "end": seconds(row.get("end", 0)), "text": str(row.get("text", ""))})
    elif ext == ".csv":
        for row in csv.reader(io.StringIO(text)):
            if len(row) >= 3 and re.match(r"^\s*[0-9.:,]+\s*$", row[0]):
                out.append({"start": seconds(row[0]), "end": seconds(row[1]), "text": ",".join(row[2:]).strip().replace("\\n", "\n")})
    else:
        for block in re.split(r"\n\s*\n", text.strip()):
            rows = block.strip().split("\n")
            at = 1 if len(rows) > 1 and rows[0].strip().isdigit() else 0
            if len(rows) <= at or "-->" not in rows[at]:
                continue
            start, end = rows[at].split("-->")
            out.append({"start": seconds(start), "end": seconds(end.split()[0]), "text": "\n".join(rows[at + 1:])})
    return out


def check_subtitles(name, subs, spec):
    out = []
    max_cps = float(spec.get("max_cps", 17))
    min_s = float(spec.get("min_seconds", 1.0))
    max_chars = int(spec.get("max_line_chars", 42))
    max_lines = int(spec.get("max_lines", 2))
    prev_end = float("-inf")
    for i, s in enumerate(subs):
        shown = s["end"] - s["start"]
        at = "%s #%d at %.1f s" % (name, i + 1, s["start"])
        chars = len(s["text"].replace("\n", ""))
        quote = s["text"].replace("\n", " / ")[:40]
        if shown > 0 and chars / shown > max_cps:
            out.append(finding("a11y_sub_fast", "warn", "audio", '%s: %d characters in %.1f s is %.0f per second (most people read %.0f): "%s"' % (at, chars, shown, chars / shown, max_cps, quote), name))
        if shown < min_s:
            out.append(finding("a11y_sub_short", "warn", "audio", '%s is on screen %.2f s (minimum %.1f): "%s"' % (at, shown, min_s, quote), name))
        lines = s["text"].split("\n")
        longest = max(len(r) for r in lines)
        if len(lines) > max_lines or longest > max_chars:
            out.append(finding("a11y_sub_long", "warn", "audio", '%s has %d line(s), the longest %d characters (at most %d lines of %d): "%s"' % (at, len(lines), longest, max_lines, max_chars, quote), name))
        if s["start"] < prev_end - 0.001:
            out.append(finding("a11y_sub_overlap", "warn", "audio", "%s starts %.2f s before the previous one ends" % (at, prev_end - s["start"]), name))
        prev_end = s["end"]
    return out


def views(src, dest):
    """normal | deuteranopia | protanopia | tritanopia, side by side."""
    w, h, rows = png.read(src)
    cache = {}
    gap = 8
    out = [bytearray(b"\x1a\x1a\x1a\xff" * ((w + gap) * 4)) for _ in range(h)]
    for y, row in enumerate(rows):
        for x in range(w):
            px = bytes(row[x * 4:x * 4 + 4])
            for k, kind in enumerate(KINDS):
                key = (px[:3], kind)
                if key not in cache:
                    sim = simulate(tuple(c / 255 for c in px[:3]), kind)
                    cache[key] = bytes(int(round(c * 255)) for c in sim)
                o = (k * (w + gap) + x) * 4
                out[y][o:o + 4] = cache[key] + px[3:4]
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    png.write(dest, (w + gap) * 4, h, out)


def resolve(project, p):
    return os.path.join(project, p[len("res://"):] if p.startswith("res://") else p)


def run(project, config):
    folder = os.path.join(project, "reports", "gv")
    found, lines, count = [], [], 0
    for cs in config.get("colors", []):
        res = check_colors(cs.get("name", "colours"), cs.get("colors", []), float(cs.get("min_delta", 15)))
        found += res
        count += len(cs.get("colors", []))
        lines.append("colours %-14s %d finding(s)" % (cs.get("name", ""), len(res)))
    for pattern in config.get("images", []):
        for src in sorted(glob.glob(resolve(project, pattern))):
            dest = os.path.join(folder, "a11y", os.path.splitext(os.path.basename(src))[0] + ".png")
            try:
                views(src, dest)
            except ValueError as e:
                lines.append("view    %s: skipped (%s)" % (src, e))
                continue
            lines.append("view    %s -> %s" % (src, dest))
            count += 1
    for spec in config.get("subtitles", []):
        path = resolve(project, spec.get("file", ""))
        subs = read_subtitles(path)
        if not subs:
            found.append(finding("a11y_subtitles", "fail", "audio", "can't read subtitles from %s" % spec.get("file", "")))
            continue
        res = check_subtitles(os.path.basename(path), subs, spec)
        found += res
        count += len(subs)
        lines.append("subs    %-14s %d line(s), %d finding(s)" % (os.path.basename(path), len(subs), len(res)))
    return {"count": count, "findings": found, "lines": lines, "looked_at": "Looked at %d colour(s), picture(s) and subtitle(s)." % count}


def main(argv):
    if len(argv) < 2:
        print("usage: a11y.py PROJECT CONFIG.json [--out FILE.md]", file=sys.stderr)
        return 2
    project, cfg_path = argv[0], resolve(argv[0], argv[1])
    out = resolve(project, argv[argv.index("--out") + 1]) if "--out" in argv else os.path.join(project, "reports", "gv", "a11y.md")
    try:
        config = json.load(open(cfg_path, encoding="utf-8"))
    except (OSError, ValueError) as e:
        print("  can't read %s: %s" % (cfg_path, e), file=sys.stderr)
        print("A11Y NOT RUN")
        return 2
    res = run(project, config)
    for line in res["lines"]:
        print(line)
    for f in res["findings"]:
        print("  [%s] %s (%s): %s" % (f["level"], f["check"], f["fixer"], f["text"]))
    print(res["looked_at"])
    os.makedirs(os.path.dirname(out), exist_ok=True)
    md = ["# a11y", "", res["looked_at"], ""] + ["    " + l for l in res["lines"]] + [""]
    md += ["- **%s** `%s` (%s): %s" % (f["level"], f["check"], f["fixer"], f["text"]) for f in res["findings"]]
    with open(out, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(md) + "\n")
    report = os.path.splitext(out)[0] + ".json"
    with open(report, "w", encoding="utf-8", newline="\n") as fh:
        json.dump({"count": res["count"], "findings": res["findings"], "fail_on": config.get("fail_on", "fail")}, fh, indent=1)
    with open(os.path.join(os.path.dirname(out), ".last"), "w", encoding="utf-8") as fh:
        fh.write(os.path.abspath(report))
    print("a11y: -> %s" % out)
    if res["count"] == 0:
        print("A11Y NOT RUN: nothing checked")
        return 2
    levels = ("fail", "warn") if config.get("fail_on") == "warn" else ("fail",)
    failed = any(f["level"] in levels for f in res["findings"])
    print("A11Y %s" % ("FAILED" if failed else "PASSED"))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
