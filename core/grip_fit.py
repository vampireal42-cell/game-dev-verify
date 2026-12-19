"""Grip fit for Unity and Unreal (Godot's is anim/grip_fit, GVGripFit; this is its search, ported): where a held
item should sit in the hand, as a position and rotation relative to the hand bone, so that across every sampled frame
its grip stays in the hand, it stays out of the body and the floor, its support point stays at the other hand and,
in aim clips, it points where the character faces. The engine samples the frames (fit_raw.json); this searches on
numbers only and measures the placement it found before reporting it.

fit_raw.json (metres, y up; hand-space transforms as {"pos": [x, y, z], "rot": 3x3 row-major}):
  {"characters": [{"character", "forward": [x, y, z], "config", "items": [{"item", "hand", "attached": bool,
    "t0": transform, "points": [[x, y, z], ...] (item space), "grip": [x, y, z], "fore": [x, y, z] or null,
    "barrel": [x, y, z], "up": [x, y, z],
    "frames": [{"clip", "t", "hand": transform (world), "palm": [x, y, z], "support": [x, y, z] or null,
                "segs": [[[ax, ay, az], [bx, by, bz], radius, "Bone"], ...], "aim": bool, "hold": bool}]}]}]}

  fit   NOTE  the placement found (set the item's local transform to it); WARN when the item isn't on the hand
  fit   FAIL  the item couldn't be placed: after the search the held checks still fail (often the clip's pose)
Needs numpy.
"""
import json
import math
import os

try:
    import numpy as np
except ImportError:  # pragma: no cover - reported by main
    np = None

import report as core_report

F = core_report.finding
W_GRIP = 4.0


def rot_axis(axis, angle):
    a = np.asarray(axis, float)
    a = a / np.linalg.norm(a)
    x, y, z = a
    c, s = math.cos(angle), math.sin(angle)
    C = 1 - c
    return np.array([[c + x * x * C, x * y * C - z * s, x * z * C + y * s],
                     [y * x * C + z * s, c + y * y * C, y * z * C - x * s],
                     [z * x * C - y * s, z * y * C + x * s, c + z * z * C]])


def frame_basis(forward, up):
    """A basis with z along FORWARD and y as close to UP as it can be."""
    f = np.asarray(forward, float)
    f = f / (np.linalg.norm(f) or 1)
    u = np.asarray(up, float) - f * np.dot(up, f)
    if np.linalg.norm(u) < 1e-3:
        u = np.array([1.0, 0, 0]) - f * f[0]
    u = u / np.linalg.norm(u)
    return np.column_stack([np.cross(u, f), u, f])


def axis_rotations():
    """The 24 turns that put the axes on the axes."""
    out = []
    for perm in ((0, 1, 2), (0, 2, 1), (1, 0, 2), (1, 2, 0), (2, 0, 1), (2, 1, 0)):
        for sx in (1, -1):
            for sy in (1, -1):
                for sz in (1, -1):
                    m = np.zeros((3, 3))
                    for i, (p, s) in enumerate(zip(perm, (sx, sy, sz))):
                        m[i, p] = s
                    if np.linalg.det(m) > 0:
                        out.append(m)
    return out


def roll_deg(barrel, up):
    """Per row: how far UP is turned from the world's up about BARREL, in degrees (Godot's GVAnimCheck.roll_deg)."""
    b = barrel / np.maximum(np.linalg.norm(barrel, axis=-1, keepdims=True), 1e-9)
    world = np.array([0.0, 1.0, 0.0])
    side = np.cross(b, world)
    ok = np.linalg.norm(side, axis=-1) > 1e-6
    want = np.cross(side, b)
    want = np.where((want[..., 1:2] < 0), -want, want)
    cos = np.sum(up * want, axis=-1) / np.maximum(np.linalg.norm(up, axis=-1) * np.linalg.norm(want, axis=-1), 1e-9)
    return np.where(ok, np.degrees(np.arccos(np.clip(cos, -1, 1))), 0.0)


class Fit:
    def __init__(self, item, config, forward):
        self.spec = next((h for h in config.get("held", []) if (h.get("item") or h.get("bone")) == item["item"]), {})
        self.config = config
        self.limits = config.get("limits", {})
        self.item = item
        fr = item["frames"]
        self.n = len(fr)
        self.hand_R = np.array([f["hand"]["rot"] for f in fr], float)
        self.hand_o = np.array([f["hand"]["pos"] for f in fr], float)
        self.palm = np.array([f["palm"] for f in fr], float)
        self.aim = np.array([bool(f.get("aim")) for f in fr])
        self.hold = np.array([bool(f.get("hold")) for f in fr])
        self.has_fore = item.get("fore") is not None and all(f.get("support") is not None for f in fr)
        self.support = np.array([f["support"] if f.get("support") is not None else [0, 0, 0] for f in fr], float)
        self.forward = np.asarray(forward, float) / (np.linalg.norm(forward) or 1)
        pts = np.array(item["points"], float) if item["points"] else np.zeros((1, 3))
        step = max(1, len(pts) // 60)
        self.pts = pts[::step]
        self.grip = np.asarray(item["grip"], float)
        self.fore = np.asarray(item["fore"] or [0, 0, 0], float)
        self.barrel = np.asarray(item["barrel"], float)
        self.up = np.asarray(item["up"], float)
        s = max((len(f["segs"]) for f in fr), default=0)
        self.A = np.zeros((self.n, max(s, 1), 3))
        self.B = np.zeros((self.n, max(s, 1), 3))
        self.r = np.full((self.n, max(s, 1)), -1e9)
        self.bone = [[""] * max(s, 1) for _ in fr]
        for i, f in enumerate(fr):
            for k, (a, b, rad, name) in enumerate(f["segs"]):
                self.A[i, k], self.B[i, k], self.r[i, k], self.bone[i][k] = a, b, rad, name
        self.clips = [(f["clip"], f["t"]) for f in fr]
        self.floor = float(config.get("floor_y", 0.0))
        self.evals = 0

    def measure(self, R, o):
        WR = self.hand_R @ R                                   # F x 3 x 3
        Wo = self.hand_R @ o + self.hand_o                     # F x 3
        grip = WR @ self.grip + Wo
        gap = float(np.max(np.linalg.norm(grip - self.palm, axis=1)))
        P = np.einsum("fij,nj->fni", WR, self.pts) + Wo[:, None, :]   # F x N x 3
        under = float(max(0.0, self.floor - P[..., 1].min()))
        ab = self.B - self.A                                   # F x S x 3
        ll = np.maximum(np.sum(ab * ab, axis=-1), 1e-12)       # F x S
        ap = P[:, :, None, :] - self.A[:, None, :, :]          # F x N x S x 3
        t = np.clip(np.sum(ap * ab[:, None], axis=-1) / ll[:, None], 0, 1)
        d = np.linalg.norm(ap - t[..., None] * ab[:, None], axis=-1)   # F x N x S
        depth_all = self.r[:, None, :] - d
        per_frame = np.maximum(depth_all.max(axis=(1, 2)), 0)
        depth = float(per_frame.max())
        where = ""
        if depth > 0:
            fi = int(per_frame.argmax())
            si = int(np.unravel_index(depth_all[fi].argmax(), depth_all[fi].shape)[1])
            where = "%s (%s @ %.2f s)" % (self.bone[fi][si], self.clips[fi][0], self.clips[fi][1])
        support = 0.0
        if self.has_fore and self.hold.any():
            fore = WR @ self.fore + Wo
            support = float(np.mean(np.linalg.norm(fore - self.support, axis=1)[self.hold]))
        aim = roll = 0.0
        bar = WR @ self.barrel
        if self.aim.any():
            cos = (bar @ self.forward) / np.maximum(np.linalg.norm(bar, axis=1), 1e-9)
            aim = float(np.degrees(np.arccos(np.clip(cos, -1, 1)))[self.aim].max())
        rollers = self.aim | (self.hold & self.has_fore)
        if rollers.any():
            roll = float(roll_deg(bar[rollers], (WR @ self.up)[rollers]).max())
        return {"grip": gap, "depth": depth, "depth_mean": float(per_frame.mean()), "at": where, "floor": under,
                "support": support, "aim": aim, "roll": roll}

    def cost(self, m):
        self.evals += 1
        body = max(float(self.limits.get("body_depth", 0.01)), 0.005)
        sup = self.spec.get("support", {})
        c = W_GRIP * (m["grip"] / float(self.spec.get("max_gap", 0.04))) ** 2
        c += (m["depth"] / body) ** 2 + (m["depth_mean"] / body) ** 2 + (m["floor"] / body) ** 2
        if self.has_fore:
            c += (m["support"] / float(sup.get("max_gap", 0.05))) ** 2
        c += (m["aim"] / float(self.spec.get("max_aim_deg", 10.0))) ** 2
        c += (m["roll"] / float(self.spec.get("max_roll_deg", 20.0))) ** 2
        return c

    def starts(self, R0, o0):
        out = [(R0, o0)]
        idx = next((i for i in range(self.n) if self.aim[i] or (self.has_fore and self.hold[i])), self.n // 2)
        HR, Ho = self.hand_R[idx], self.hand_o[idx]
        palm_local = HR.T @ (self.palm[idx] - Ho)
        along_item = (self.fore - self.grip) if self.has_fore else self.barrel
        along_world = (self.support[idx] - self.palm[idx]) if self.has_fore and self.hold[idx] else self.forward
        world = frame_basis(along_world, [0, 1, 0]) @ frame_basis(along_item, self.up).T
        aimed = HR.T @ world
        out.append((aimed, palm_local - aimed @ self.grip))
        for b in axis_rotations():
            out.append((b, palm_local - b @ self.grip))
        return out

    def nudge(self, R, o, dim, amount):
        if dim < 3:
            d = np.zeros(3)
            d[dim] = amount
            return R, o + d
        ax = np.zeros(3)
        ax[dim - 3] = 1
        pivot = R @ self.grip + o
        r = rot_axis(ax, amount)
        return r @ R, pivot + r @ (o - pivot)

    def search(self, R0, o0, max_evals):
        ranked = sorted(((self.cost(self.measure(R, o)), i, R, o) for i, (R, o) in enumerate(self.starts(R0, o0))), key=lambda x: x[:2])
        best = ranked[0]
        for c, _, R, o in ranked[:3]:
            step_m, step_deg = 0.03, 12.0
            while (step_m > 0.0005 or step_deg > 0.2) and self.evals < max_evals:
                moved = False
                for dim in range(6):
                    for sign in (1.0, -1.0):
                        tR, to = self.nudge(R, o, dim, sign * (step_m if dim < 3 else math.radians(step_deg)))
                        tc = self.cost(self.measure(tR, to))
                        if tc < c - 1e-9:
                            R, o, c, moved = tR, to, tc, True
                if not moved:
                    step_m *= 0.5
                    step_deg *= 0.5
            if c < best[0]:
                best = (c, 0, R, o)
        return best[2], best[3]

    def passes(self, m):
        sup = self.spec.get("support", {})
        ok = m["grip"] <= float(self.spec.get("max_gap", 0.04)) and m["depth"] <= float(self.limits.get("body_depth", 0.01))
        ok = ok and m["floor"] <= float(self.limits.get("floor_item", 0.0)) + 1e-6
        if self.has_fore:
            ok = ok and m["support"] <= float(sup.get("max_gap", 0.05))
        if self.aim.any():
            ok = ok and m["aim"] <= float(self.spec.get("max_aim_deg", 10.0)) and m["roll"] <= float(self.spec.get("max_roll_deg", 20.0))
        return ok


def euler_deg(R, order="unity"):
    """Unity's localEulerAngles (Z, then X, then Y) for a rotation matrix."""
    x = math.degrees(math.asin(max(-1.0, min(1.0, -R[1, 2]))))
    if abs(R[1, 2]) < 0.9999:
        y = math.degrees(math.atan2(R[0, 2], R[2, 2]))
        z = math.degrees(math.atan2(R[1, 0], R[1, 1]))
    else:
        y = math.degrees(math.atan2(-R[2, 0], R[0, 0]))
        z = 0.0
    return [round(v, 1) for v in (x, y, z)]


def quat(R):
    """[x, y, z, w] for a rotation matrix."""
    w = math.sqrt(max(0.0, 1 + R[0, 0] + R[1, 1] + R[2, 2])) / 2
    x = math.copysign(math.sqrt(max(0.0, 1 + R[0, 0] - R[1, 1] - R[2, 2])) / 2, R[2, 1] - R[1, 2])
    y = math.copysign(math.sqrt(max(0.0, 1 - R[0, 0] + R[1, 1] - R[2, 2])) / 2, R[0, 2] - R[2, 0])
    z = math.copysign(math.sqrt(max(0.0, 1 - R[0, 0] - R[1, 1] + R[2, 2])) / 2, R[1, 0] - R[0, 1])
    return [round(v, 5) for v in (x, y, z, w)]


def solve(raw, max_evals=2500, engine="unity"):
    """(findings, lines, results) for fit_raw.json."""
    findings, lines, results = [], [], []
    for ch in raw.get("characters", []):
        cfg = ch.get("config", {})
        for item in ch.get("items", []):
            name = str(item["item"]).rsplit("/", 1)[-1]
            if item.get("error"):
                findings.append(F("fit", "fail", "setup", "%s: %s" % (name, item["error"]), item["item"]))
                continue
            if not item.get("frames"):
                findings.append(F("fit", "fail", "setup", "%s: no frames sampled (no clip matches the fit's clips)" % name, item["item"]))
                continue
            fit = Fit(item, cfg, ch.get("forward", [0, 0, 1]))
            R0, o0 = np.array(item["t0"]["rot"], float), np.array(item["t0"]["pos"], float)
            before = fit.measure(R0, o0)
            R, o = fit.search(R0, o0, int(fit.spec.get("fit", {}).get("max_evals", max_evals)))
            after = fit.measure(R, o)
            ok = fit.passes(after)
            lines.append("%s in %s (%s, %d frames, %d tries):" % (name, item["hand"], ch.get("character", ""), fit.n, fit.evals))
            lines.append("  grip from hand   %.3f -> %.3f m" % (before["grip"], after["grip"]))
            lines.append("  into the body    %.3f -> %.3f m%s" % (before["depth"], after["depth"], "  (was at %s)" % before["at"] if before["depth"] > 0 else ""))
            if fit.has_fore:
                lines.append("  support point    %.3f -> %.3f m" % (before["support"], after["support"]))
            if fit.aim.any():
                lines.append("  aim off facing   %.1f -> %.1f deg" % (before["aim"], after["aim"]))
                lines.append("  on its side      %.1f -> %.1f deg" % (before["roll"], after["roll"]))
            pos = [round(float(v), 4) for v in o]
            res = {"character": ch.get("character", ""), "item": item["item"], "hand": item["hand"], "before": before,
                   "after": after, "pos": pos, "rot": R.tolist(), "quat": quat(R), "euler": euler_deg(R), "ok": ok}
            if engine == "unreal":  # back to Unreal's axes and centimetres: swap y and z
                M = np.array([[1, 0, 0], [0, 0, 1], [0, 1, 0]], float)
                Ru = M @ R @ M
                res["unreal"] = {"location_cm": [round(float(v) * 100, 2) for v in M @ o], "quat": quat(Ru)}
            results.append(res)
            if not ok:
                findings.append(F("fit", "fail", "animation", "%s: no placement in %s keeps it right in every frame (after the fit: grip %.3f m, body %.3f m%s): the clip's pose is the problem, not the attachment" % (
                    name, item["hand"], after["grip"], after["depth"], ", at %s" % after["at"] if after["depth"] > 0 else ""), item["item"]))
            elif not item.get("attached", True):
                findings.append(F("fit", "warn", "animation", "%s is not under %s: the value fits these poses only; attach it to the hand and fit again" % (name, item["hand"]), item["item"]))
            if engine == "unreal":
                findings.append(F("fit", "note", "animation", "%s: put it at %s cm, rotation (quat) %s in %s's space (the socket or attachment)" % (
                    name, res["unreal"]["location_cm"], res["unreal"]["quat"], item["hand"]), item["item"]))
            else:
                findings.append(F("fit", "note", "animation", "%s: set its local position to %s and rotation to %s (Euler degrees) under %s" % (
                    name, pos, res["euler"], item["hand"]), item["item"]))
    return findings, lines, results


def main(project, config_path=None, engine="unity"):
    folder = os.path.join(project, "reports", "gv")
    cfg = json.load(open(os.path.join(project, config_path), encoding="utf-8")) if config_path else {}
    raw_path = os.path.join(folder, "fit_raw.json")
    if np is None:
        print("  fit needs numpy (free: python -m pip install numpy)")
        print("FIT NOT RUN")
        return 2
    if not os.path.exists(raw_path):
        print("  the engine wrote no fit_raw.json")
        print("FIT NOT RUN")
        return 2
    with open(raw_path, encoding="utf-8") as fh:
        raw = json.load(fh)
    findings, lines, results = solve(raw, engine=engine)
    with open(os.path.join(folder, "fit_result.json"), "w", encoding="utf-8") as fh:
        json.dump({"items": results}, fh, indent=1)
    res = {"count": len(results), "findings": list(raw.get("findings", [])) + findings, "lines": lines,
           "looked_at": "Fitted %d held item(s) over %d frame(s)." % (len(results), sum(len(i.get("frames", [])) for c in raw.get("characters", []) for i in c.get("items", []))),
           "data": {"items": results}}
    return core_report.finish("fit", res, cfg, os.path.join(folder, "fit.md"))
