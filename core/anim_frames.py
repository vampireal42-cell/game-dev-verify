"""Frame-by-frame animation rules for Unity and Unreal, ported from Godot's GVAnimCheck: the engine samples every
clip (bone poses, soles, held items) into reports/gv/anim_frames.json and this judges the samples.

  foot_sink         a sole goes into the floor                                                      FAIL
  foot_float        no foot touches the floor in a clip that isn't airborne                          FAIL
  foot_slide        a planted foot slides (clip speed from "speeds" for in-place walks)              FAIL
  foot_no_stance    a moving clip where a foot is on the floor for less than limits.stance          FAIL
  footstep_event    a footstep event with no foot landing near it, or a landing with no event       WARN
  pop               a bone turning more than limits.pop_deg (at 30 fps) in one frame                WARN
  loop              a looping clip whose last frame is off from its first                            WARN
  held_grip         a held item's grip more than max_gap from the hand                               FAIL
  held_through_body a held item inside the body (capsules along the bones, body_radius / radii)      FAIL
  held_in_floor     a held item below the floor                                                      FAIL
  held_support      the second hand more than support.max_gap from its point on the item             FAIL
  held_aim / held_roll  an aimed item pointing away from where the character faces / on its side     WARN

anim_frames.json (metres, y up): {"character", "forward": [x, y, z], "clips": [{"clip", "loops", "fps", "length",
  "speed", "airborne", "events": [t, ...], "bones": [names], "parents": [index or -1],
  "frames": [{"t", "locals": [[qx, qy, qz, qw, px, py, pz], ...], "globals": [[x, y, z], ...],
              "soles": [[x, y, z], ...], "held": [{"missing", "grip", "hand", "points": [[x, y, z], ...],
              "support": [x, y, z] or null, "support_hand": [x, y, z] or null, "barrel": [..], "up": [..]}]}]}]}
"""
import fnmatch
import math

DEFAULT_LIMITS = {"stance": 0.25, "contact": 0.02, "sink": 0.02, "float": 0.05, "slide": 0.05, "loop_m": 0.02,
                  "loop_deg": 5.0, "pop_deg": 45.0, "event_window": 0.1, "body_depth": 0.01, "floor_item": 0.0}


def any_match(name, globs):
    return any(fnmatch.fnmatchcase(name.lower(), g.lower()) for g in globs)


def dist(a, b):
    return math.sqrt(sum((a[i] - b[i]) ** 2 for i in range(3)))


def quat_angle(a, b):
    """Degrees between two rotations given as [x, y, z, w]."""
    d = abs(sum(a[i] * b[i] for i in range(4)))
    return math.degrees(2 * math.acos(min(1.0, d)))


def angle(u, v):
    lu, lv = math.sqrt(sum(x * x for x in u)), math.sqrt(sum(x * x for x in v))
    if lu < 1e-9 or lv < 1e-9:
        return 0.0
    return math.degrees(math.acos(max(-1.0, min(1.0, sum(u[i] * v[i] for i in range(3)) / (lu * lv)))))


def roll_deg(barrel, up):
    """How far the item's up axis is tilted from the world's up, around its barrel."""
    b = [x / (math.sqrt(sum(y * y for y in barrel)) or 1) for x in barrel]
    world_up = [0.0, 1.0, 0.0]
    side = [b[1] * world_up[2] - b[2] * world_up[1], b[2] * world_up[0] - b[0] * world_up[2], b[0] * world_up[1] - b[1] * world_up[0]]
    if math.sqrt(sum(x * x for x in side)) < 1e-6:
        return 0.0
    want = [side[1] * b[2] - side[2] * b[1], side[2] * b[0] - side[0] * b[2], side[0] * b[1] - side[1] * b[0]]
    if want[1] < 0:
        want = [-x for x in want]
    return angle(up, want)


def seg_dist(p, a, b):
    ab = [b[i] - a[i] for i in range(3)]
    ap = [p[i] - a[i] for i in range(3)]
    ll = sum(x * x for x in ab)
    t = 0.0 if ll < 1e-12 else max(0.0, min(1.0, sum(ap[i] * ab[i] for i in range(3)) / ll))
    return dist(p, [a[i] + ab[i] * t for i in range(3)])


class Judge:
    def __init__(self, config, character=""):
        self.cfg = config
        self.limits = dict(DEFAULT_LIMITS)
        self.limits.update(config.get("limits", {}))
        self.findings = []
        self.character = character

    def add(self, check, level, text, clip="", t=-1.0):
        where = '%s "%s"' % (self.character, clip) if clip else self.character
        when = " at %.2f s" % t if t >= 0 else ""
        self.findings.append({"check": check, "level": level, "fixer": "animation", "text": "%s%s: %s" % (where, when, text), "node": clip})

    def clip(self, c, forward):
        frames = c.get("frames", [])
        if not frames:
            return
        times = [f["t"] for f in frames]
        self.feet(c, frames, times, forward)
        self.held(c, frames, times, forward)
        self.pops(c, frames, times)
        if c.get("loops") and len(frames) > 1:
            self.loop(c, frames)

    def feet(self, c, frames, times, forward):
        feet = self.cfg.get("feet", [])
        if not feet or not frames[0].get("soles"):
            return
        clip = c["clip"]
        floor_y = float(self.cfg.get("floor_y", 0.0))
        contact = floor_y + self.limits["contact"]
        speed = float(c.get("speed", 0.0))
        expected = [-forward[i] * speed for i in range(3)]
        airborne = c.get("airborne", False)
        lowest_all = float("inf")
        touchdowns = []
        n = len(frames)
        for f, foot in enumerate(feet):
            name = foot.get("bone", "?") if isinstance(foot, dict) else str(foot)
            sink, sink_t, slide, slide_t, planted_frames, start = 0.0, 0.0, 0.0, 0.0, 0, -1
            for i in range(n):
                sole = frames[i]["soles"][f]
                lowest_all = min(lowest_all, sole[1])
                if floor_y - sole[1] > sink:
                    sink, sink_t = floor_y - sole[1], times[i]
                planted = sole[1] <= contact
                planted_frames += planted
                was = i > 0 and frames[i - 1]["soles"][f][1] <= contact
                if planted and not was and i > 0:
                    touchdowns.append(times[i])
                if planted and start < 0:
                    start = i
                if start >= 0 and (not planted or i == n - 1):
                    end = (i if planted else i - 1) - 1
                    first = start + 1  # touchdown and toe-off frames still move
                    a = frames[min(first, n - 1)]["soles"][f]
                    for k in range(first + 1, end + 1):
                        b = frames[k]["soles"][f]
                        dt = times[k] - times[first]
                        off = math.hypot(b[0] - a[0] - expected[0] * dt, b[2] - a[2] - expected[2] * dt)
                        if off > slide:
                            slide, slide_t = off, times[k]
                    start = -1
            if sink > self.limits["sink"]:
                self.add("foot_sink", "fail", "%s goes %.2f m into the floor" % (name, sink), clip, sink_t)
            share = planted_frames / max(1.0, float(n))
            if speed > 0 and not airborne and share < self.limits["stance"]:
                self.add("foot_no_stance", "fail", "%s is on the floor for %d%% of the clip (a walk or run plants each foot for about a third to two thirds): lower the hips as the legs spread" % (name, round(share * 100)), clip)
            if slide > self.limits["slide"] and not airborne:
                self.add("foot_slide", "fail", "%s slides %.2f m while planted (clip speed %.2f m/s; set \"speeds\" if it moves)" % (name, slide, speed), clip, slide_t)
            if c.get("loops") and n > 1 and frames[0]["soles"][f][1] <= contact and frames[n - 2]["soles"][f][1] > contact:
                touchdowns.append(0.0)
        if not airborne and lowest_all - floor_y > self.limits["float"]:
            self.add("foot_float", "fail", "no foot touches the floor in the whole clip: lowest sole %.2f m above it" % (lowest_all - floor_y), clip)
        events = c.get("events", [])
        if not events:
            return
        window, length = self.limits["event_window"], float(c.get("length", 0.0))

        def near(t, others):
            return any(abs(t - o) <= window or (length > 0 and abs(abs(t - o) - length) <= window) for o in others)
        for e in events:
            if not near(e, touchdowns):
                self.add("footstep_event", "warn", "footstep event at %.2f s with no foot landing within %.2f s" % (e, window), clip, e)
        for td in touchdowns:
            if not near(td, events):
                self.add("footstep_event", "warn", "a foot lands at %.2f s with no footstep event" % td, clip, td)

    def radius(self, bone):
        radii = self.cfg.get("radii", {})
        if isinstance(radii, dict):
            for k, r in radii.items():
                if fnmatch.fnmatchcase(bone, k):
                    return float(r)
        return float(self.cfg.get("body_radius", 0.07))

    def depth(self, points, frame, bones, parents, ignore):
        """How deep the deepest point goes into a capsule along a bone (to its parent), and which bone."""
        best, where = 0.0, ""
        g = frame.get("globals", [])
        for i, p in enumerate(parents):
            if p < 0 or i >= len(g) or any_match(bones[i], ignore) or any_match(bones[p], ignore):
                continue
            if dist(g[i], g[p]) < 0.05:
                continue
            r = self.radius(bones[p])
            for pt in points:
                d = r - seg_dist(pt, g[p], g[i])
                if d > best:
                    best, where = d, bones[p]
        return best, where

    def held(self, c, frames, times, forward):
        specs = self.cfg.get("held", [])
        clip = c["clip"]
        floor_y = float(self.cfg.get("floor_y", 0.0))
        for h, spec in enumerate(specs):
            item = str(spec.get("item") or spec.get("bone", "")).rsplit("/", 1)[-1]
            gap = depth = under = support = aim = roll = 0.0
            gap_t = depth_t = under_t = support_t = aim_t = roll_t = 0.0
            bone = ""
            aiming = any_match(clip, spec.get("aim_clips", []))
            ignore = spec.get("ignore_bones", [spec.get("hand", "")])
            for i, fr in enumerate(frames):
                s = fr["held"][h]
                if s.get("missing"):
                    self.add("held_item", "fail", "held item '%s' not found" % spec.get("item", ""), clip)
                    break
                g = dist(s["grip"], s["hand"])
                if g > gap:
                    gap, gap_t = g, times[i]
                d, b = self.depth(s.get("points", []), fr, c.get("bones", []), c.get("parents", []), ignore)
                if d > depth:
                    depth, depth_t, bone = d, times[i], b
                low = min((p[1] for p in s.get("points", [])), default=floor_y)
                if floor_y - low > under:
                    under, under_t = floor_y - low, times[i]
                if s.get("support") is not None and any_match(clip, spec.get("support_clips", ["*"])):
                    sg = dist(s["support"], s["support_hand"]) if s.get("support_hand") is not None else float("inf")
                    if sg > support:
                        support, support_t = sg, times[i]
                if aiming and s.get("barrel"):
                    a = angle(s["barrel"], forward)
                    if a > aim:
                        aim, aim_t = a, times[i]
                    r = roll_deg(s["barrel"], s.get("up", [0, 1, 0]))
                    if r > roll:
                        roll, roll_t = r, times[i]
            else:
                if gap > float(spec.get("max_gap", 0.04)):
                    self.add("held_grip", "fail", "%s's grip is %.2f m from the hand" % (item, gap), clip, gap_t)
                if depth > self.limits["body_depth"]:
                    self.add("held_through_body", "fail", "%s goes %.2f m into the body at %s" % (item, depth, bone), clip, depth_t)
                if under > self.limits["floor_item"]:
                    self.add("held_in_floor", "fail", "%s goes %.2f m into the floor" % (item, under), clip, under_t)
                sup = spec.get("support", {})
                if sup and support > float(sup.get("max_gap", 0.05)):
                    self.add("held_support", "fail", "%s's %s is %s from %s" % (item, sup.get("point", "?"), "%.2f m" % support if support < float("inf") else "not found", sup.get("hand", "?")), clip, support_t)
                if aiming and roll > float(spec.get("max_roll_deg", 20.0)):
                    self.add("held_roll", "warn", "%s is turned %.0f° on its side (its %s isn't up)" % (item, roll, spec.get("up", "+y")), clip, roll_t)
                if aiming and aim > float(spec.get("max_aim_deg", 10.0)):
                    self.add("held_aim", "warn", "%s points %.0f° away from where the character faces (barrel %s)" % (item, aim, spec.get("barrel", "+z")), clip, aim_t)

    def pops(self, c, frames, times):
        limit = self.limits["pop_deg"] * (30.0 / max(float(c.get("fps", 30.0)), 1.0))
        worst, worst_t, worst_bone = 0.0, 0.0, ""
        bones = c.get("bones", [])
        for i in range(1, len(frames)):
            a, b = frames[i - 1]["locals"], frames[i]["locals"]
            for k in range(min(len(a), len(b))):
                deg = quat_angle(a[k][:4], b[k][:4])
                if deg > worst:
                    worst, worst_t, worst_bone = deg, times[i], bones[k] if k < len(bones) else str(k)
        if worst > limit:
            self.add("pop", "warn", "%s turns %.0f° in one frame (limit %.0f°): a snap" % (worst_bone, worst, limit), c["clip"], worst_t)

    def loop(self, c, frames):
        a, b = frames[0]["locals"], frames[-1]["locals"]
        bones = c.get("bones", [])
        moved = []
        for k in range(min(len(a), len(b))):
            m = dist(a[k][4:7], b[k][4:7])
            deg = quat_angle(a[k][:4], b[k][:4])
            if m > self.limits["loop_m"] or deg > self.limits["loop_deg"]:
                moved.append((max(m / self.limits["loop_m"], deg / self.limits["loop_deg"]),
                              "%s %s" % (bones[k] if k < len(bones) else k, ("%.2f m" % m) if m > self.limits["loop_m"] else ("%.0f°" % deg))))
        if moved:
            moved.sort(key=lambda x: -x[0])
            self.add("loop", "warn", "loops with a jump: the last frame is off from the first by %s" % ", ".join(x[1] for x in moved[:4]), c["clip"])


def judge(raw, config):
    """(findings, lines, frames looked at) for an engine's anim_frames.json."""
    out, lines, frames = [], [], 0
    for ch in raw.get("characters", [raw]):
        cfg = dict(config)
        cfg.update(ch.get("config", {}))
        j = Judge(cfg, ch.get("character", ""))
        forward = ch.get("forward", [0, 0, 1])
        for c in ch.get("clips", []):
            before = len(j.findings)
            j.clip(c, forward)
            frames += len(c.get("frames", []))
            lines.append("%-40s %d frames%s" % ('%s "%s"' % (ch.get("character", ""), c["clip"]), len(c.get("frames", [])),
                                                "" if len(j.findings) == before else "  (%d problem(s))" % (len(j.findings) - before)))
        out += j.findings
    return out, lines, frames


def main(project, config_path=None, engine="unity"):
    """Finishes the anim report: the engine's own findings (anim_raw.json) plus the frame rules on its samples."""
    import json
    import os
    import report as core_report
    cfg = json.load(open(os.path.join(project, config_path), encoding="utf-8")) if config_path else {}
    folder = os.path.join(project, "reports", "gv")
    raw_path, frames_path = os.path.join(folder, "anim_raw.json"), os.path.join(folder, "anim_frames.json")
    if not os.path.exists(raw_path) or not os.path.exists(frames_path):
        print("  the engine wrote no anim_raw.json / anim_frames.json")
        print("ANIM NOT RUN")
        return 2
    with open(raw_path, encoding="utf-8") as fh:
        raw = json.load(fh)
    with open(frames_path, encoding="utf-8") as fh:
        frames = json.load(fh)
    found, lines, looked = judge(frames, {})
    res = {"count": int(raw.get("count", 0)), "findings": list(raw.get("findings", [])) + found,
           "lines": list(raw.get("lines", [])) + lines}
    clips = sum(len(c.get("clips", [])) for c in frames.get("characters", []))
    res["looked_at"] = "%s Sampled %d clip(s) of %d character(s), %d frame(s)." % (
        raw.get("looked_at", ""), clips, len(frames.get("characters", [])), looked)
    return core_report.finish("anim", res, cfg, os.path.join(folder, "anim.md"))
