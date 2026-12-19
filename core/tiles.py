"""The tile check's second half for Unity (Godot's is tileset/ in the addon): does each tile's collision match what
is drawn? Unity lists every Tile asset with its sprite's pixels and its collision shapes in
reports/gv/tiles_raw.json; this reads the pictures and grades each tile with Godot's rules.

  tile_invisible     collision on a tile with nothing drawn (an invisible wall)                      FAIL
  tile_collision     collision and drawing differ by more than area_slack of the tile                WARN
  tile_no_collision  a tile drawn over solid_share of its cell with no collision (decoration? skip)   WARN
  tile_bounds        collision sticking out of the tile: neighbours overlap, seams catch players     FAIL
  tile_size          tiles of one palette with different pixel sizes                                 WARN
Config (verify/tiles.json): {"tiles": ["Assets/Tiles"], "alpha": 0.5, "area_slack": 0.25, "solid_share": 0.9,
  "skip": ["Grass_Deco*"]}.

tiles_raw.json: {"findings": [...], "tiles": [{"name", "path", "texture": PNG path, "rect": [x, y, w, h] (pixels from
the top-left), "collider": "none" | "sprite" | "grid", "shapes": [[[x, y], ...], ...] (pixels, from the tile's
centre, y down)}]}
"""
import fnmatch
import json
import os

import png
import report as core_report

F = core_report.finding


def area(pts):
    return abs(sum(pts[i][0] * pts[(i + 1) % len(pts)][1] - pts[(i + 1) % len(pts)][0] * pts[i][1] for i in range(len(pts)))) / 2.0


class Pictures:
    def __init__(self):
        self.cache = {}

    def get(self, path):
        if path not in self.cache:
            try:
                self.cache[path] = png.read(path)
            except (OSError, ValueError) as e:
                self.cache[path] = e
        return self.cache[path]


def drawn_pixels(pic, rect, alpha):
    w, h, rows = pic
    x0, y0, rw, rh = [int(round(v)) for v in rect]
    limit = int(alpha * 255 + 0.5)
    n = 0
    for y in range(max(0, y0), min(h, y0 + rh)):
        row = rows[y]
        for x in range(max(0, x0), min(w, x0 + rw)):
            if row[x * 4 + 3] >= limit:
                n += 1
    return n


def grade(tile, pic, cfg):
    """(findings, line) for one tile."""
    found = []
    x, y, w, h = tile["rect"]
    cell = float(w * h) or 1.0
    drawn = drawn_pixels(pic, tile["rect"], float(cfg.get("alpha", 0.5)))
    shapes = tile.get("shapes", [])
    solid = sum(area(s) for s in shapes if len(s) >= 3)
    outside = 0.0
    for s in shapes:
        for px, py in s:
            outside = max(outside, abs(px) - w / 2.0, abs(py) - h / 2.0)
    where = "%s (%s)" % (tile["name"], tile["path"])
    d, c = drawn / cell, min(solid / cell, 9.99)
    slack = float(cfg.get("area_slack", 0.25))
    line = "%-30s drawn %3.0f%%, collision %3.0f%% (%s)" % (tile["name"], d * 100, c * 100, tile.get("collider", "?"))
    if solid > 0 and drawn == 0:
        found.append(F("tile_invisible", "fail", "art", "%s: collision on a tile with nothing drawn (an invisible wall)" % where, tile["path"]))
    elif solid > 0 and c - d > slack:
        found.append(F("tile_collision", "warn", "art", "%s: collision covers %.0f%% of the tile but only %.0f%% is drawn (players bump into empty space)" % (where, c * 100, d * 100), tile["path"]))
    elif solid > 0 and d - c > slack:
        found.append(F("tile_collision", "warn", "art", "%s: %.0f%% is drawn but collision covers only %.0f%% (players walk into the drawing)" % (where, d * 100, c * 100), tile["path"]))
    if solid == 0 and d >= float(cfg.get("solid_share", 0.9)):
        found.append(F("tile_no_collision", "warn", "art", "%s looks solid (%.0f%% drawn) but has no collision (decoration? add it to \"skip\")" % (where, d * 100), tile["path"]))
    if outside > 0.5:
        found.append(F("tile_bounds", "fail", "art", "%s: collision sticks %.0f px out of the tile (neighbours overlap; seams catch players)" % (where, outside), tile["path"]))
    return found, line


def main(project, config_path=None):
    cfg = json.load(open(os.path.join(project, config_path), encoding="utf-8")) if config_path else {}
    folder = os.path.join(project, "reports", "gv")
    raw_path = os.path.join(folder, "tiles_raw.json")
    if not os.path.exists(raw_path):
        print("  the engine wrote no tiles_raw.json")
        print("TILES NOT RUN")
        return 2
    with open(raw_path, encoding="utf-8") as fh:
        raw = json.load(fh)
    res = {"count": 0, "findings": list(raw.get("findings", [])), "lines": []}
    pics = Pictures()
    sizes = {}
    for tile in raw.get("tiles", []):
        if any(fnmatch.fnmatchcase(tile["name"], p) for p in cfg.get("skip", [])):
            continue
        pic = pics.get(tile["texture"])
        if isinstance(pic, Exception):
            res["lines"].append("%-30s not read: %s (%s)" % (tile["name"], os.path.basename(tile["texture"]), pic))
            continue
        res["count"] += 1
        found, line = grade(tile, pic, cfg)
        res["findings"] += found
        res["lines"].append(line)
        folder_of = tile["path"].rsplit("/", 1)[0]
        sizes.setdefault(folder_of, {}).setdefault((int(tile["rect"][2]), int(tile["rect"][3])), []).append(tile["name"])
    for folder_of, by in sorted(sizes.items()):
        if len(by) > 1:
            text = ", ".join("%dx%d (%s)" % (k[0], k[1], ", ".join(v[:3]) + (" ..." if len(v) > 3 else "")) for k, v in sorted(by.items()))
            res["findings"].append(F("tile_size", "warn", "art", "%s mixes tile sizes: %s: tiles of one grid should match its cell" % (folder_of, text), folder_of))
    res["looked_at"] = "Looked at %d tile(s)." % res["count"]
    return core_report.finish("tiles", res, cfg, os.path.join(folder, "tiles.md"))
