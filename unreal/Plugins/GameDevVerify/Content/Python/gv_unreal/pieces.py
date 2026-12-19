"""pieces CONFIG [--only PREFIX]: modular kit pieces (static meshes or Blueprints) before you build with them, as
Godot's and Unity's piece checks do. Each piece stands alone at the origin of an empty level; the editor runs the
structure and physics probes and writes reports/gv/pieces_raw.json with its visible triangles, and gv-unreal finishes
with the z-fighting search and the report (core/pieces.py, which lists the codes).
Config (verify/pieces.json): the keys of the Godot and Unity configs, in metres, on Unreal's axes (X forward, Y right,
Z up); a top's rect is [x0, y0, x1, y1]:
  {"pieces": ["/Game/Kit", "/Game/Kit/SM_Door"], "bodies": {"small": [0.3, 1.0]}, "must_fit": ["small"],
   "blocker": "small", "climber": "small", "max_slope": 40, "skip_meshes": ["Fx*"],
   "rules": {"SM_Door*": {"passes": [[-1, 0, 0], [1, 0, 0]], "blocks": [[..], [..]],
             "top": {"rect": [x0, y0, x1, y1], "low": 0.0, "high": 0.0},
             "climb": {"from": [..], "to": [..], "grounds": [{"min": [..], "max": [..]}]},
             "run": 4.0 (spacing along +X when butted in a run; 0 = stacked), "no_collision": true}}}
Collision is what the Pawn channel's world objects (WorldStatic, WorldDynamic) block: the collision box is measured
with traces from all six sides. A climb walks a kinematic capsule with CharacterMovement's defaults (45 cm steps,
slopes up to 44.76 degrees)."""
import fnmatch
import json
import math
import os

import unreal

from gv_unreal import common

STATIC = [unreal.ObjectTypeQuery.OBJECT_TYPE_QUERY1, unreal.ObjectTypeQuery.OBJECT_TYPE_QUERY2]  # WorldStatic, WorldDynamic
SHORT_SLACK, LONG_SLACK, STEP_LIFT, LEG, CLIMB_MISS = 2.0, 35.0, 12.0, 25.0, 30.0  # cm
TOP_GRID, BOX_GRID, MAX_TRIS = 8, 8, 20000
MAX_STEP, WALKABLE = 45.0, 44.76


def world():
    return unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()


def v(p):
    return unreal.Vector(float(p[0]) * 100, float(p[1]) * 100, float(p[2]) * 100)


def fmt(p):
    return "(%.2f, %.2f, %.2f)" % (p.x / 100, p.y / 100, p.z / 100)


def line(a, b):
    hit = unreal.SystemLibrary.line_trace_single_for_objects(world(), a, b, STATIC, False, [], unreal.DrawDebugTrace.NONE, True)
    if hit is None:
        return None
    t = hit.to_tuple()
    return t[5], t[7]  # impact point, impact normal


def capsule_hits(a, b, radius, half):
    hit = unreal.SystemLibrary.capsule_trace_single_for_objects(world(), a, b, radius, half, STATIC, False, [], unreal.DrawDebugTrace.NONE, True)
    return hit is not None and hit.to_tuple()[0]


def piece_paths(cfg, only, errors):
    registry = unreal.AssetRegistryHelpers.get_asset_registry()
    registry.search_all_assets(True)
    out = []
    for entry in cfg.get("pieces", []):
        entry = entry.rstrip("/")
        found = [str(d.package_name) for d in registry.get_assets_by_path(entry, recursive=False)
                 if str(d.asset_class_path.asset_name) in ("StaticMesh", "Blueprint")]
        if found:
            out += sorted(found)
        elif unreal.EditorAssetLibrary.does_asset_exist(entry):
            out.append(entry)
        else:
            errors.append("piece or folder not found: %s" % entry)
    if only:
        out = [p for p in out if p.rsplit("/", 1)[-1].startswith(only)]
    return out


class Probe:
    def __init__(self, cfg):
        self.cfg = cfg
        self.bodies = {k: (float(p[0]) * 100, float(p[1]) * 100) for k, p in cfg.get("bodies", {}).items() if len(p) >= 2} or {"default": (30.0, 100.0)}
        self.must_fit = list(cfg.get("must_fit", [])) or [next(iter(self.bodies))]
        self.subsystem = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)

    def rule_for(self, name):
        rules = self.cfg.get("rules", {})
        if name in rules:
            return rules[name]
        for k, r in rules.items():
            if ("*" in k or "?" in k) and fnmatch.fnmatchcase(name, k):
                return r
        return {}

    def check(self, path):
        name = path.rsplit("/", 1)[-1]
        rule = self.rule_for(name)
        findings, notes = [], []
        result = {"name": name, "path": path, "rule": bool(rule), "findings": findings, "notes": notes}

        def fault(code, fixer, text):
            findings.append(common.finding(code, "fail", fixer, "%s: %s" % (name, text), path))

        asset = unreal.load_asset(path)
        actor = self.subsystem.spawn_actor_from_object(asset, unreal.Vector(0, 0, 0)) if asset is not None else None
        if actor is None:
            fault("piece_load", "art", "does not load or can't be placed")
            return result
        try:
            self.structure(actor, rule, fault)
            result["tris"] = self.triangles(actor, notes)
            if "run" in rule:
                result["run"] = float(rule["run"]) * 100
            if "passes" in rule:
                self.passes([v(p) for p in rule["passes"]], fault, notes)
            if "blocks" in rule:
                self.blocks([v(p) for p in rule["blocks"]], fault)
            if "top" in rule:
                self.top(rule["top"], fault)
            if "climb" in rule:
                self.climb(rule["climb"], fault)
            if not rule:
                notes.append("no rule: structure and z-fighting only")
        finally:
            self.subsystem.destroy_actor(actor)
        return result

    def skipped(self, comp):
        return any(fnmatch.fnmatchcase(comp.get_name(), p) for p in self.cfg.get("skip_meshes", []))

    def structure(self, actor, rule, fault):
        prims = [c for c in actor.get_components_by_class(unreal.PrimitiveComponent)]
        for c in prims:
            try:
                if c.get_editor_property("body_instance").get_editor_property("simulate_physics"):
                    fault("piece_structure", "art", "%s simulates physics: a kit piece shouldn't move" % c.get_name())
            except Exception:  # noqa: BLE001 - a component without a body instance
                pass
        colliding = [c for c in prims if c.get_collision_enabled() != unreal.CollisionEnabled.NO_COLLISION]
        blocking = [c for c in colliding if c.get_collision_response_to_channel(unreal.CollisionChannel.ECC_PAWN) == unreal.CollisionResponseType.ECR_BLOCK]
        if rule.get("no_collision"):
            if blocking:
                fault("piece_structure", "art", "marked no_collision but %d component(s) block the Pawn channel" % len(blocking))
            return
        if not colliding:
            fault("piece_structure", "art", "no collision")
            return
        if not blocking:
            fault("piece_structure", "art", "its collision doesn't block the Pawn channel: players walk through it")
        origin, extent = actor.get_actor_bounds(False)
        vis_lo = [origin.x - extent.x, origin.y - extent.y, origin.z - extent.z]
        vis_hi = [origin.x + extent.x, origin.y + extent.y, origin.z + extent.z]
        box = self.collision_box(vis_lo, vis_hi)
        if box is None:
            fault("piece_structure", "art", "no trace hits its collision (no simple collision on the mesh?)")
            return
        lo, hi = box
        short = any(lo[i] > vis_lo[i] + SHORT_SLACK or hi[i] < vis_hi[i] - SHORT_SLACK for i in range(3))
        past = any(lo[i] < vis_lo[i] - LONG_SLACK or hi[i] > vis_hi[i] + LONG_SLACK for i in range(3))
        if short or past:
            m = lambda p: "(%.2f, %.2f, %.2f)" % (p[0] / 100, p[1] / 100, p[2] / 100)  # noqa: E731
            fault("piece_collision_box", "art", "collision box %s..%s doesn't match the mesh box %s..%s (%s)" % (
                m(lo), m(hi), m(vis_lo), m(vis_hi), "stops short of the mesh" if short else "reaches far past the mesh"))

    def collision_box(self, vis_lo, vis_hi):
        """The collision's box, from traces on a grid from each of the six sides of the grown mesh box."""
        grow = LONG_SLACK * 2 + 10
        lo = [vis_lo[i] - grow for i in range(3)]
        hi = [vis_hi[i] + grow for i in range(3)]
        out_lo, out_hi = [None] * 3, [None] * 3
        for axis in range(3):
            u, w = [i for i in range(3) if i != axis]
            for i in range(BOX_GRID + 1):
                for j in range(BOX_GRID + 1):
                    p = [0.0, 0.0, 0.0]
                    p[u] = lo[u] + (hi[u] - lo[u]) * (0.02 + 0.96 * i / BOX_GRID)
                    p[w] = lo[w] + (hi[w] - lo[w]) * (0.02 + 0.96 * j / BOX_GRID)
                    for sign in (-1, 1):
                        a, b = list(p), list(p)
                        a[axis], b[axis] = (lo[axis], hi[axis]) if sign < 0 else (hi[axis], lo[axis])
                        hit = line(unreal.Vector(*a), unreal.Vector(*b))
                        if hit is None:
                            continue
                        at = [hit[0].x, hit[0].y, hit[0].z][axis]
                        if sign < 0:
                            out_lo[axis] = at if out_lo[axis] is None else min(out_lo[axis], at)
                        else:
                            out_hi[axis] = at if out_hi[axis] is None else max(out_hi[axis], at)
        if None in out_lo or None in out_hi:
            return None
        return out_lo, out_hi

    def triangles(self, actor, notes):
        out = []
        for comp in actor.get_components_by_class(unreal.StaticMeshComponent):
            mesh = comp.static_mesh
            if mesh is None or self.skipped(comp) or not comp.is_visible():
                continue
            xf = comp.get_world_transform()
            for section in range(mesh.get_num_sections(0)):
                try:
                    verts, idx, normals = unreal.ProceduralMeshLibrary.get_section_from_static_mesh(mesh, 0, section)[:3]
                except Exception as e:  # noqa: BLE001 - the ProceduralMeshComponent plugin is off
                    notes.append("z-fighting not searched: %s" % e)
                    return []
                pts = [xf.transform_location(p) for p in verts]
                nrm = [xf.transform_direction(n) for n in normals] if len(normals) == len(verts) else []
                for k in range(0, len(idx) - 2, 3):
                    if len(out) >= MAX_TRIS:
                        notes.append("z-fighting searched the first %d triangles only" % MAX_TRIS)
                        return out
                    a, b, c = pts[idx[k]], pts[idx[k + 1]], pts[idx[k + 2]]
                    e1, e2 = b - a, c - a
                    n = [e1.y * e2.z - e1.z * e2.y, e1.z * e2.x - e1.x * e2.z, e1.x * e2.y - e1.y * e2.x]
                    length = math.sqrt(sum(x * x for x in n))
                    if length < 1e-6:
                        continue
                    n = [x / length for x in n]
                    if nrm:  # face the way the vertex normals do, whatever the winding
                        s = nrm[idx[k]] + nrm[idx[k + 1]] + nrm[idx[k + 2]]
                        if n[0] * s.x + n[1] * s.y + n[2] * s.z < 0:
                            n = [-x for x in n]
                    out.append([a.x, a.y, a.z, b.x, b.y, b.z, c.x, c.y, c.z] + n)
        return out

    def body_passes(self, frm, to, body):
        r, h = body[0], max(body[1], body[0] * 2)
        half = h / 2
        lift = half + STEP_LIFT
        dist = (to - frm).length()
        legs = max(int(math.ceil(dist / LEG)), 1)
        for i in range(legs):
            a = frm + (to - frm) * (i / legs)
            b = frm + (to - frm) * ((i + 1) / legs)
            up = unreal.Vector(0, 0, lift)
            if capsule_hits(a + up, b + up, r, half):
                return False
        return True

    def passes(self, ends, fault, notes):
        if len(ends) < 2:
            fault("piece_structure", "", "rule error: passes needs two points")
            return
        fits = [n for n, b in self.bodies.items() if self.body_passes(ends[0], ends[1], b) and self.body_passes(ends[1], ends[0], b)]
        stuck = [n for n in self.bodies if n not in fits]
        notes.append("gets through: %s" % (", ".join(fits) or "nobody"))
        if stuck:
            notes.append("too big: %s" % ", ".join(stuck))
        for b in self.must_fit:
            if b in stuck:
                fault("piece_passes", "level", "%s can't get through" % b)

    def blocks(self, ends, fault):
        if len(ends) < 2:
            fault("piece_structure", "", "rule error: blocks needs two points")
            return
        blocker = self.cfg.get("blocker", self.must_fit[0])
        body = self.bodies.get(blocker, (30.0, 100.0))
        for a, b in ((ends[0], ends[1]), (ends[1], ends[0])):
            if self.body_passes(a, b, body):
                fault("piece_blocks", "level", "%s walks through it from %s to %s" % (blocker, fmt(a), fmt(b)))
                return

    def top(self, spec, fault):
        rect = [float(x) * 100 for x in spec.get("rect", [-0.5, -0.5, 0.5, 0.5])]
        low = float(spec.get("low", 0.0)) * 100
        high = float(spec.get("high", spec.get("low", 0.0))) * 100
        max_slope = float(self.cfg.get("max_slope", 40))
        holes = steep = off = 0
        for i in range(TOP_GRID + 1):
            for j in range(TOP_GRID + 1):
                x = rect[0] + (rect[2] - rect[0]) * i / TOP_GRID
                y = rect[1] + (rect[3] - rect[1]) * j / TOP_GRID
                hit = line(unreal.Vector(x, y, high + 200), unreal.Vector(x, y, low - 200))
                if hit is None:
                    holes += 1
                    continue
                if math.degrees(math.acos(max(-1.0, min(1.0, hit[1].z)))) > max_slope:
                    steep += 1
                if hit[0].z < low - 3 or hit[0].z > high + 3:
                    off += 1
        probes = (TOP_GRID + 1) ** 2
        if holes:
            fault("piece_top", "art", "%d of %d probes on its top fall through" % (holes, probes))
        if steep:
            fault("piece_top", "art", "%d of %d probes land on ground steeper than %.0f°" % (steep, probes, max_slope))
        if off:
            fault("piece_top", "art", "%d of %d probes land off the expected height %.2f-%.2f m" % (off, probes, low / 100, high / 100))

    def ground(self, at, r, top):
        """The highest walkable ground under a capsule of radius r at `at`, searched from `top` down, or None."""
        best = None
        for dx, dy in ((0, 0), (0.6, 0), (-0.6, 0), (0, 0.6), (0, -0.6)):
            hit = line(unreal.Vector(at.x + dx * r, at.y + dy * r, top), unreal.Vector(at.x + dx * r, at.y + dy * r, at.z - 400))
            if hit is None or math.degrees(math.acos(max(-1.0, min(1.0, hit[1].z)))) > WALKABLE:
                continue
            best = hit[0].z if best is None else max(best, hit[0].z)
        return best

    def climb(self, spec, fault):
        frm, to = v(spec.get("from", [0, 0, 0])), v(spec.get("to", [0, 0, 0]))
        climber = self.cfg.get("climber", self.must_fit[0])
        r, h = self.bodies.get(climber, (30.0, 100.0))
        h = max(h, r * 2)
        cube = unreal.load_asset("/Engine/BasicShapes/Cube")
        extra = []
        boxes = [([-30, -30, -1], [30, 30, 0])] if frm.z >= -1 else []
        boxes += [(g["min"], g["max"]) for g in spec.get("grounds", [])]
        for lo, hi in boxes:
            lo, hi = v(lo), v(hi)
            box = self.subsystem.spawn_actor_from_object(cube, (lo + hi) * 0.5)
            box.set_actor_scale3d((hi - lo) * 0.01)
            extra.append(box)
        try:
            pos = unreal.Vector(frm.x, frm.y, frm.z)
            step = 5.0
            for _ in range(int(max(4.0, (to - frm).length() / 100 / 4.0 * 1.6) * 60) * 2):
                flat = unreal.Vector(to.x - pos.x, to.y - pos.y, 0)
                if flat.length() <= 10:
                    break
                d = flat * (min(step, flat.length()) / flat.length())
                moved = False
                for rise in range(0, int(MAX_STEP) + 1, 5):
                    nxt = unreal.Vector(pos.x + d.x, pos.y + d.y, pos.z + rise)
                    centre = unreal.Vector(nxt.x, nxt.y, nxt.z + h / 2 + 2)
                    if capsule_hits(centre, centre + unreal.Vector(0, 0, 0.1), r, h / 2):
                        continue
                    g = self.ground(nxt, r, nxt.z + 1)
                    pos = unreal.Vector(nxt.x, nxt.y, g if g is not None else nxt.z - 400)
                    moved = True
                    break
                if not moved or pos.z < min(frm.z, to.z) - 300:
                    break
            miss = max(math.hypot(to.x - pos.x, to.y - pos.y), abs(pos.z - to.z) - 10)
        finally:
            for box in extra:
                self.subsystem.destroy_actor(box)
        if miss > CLIMB_MISS:
            fault("piece_climb", "level", "%s walking from %s to %s stops %.1f m short" % (climber, fmt(frm), fmt(to), miss / 100))


def run(argv):
    cfg = common.config(argv)
    out = os.path.join(common.project(), "reports", "gv", "pieces_raw.json")
    if os.path.exists(out):
        os.remove(out)
    errors = []
    paths = piece_paths(cfg, common.arg(argv, "--only", ""), errors)
    if errors or not paths:
        for e in errors or ["no pieces matched (set \"pieces\" in the config: folders or assets)"]:
            unreal.log_warning("GV|   " + e)
        return
    common.new_temp_level("GV_Pieces")
    probe = Probe(cfg)
    pieces = [probe.check(p) for p in paths]
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8", newline="\n") as fh:
        json.dump({"unit": 0.01, "up": 2, "pieces": pieces}, fh)
    unreal.log("GV| probed %d piece(s); z-fighting next" % len(pieces))
