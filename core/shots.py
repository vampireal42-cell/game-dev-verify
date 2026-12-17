"""Screenshot comparison for any engine: the engine renders each shot to a PNG, this compares it with its
baseline, the same way Godot's GVShots does. Standard library only.

A pixel counts as changed when any channel moved more than pixel_tolerance (0..1); a shot fails when more
than max_changed of its pixels changed. shift (px, default 1): a pixel whose 3x3 patch matches the baseline
moved that far isn't a change, so the one-pixel wobble of anti-aliasing and other GPUs doesn't count.
ignore: [x, y, w, h] rectangles left out.

    python core/shots.py PROJECT CONFIG [--accept NAME|all]
reads PROJECT/reports/gv/shots/new/NAME.png for each shot in CONFIG, compares it with
CONFIG's "baselines" folder, writes compare sheets (baseline | new | diff in red) to reports/gv/shots/ and
the report shots.md / shots.json."""
import json
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import png  # noqa: E402
import report  # noqa: E402


def compare(base, now, pixel_tolerance=0.1, shift=1, ignore=()):
    """base, now: (w, h, rows of RGBA bytearrays). Returns {"changed": fraction, "pixels", "box": (x, y, w, h)
    or None, "diff": rows, "size_changed"}."""
    bw, bh, brows = base
    w, h, rows = now
    if (bw, bh) != (w, h):
        return {"changed": 1.0, "pixels": w * h, "box": (0, 0, w, h), "diff": [bytearray(w * 4) for _ in range(h)], "size_changed": True}
    limit = int(pixel_tolerance * 255)
    masked = set()
    for x0, y0, rw, rh in ignore:
        for y in range(max(0, y0), min(h, y0 + rh)):
            for x in range(max(0, x0), min(w, x0 + rw)):
                masked.add((x, y))

    def differs(ra, ia, rb, ib):
        return (abs(ra[ia] - rb[ib]) > limit or abs(ra[ia + 1] - rb[ib + 1]) > limit
                or abs(ra[ia + 2] - rb[ib + 2]) > limit or abs(ra[ia + 3] - rb[ib + 3]) > limit)

    def patch_matches(x, y, dx, dy):
        for py in (-1, 0, 1):
            ny = min(max(y + py, 0), h - 1)
            by = min(max(ny + dy, 0), h - 1)
            for px in (-1, 0, 1):
                nx = min(max(x + px, 0), w - 1)
                bx = min(max(nx + dx, 0), w - 1)
                if differs(brows[by], bx * 4, rows[ny], nx * 4):
                    return False
        return True

    diff = []
    changed = 0
    lo, hi = [w, h], [-1, -1]
    for y in range(h):
        a, b = brows[y], rows[y]
        out = bytearray(w * 4)
        for x in range(w):
            i = x * 4
            moved = (x, y) not in masked and differs(a, i, b, i)
            if moved and shift > 0:
                moved = not any(patch_matches(x, y, dx, dy)
                                for dy in range(-shift, shift + 1) for dx in range(-shift, shift + 1) if dx or dy)
            if moved:
                changed += 1
                lo = [min(lo[0], x), min(lo[1], y)]
                hi = [max(hi[0], x), max(hi[1], y)]
                out[i:i + 4] = b"\xff\x28\x28\xff"
            else:
                g = (b[i] + b[i + 1] + b[i + 2]) // 9
                out[i:i + 4] = bytes((g, g, g, 255))
        diff.append(out)
    box = (lo[0], lo[1], hi[0] - lo[0] + 1, hi[1] - lo[1] + 1) if changed else None
    return {"changed": changed / float(max(w * h - len(masked), 1)), "pixels": changed, "box": box, "diff": diff, "size_changed": False}


def side_by_side(images):
    """images: (w, h, rows) each. Returns (w, h, rows): them left to right, 8 px apart, on dark grey."""
    h = max(i[1] for i in images)
    w = sum(i[0] for i in images) + 8 * (len(images) - 1)
    sheet = [bytearray(b"\x1f\x1f\x24\xff" * w) for _ in range(h)]
    x = 0
    for iw, ih, rows in images:
        for y in range(ih):
            sheet[y][x * 4:(x + iw) * 4] = rows[y]
        x += iw + 8
    return w, h, sheet


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    project, config_path = argv[0], argv[1]
    accept = argv[argv.index("--accept") + 1] if "--accept" in argv[:-1] else ""
    path = config_path if os.path.isabs(config_path) else os.path.join(project, config_path)
    config = json.load(open(path, encoding="utf-8"))
    baselines = os.path.join(project, config.get("baselines", "verify/baselines"))
    out_dir = os.path.join(project, "reports", "gv", "shots")
    new_dir = os.path.join(out_dir, "new")
    os.makedirs(baselines, exist_ok=True)
    tol = float(config.get("pixel_tolerance", 0.1))
    max_changed = float(config.get("max_changed", 0.0005))
    res = {"count": 0, "findings": [], "lines": [], "data": {"shots": {}}}
    for spec in config.get("shots", []):
        name = spec["name"]
        new_path = os.path.join(new_dir, name + ".png")
        base_path = os.path.join(baselines, name + ".png")
        if not os.path.exists(new_path):
            res["findings"].append(report.finding("shot_scene", "fail", "", "%s: no picture was rendered (%s)" % (name, spec.get("scene", ""))))
            continue
        res["count"] += 1
        first = not os.path.exists(base_path)
        if first or accept in (name, "all"):
            shutil.copyfile(new_path, base_path)
            if first:
                res["findings"].append(report.finding("shot_new_baseline", "warn", "", "%s: first shot, kept as the baseline (%s): look at it once" % (name, base_path)))
            res["lines"].append("%-20s %s" % (name, "new baseline" if first else "accepted as the new baseline"))
            continue
        base, now = png.read(base_path), png.read(new_path)
        ignore = [tuple(r) for r in spec.get("ignore", [])]
        result = compare(base, now, tol, int(config.get("shift", 1)), ignore)
        sheet = os.path.join(out_dir, name + "_compare.png")
        png.write(sheet, *side_by_side([base, now, (now[0], now[1], result["diff"])]))
        res["data"]["shots"][name] = {"changed": result["changed"], "box": result["box"]}
        if result["size_changed"]:
            res["findings"].append(report.finding("shot_size", "fail", "", "%s: the shot is %dx%d, the baseline %dx%d" % (name, now[0], now[1], base[0], base[1])))
        elif result["changed"] > max_changed:
            x, y, bw, bh = result["box"]
            res["findings"].append(report.finding("shot_changed", "fail", "",
                "%s: %.2f%% of the picture changed, in the %dx%d px area at (%d, %d) (allowed %.2f%%); see %s, then fix it or --accept %s"
                % (name, result["changed"] * 100, bw, bh, x, y, max_changed * 100, sheet, name)))
        res["lines"].append("%-20s %.3f%% changed" % (name, result["changed"] * 100))
    res["looked_at"] = "Looked at %d shot(s)." % res["count"]
    return report.finish("shots", res, config, os.path.join(project, "reports", "gv", "shots.md"))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
