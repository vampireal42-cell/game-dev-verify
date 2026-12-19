"""The piece check's second half for Unity and Unreal (Godot's is piece_check/ in the addon): the engine loads each
kit piece, runs the physics probes and writes reports/gv/pieces_raw.json with every visible triangle; this reads
it, looks for z-fighting the way Godot's GVPieceCheck does, and writes the report.

Codes (the engine's, and this file's piece_zfight):
  piece_load           the prefab or asset doesn't load                                               FAIL
  piece_structure      no collision, not on the world layers, a piece that moves, a rule's setup wrong FAIL
  piece_collision_box  the collision box stops short of the mesh, or reaches far past it              FAIL
  piece_zfight         overlapping faces in one plane facing the same way (inside the piece, inside its
                       far stand-in, or against the next piece in a run): they flicker                FAIL
  piece_passes         a must_fit body can't get through a doorway, gate or tunnel                    FAIL
  piece_blocks         the blocking body walks through a wall or fence                                FAIL
  piece_top            a walkable top with holes, steep spots or the wrong height                     FAIL
  piece_climb          a walking body doesn't get from A to B (stairs, ramps)                         FAIL

pieces_raw.json: {"unit": metres per unit (1 or 0.01), "up": 1 (Y) or 2 (Z), "pieces": [{"name", "path", "rule": bool,
  "findings": [...], "notes": [...], "tris": [[ax, ay, az, bx, by, bz, cx, cy, cz, nx, ny, nz], ...],
  "far": [same, for a far LOD], "run": spacing along +X when butted in a run (absent: not in a run, 0: stacked)}]}
"""
import json
import math
import os

import report as core_report

F = core_report.finding

MIN_OVERLAP = 0.0004    # m²
NORMAL_STEPS = 200.0
DISTANCE_STEPS = 500.0  # per m
MAX_TESTED = 150
MAX_FOUND = 12


def sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def norm(a):
    l = math.sqrt(dot(a, a))
    return (a[0] / l, a[1] / l, a[2] / l) if l > 1e-12 else (0.0, 0.0, 0.0)


def tri(t, offset=(0.0, 0.0, 0.0)):
    a = (t[0] + offset[0], t[1] + offset[1], t[2] + offset[2])
    b = (t[3] + offset[0], t[4] + offset[1], t[5] + offset[2])
    c = (t[6] + offset[0], t[7] + offset[1], t[8] + offset[2])
    return {"a": a, "b": b, "c": c, "n": norm((t[9], t[10], t[11]))}


def vec_text(v, unit):
    """In metres, whatever the engine's unit."""
    return "(%s)" % ", ".join("%.2f" % (x * unit + 0.0) for x in v)


# ---------------------------------------------------------------- 2D polygon overlap (convex: Sutherland-Hodgman)

def area2(poly):
    return sum(poly[i][0] * poly[(i + 1) % len(poly)][1] - poly[(i + 1) % len(poly)][0] * poly[i][1] for i in range(len(poly))) * 0.5


def clip(subject, clipper):
    """subject ∩ clipper, both convex and counter-clockwise."""
    out = list(subject)
    for i in range(len(clipper)):
        a, b = clipper[i], clipper[(i + 1) % len(clipper)]
        inp, out = out, []
        if not inp:
            break
        def inside(p):
            return (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0]) >= -1e-12
        def cut(p, q):
            dx, dy = q[0] - p[0], q[1] - p[1]
            ex, ey = b[0] - a[0], b[1] - a[1]
            den = dx * ey - dy * ex
            if abs(den) < 1e-18:
                return q
            t = ((a[0] - p[0]) * ey - (a[1] - p[1]) * ex) / den
            return (p[0] + dx * t, p[1] + dy * t)
        for j in range(len(inp)):
            p, q = inp[j], inp[(j + 1) % len(inp)]
            if inside(q):
                if not inside(p):
                    out.append(cut(p, q))
                out.append(q)
            elif inside(p):
                out.append(cut(p, q))
    return out


def overlap(p, q, min_area):
    """The centre of where two coplanar triangles overlap, or None when they overlap by min_area or less."""
    n = p["n"]
    u = norm(cross(n, (0.0, 1.0, 0.0) if abs(n[1]) < 0.9 else (1.0, 0.0, 0.0)))
    v = cross(n, u)
    first = [(dot(p[k], u), dot(p[k], v)) for k in "abc"]
    second = [(dot(q[k], u), dot(q[k], v)) for k in "abc"]
    if area2(first) < 0:
        first.reverse()
    if area2(second) < 0:
        second.reverse()
    shape = clip(first, second)
    if len(shape) < 3:
        return None
    area = abs(area2(shape))
    if area <= min_area:
        return None
    cx = sum(pt[0] for pt in shape) / len(shape)
    cy = sum(pt[1] for pt in shape) / len(shape)
    d = dot(n, p["a"])
    return tuple(n[i] * d + u[i] * cx + v[i] * cy for i in range(3))


def ray_tri(start, d, t):
    """Distance along d to triangle t, or None (Möller-Trumbore, both sides)."""
    e1, e2 = sub(t["b"], t["a"]), sub(t["c"], t["a"])
    h = cross(d, e2)
    a = dot(e1, h)
    if abs(a) < 1e-12:
        return None
    f = 1.0 / a
    s = sub(start, t["a"])
    u = f * dot(s, h)
    if u < 0.0 or u > 1.0:
        return None
    q = cross(s, e1)
    v = f * dot(d, q)
    if v < 0.0 or u + v > 1.0:
        return None
    dist = f * dot(e2, q)
    return dist if dist > 0.0 else None


def covered(spot, n, tris, unit):
    """Is the spot just in front of a face inside another closed solid? (see GVPieceCheck.covered)"""
    start = tuple(spot[i] + n[i] * 0.002 / unit for i in range(3))
    side = norm(cross(n, (0.37, 0.81, 0.45)))
    c = cross(n, side)
    dirs = [n, norm(tuple(n[i] + side[i] for i in range(3))), norm(tuple(n[i] - side[i] * 0.7 + c[i] * 0.6 for i in range(3)))]
    inside = 0
    for d in dirs:
        depth = 0
        for t in tris:
            hit = ray_tri(start, d, t)
            if hit is None or hit < 0.0005 / unit:
                continue
            depth += 1 if dot(t["n"], d) > 0.0 else -1
        if depth > 0:
            inside += 1
    return inside >= 2


def z_fight(tris, others, where, unit=1.0, up=1, cover=()):
    """[finding text] for faces in one plane, facing the same way, that overlap (pairs across the lists when
    `others` is given)."""
    everything = list(tris) + list(others)
    if not everything:
        return []
    lowest = min(min(t["a"][up], t["b"][up], t["c"][up]) for t in everything)
    eps = 0.002 / unit
    def resting(t):
        return t["n"][up] < -0.99 and (t["a"][up] <= eps or t["a"][up] <= lowest + eps)
    planes = {}
    for side, group in ((0, tris), (1, others)):
        for t in group:
            if resting(t):
                continue
            n = t["n"]
            d = dot(n, t["a"]) * unit
            key = (round(n[0] * NORMAL_STEPS), round(n[1] * NORMAL_STEPS), round(n[2] * NORMAL_STEPS), round(d * DISTANCE_STEPS))
            planes.setdefault(key, []).append((side, t))
    allt = everything + list(cover)
    found, tested, example = 0, 0, ""
    for group in planes.values():
        for i in range(len(group)):
            for j in range(i + 1, len(group)):
                (sp, p), (sq, q) = group[i], group[j]
                if others and sp == sq:
                    continue
                if tested >= MAX_TESTED or found >= MAX_FOUND:
                    continue
                spot = overlap(p, q, MIN_OVERLAP / (unit * unit))
                if spot is None:
                    continue
                tested += 1
                if covered(spot, p["n"], allt, unit):
                    continue
                found += 1
                if not example:
                    example = "e.g. at %s facing %s" % (vec_text(spot, unit), vec_text(p["n"], 1))
    if found:
        return ["%d overlapping same-facing face pair(s) %s (z-fighting, %s)" % (found, where, example)]
    return []


def piece_zfight(piece, unit, up):
    own = [tri(t) for t in piece.get("tris", [])]
    texts = []
    if "run" in piece:
        run = float(piece["run"])
        along = (run, 0.0, 0.0) if run > 0 else tuple((2.0 / unit) if i == up else 0.0 for i in range(3))
        back = tuple(-x for x in along)
        after = [tri(t, along) for t in piece.get("tris", [])]
        before = [tri(t, back) for t in piece.get("tris", [])]
        texts += z_fight(own, [], "inside", unit, up, after + before)
        texts += z_fight(own, after, "against the next piece in a run", unit, up, before)
    else:
        texts += z_fight(own, [], "inside", unit, up)
    far = [tri(t) for t in piece.get("far", [])]
    if far:
        texts += z_fight(far, [], "inside the far stand-in", unit, up)
    return texts


def main(project, config_path=None):
    config = json.load(open(os.path.join(project, config_path), encoding="utf-8")) if config_path else {}
    raw_path = os.path.join(project, "reports", "gv", "pieces_raw.json")
    out = os.path.join(project, "reports", "gv", "pieces.md")
    if not os.path.exists(raw_path):
        print("  the engine wrote no pieces_raw.json")
        print("PIECES NOT RUN")
        return 2
    with open(raw_path, encoding="utf-8") as fh:
        raw = json.load(fh)
    unit, up = float(raw.get("unit", 1.0)), int(raw.get("up", 1))
    res = {"count": 0, "findings": [], "lines": [], "data": {"pieces": []}}
    with_rule = 0
    for piece in raw.get("pieces", []):
        res["count"] += 1
        with_rule += 1 if piece.get("rule") else 0
        found = list(piece.get("findings", []))
        if piece.get("tris") or piece.get("far"):
            found += [F("piece_zfight", "fail", "art", "%s: %s" % (piece["name"], t), piece.get("path", "")) for t in piece_zfight(piece, unit, up)]
        res["findings"] += found
        notes = piece.get("notes", [])
        res["lines"].append("%s %s%s%s" % ("ok  " if not found else "FAIL", piece["name"],
                                            (": " + "; ".join(f["text"].split(": ", 1)[-1] for f in found)) if found else "",
                                            (" | " + "; ".join(notes)) if notes else ""))
        res["data"]["pieces"].append({"name": piece["name"], "path": piece.get("path", ""), "faults": [f["text"] for f in found], "notes": notes})
    n = res["count"]
    res["looked_at"] = "Looked at %d piece(s) (%d with a rule, %d structure and z-fighting only)." % (n, with_rule, n - with_rule)
    return core_report.finish("pieces", res, config, out)
