"""The 2D animation check's second half for Unity (Godot's is anim2d/ in the addon). Unity samples the skeleton clips
(foot_sink, foot_float, pop, loop, held_grip: its own findings) and lists every sprite-swap animation's frames in
reports/gv/anim2d_raw.json; this reads the frames' pixels and adds Godot's sprite rules:

  frame_size      frames of one animation with different sizes: the sprite jumps when it changes      WARN
  frame_baseline  the lowest drawn row (the feet) moves between frames, measured from the pivot       WARN
  frame_empty     a frame with no sprite (FAIL) or that draws nothing (WARN)

anim2d_raw.json: {"findings": [...], "lines": [...], "clips": n, "frames_looked": n,
  "sprites": [{"label": "Hero \\"Run\\"", "node": path, "frames": [{"texture": PNG path, "rect": [x, y, w, h]
  (pixels from the top-left), "pivot_y": the pivot's row from the rect's top} or null]}]}
"""
import json
import os

import png
import report as core_report
from tiles import Pictures

F = core_report.finding


def lowest_row(pic, rect, alpha):
    """The lowest row (from the rect's top) with a pixel at or above alpha, or -1."""
    w, h, rows = pic
    x0, y0, rw, rh = [int(round(v)) for v in rect]
    limit = int(alpha * 255 + 0.5)
    for y in range(min(h, y0 + rh) - 1, max(0, y0) - 1, -1):
        row = rows[y]
        for x in range(max(0, x0), min(w, x0 + rw)):
            if row[x * 4 + 3] >= limit:
                return y - y0
    return -1


def grade_sprite(anim, pics, limits):
    """(findings, line, frames looked at) for one sprite animation."""
    found, sizes, baselines = [], [], []
    label, node = anim["label"], anim.get("node", "")
    alpha = float(limits.get("alpha", 0.5))
    looked = 0
    for i, fr in enumerate(anim.get("frames", [])):
        if fr is None:
            found.append(F("frame_empty", "fail", "art", "%s frame %d has no sprite" % (label, i), node))
            continue
        looked += 1
        size = (int(round(fr["rect"][2])), int(round(fr["rect"][3])))
        if size not in sizes:
            sizes.append(size)
        pic = pics.get(fr["texture"])
        if isinstance(pic, Exception):
            continue
        row = lowest_row(pic, fr["rect"], alpha)
        if row < 0:
            found.append(F("frame_empty", "warn", "art", "%s frame %d draws nothing" % (label, i), node))
            continue
        baselines.append((i, row + 0.5 - float(fr.get("pivot_y", 0.0))))
    text = ", ".join("%dx%d" % s for s in sizes)
    if len(sizes) > 1:
        found.append(F("frame_size", "warn", "art", "%s mixes frame sizes (%s): the sprite jumps when it changes" % (label, text), node))
    if len(baselines) > 1:
        first = baselines[0][1]
        worst_i, worst = max(baselines, key=lambda b: abs(b[1] - first))
        worst -= first
        if abs(worst) > float(limits.get("baseline_px", 1.0)):
            found.append(F("frame_baseline", "warn", "art", "%s frame %d's feet are %.0f px %s than frame %d's: the character bobs or jitters"
                           % (label, worst_i, abs(worst), "higher" if worst < 0 else "lower", baselines[0][0]), node))
    return found, "%-30s %d frame(s), sizes %s" % (label, len(anim.get("frames", [])), text or "-"), looked


def main(project, config_path=None):
    cfg = json.load(open(os.path.join(project, config_path), encoding="utf-8")) if config_path else {}
    folder = os.path.join(project, "reports", "gv")
    raw_path = os.path.join(folder, "anim2d_raw.json")
    if not os.path.exists(raw_path):
        print("  the engine wrote no anim2d_raw.json")
        print("ANIM2D NOT RUN")
        return 2
    with open(raw_path, encoding="utf-8") as fh:
        raw = json.load(fh)
    res = {"count": 0, "findings": list(raw.get("findings", [])), "lines": list(raw.get("lines", []))}
    pics = Pictures()
    looked = int(raw.get("frames_looked", 0))
    for anim in raw.get("sprites", []):
        found, line, n = grade_sprite(anim, pics, cfg.get("limits", {}))
        res["findings"] += found
        res["lines"].append(line)
        looked += n
    res["count"] = looked
    res["looked_at"] = "Looked at %d frame(s): %d sprite animation(s), %d skeleton clip(s)." % (looked, len(raw.get("sprites", [])), int(raw.get("clips", 0)))
    return core_report.finish("anim2d", res, cfg, os.path.join(folder, "anim2d.md"))
