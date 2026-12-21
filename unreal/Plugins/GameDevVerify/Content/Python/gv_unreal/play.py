"""The play checks: they play a map in the editor (Play In Editor, no window) with Enhanced Input actions
injected as if a player pressed them, one game frame at a time (1/60 s each).
  monkey CONFIG        random presses of the project's actions, one run per seed: errors logged, positions
                       that aren't numbers, things that fall out of the world; each run is saved as a replay
  determinism CONFIG   the same inputs twice: the first frame and actor where the runs differ
  replay CONFIG|FILE   recorded inputs played again: errors, and actors that end somewhere else
  bot CONFIG           heads for each goal along the navigation mesh with the move action, jumping when blocked
                       "effects": {"Goal_Door": [{"actor": "Door", "property": "location.z", "equals": 3.0}],
                                   "Goal_Lamp": [{"actor": "Lamp", "property": "PointLightComponent.intensity"}]},
                       "effect_seconds": 1: what reaching a goal should change. Read when the bot sets off and
                       effect_seconds after it arrives; unchanged (or not "equals") is bot_no_effect, FAIL.
                       property: location, location.x/y/z (metres), hidden, a Component.property, or the actor's own
gv-unreal starts the editor with -UseFixedTimeStep -FPS=60 for these, so a run repeats exactly.
Replays (verify/replays/*.json, reports/gv/monkey/*.json): {"scene": "/Game/Maps/L_Play", "seed": 1, "frames": 300,
  "events": [{"frame": 5, "action": "/Game/Input/IA_Move", "value": [1, 0]}, ...], "end": {"Player": [x, y, z]}, "route": {"10": {"Player": [x, y, z]}, ...}}  (end and route saved by the first run)
An event holds its value from that frame on; 0 or [0, 0] lets go. Positions are metres, Z up. "Player" is the
player's pawn; other names are actor labels (the names in the Outliner)."""
import glob
import json
import math
import os
import random
import re

import unreal

from gv_unreal import common

FPS = 60.0
ERROR = re.compile(r"Blueprint Runtime Error: (.*)|^\[[^\]]*\]\[[^\]]*\](?!LogPython)(\w+): Error: (.*)|Ensure condition failed: (.*)")
NOISE = re.compile(r"LogPython|GV\||Shader|DerivedData|LogInit|SourceControl|LogStreaming: Error: Couldn't find file for package /Engine")


def editor():
    return unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)


def game_world():
    return unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()


def metres(v):
    return [round(v.x / 100, 4), round(v.y / 100, 4), round(v.z / 100, 4)]


def input_subsystem(w):
    """The EnhancedInputLocalPlayerSubsystem of the game world's first player (Python has no getter for it; an
    ended play session's subsystems can still be in memory: this session's local player is the newest)."""
    pc = unreal.GameplayStatics.get_player_controller(w, 0)
    player = None
    try:
        player = pc.get_editor_property("player")
    except Exception:  # noqa: BLE001
        pass
    found = [o for o in unreal.ObjectIterator(unreal.EnhancedInputLocalPlayerSubsystem) if "Default__" not in o.get_path_name()]
    mine = [o for o in found if player is not None and o.get_outer() == player]
    if mine:
        return mine[0]

    def number(o):  # each play session makes a new LocalPlayer_N: the newest is this one's
        m = re.search(r"LocalPlayer_(\d+)", o.get_path_name())
        return int(m.group(1)) if m else -1
    return max(found, key=number) if found else None


def actions(patterns=None):
    """Input Action assets: those the config names, else every one a mapping context under /Game maps."""
    if patterns:
        return [str(d.package_name) for d in common.assets(patterns, ("InputAction",))]
    mapped = set()
    for d in common.assets(["/Game/*"], ("InputMappingContext",)):
        ctx = unreal.load_asset(str(d.package_name))
        try:
            for m in ctx.get_editor_property("default_key_mappings").get_editor_property("mappings"):
                a = m.get_editor_property("action")
                if a:
                    mapped.add(a.get_path_name().split(".")[0])
        except Exception:  # noqa: BLE001 - older layout
            for m in ctx.get_editor_property("mappings"):
                a = m.get_editor_property("action")
                if a:
                    mapped.add(a.get_path_name().split(".")[0])
    return sorted(mapped)


def axes(action_path):
    kind = unreal.load_asset(action_path).get_editor_property("value_type")
    return {unreal.InputActionValueType.BOOLEAN: 0, unreal.InputActionValueType.AXIS1D: 1,
            unreal.InputActionValueType.AXIS2D: 2}.get(kind, 3)


def random_plan(seed, frames, paths, hold=(5, 40)):
    """Events from the seed alone: at most two actions held at once, each for hold [min, max] frames."""
    rng = random.Random(seed)
    kinds = {p: axes(p) for p in paths}
    events, held = [], {}
    for frame in range(frames):
        for p, until in list(held.items()):
            if frame >= until:
                del held[p]
                events.append({"frame": frame, "action": p, "value": [0] * kinds[p] if kinds[p] > 1 else 0})
        if len(held) < 2 and rng.random() < 0.15:
            p = rng.choice(paths)
            if p in held:
                continue
            k = kinds[p]
            if k >= 2:
                angle = rng.random() * 2 * math.pi
                value = [round(math.cos(angle), 3), round(math.sin(angle), 3)] + [0] * (k - 2)
            else:
                value = 1
            held[p] = frame + rng.randint(hold[0], hold[1])
            events.append({"frame": frame, "action": p, "value": value})
    return events


class Run:
    """One play of a map: events in, snapshots and errors out."""

    def __init__(self, scene, frames, events, track=None, every=10, kill_y=None, on_frame=None, watches=None):
        self.scene, self.frames, self.events = scene, frames, sorted(events, key=lambda e: e["frame"])
        self.watches = watches or []  # values sampled with each snapshot (a replay's "watch")
        self.watched = {}
        self.track, self.every, self.kill_y, self.on_frame = track, every, kill_y, on_frame
        self.frame = -1
        self.held = {}
        self.snapshots = {}   # frame -> {label: [x, y, z]}
        self.errors = []      # (frame, text)
        self.out = None       # (frame, label, what)
        self.end = {}
        self.stopped = False
        self.assets = {}
        self.log_pos = 0

    def actors(self, w):
        pawn = unreal.GameplayStatics.get_player_pawn(w, 0)
        found = {}
        if pawn:
            found["Player"] = pawn
        for a in unreal.GameplayStatics.get_all_actors_of_class(w, unreal.Actor):
            label = a.get_actor_label()
            if self.track is not None:
                if label in self.track:
                    found[label] = a
                continue
            root = a.get_editor_property("root_component")
            engine = isinstance(a, (unreal.Controller, unreal.Info, unreal.Light, unreal.PlayerCameraManager, unreal.TargetPoint, unreal.PlayerStart)) or "GameplayDebugger" in a.get_class().get_name()
            if a != pawn and root and root.get_editor_property("mobility") == unreal.ComponentMobility.MOVABLE and not engine:
                found[label] = a
        return found

    def inject(self, sub):
        for e in [e for e in self.events if e["frame"] == self.frame]:
            v = e["value"]
            if v in (0, [0, 0], [0, 0, 0], 0.0) or (isinstance(v, list) and not any(v)):
                self.held.pop(e["action"], None)
            else:
                self.held[e["action"]] = v
        for path, v in self.held.items():
            a = self.assets.get(path) or self.assets.setdefault(path, unreal.load_asset(path))
            vec = unreal.Vector(*(list(v) + [0, 0, 0])[:3]) if isinstance(v, list) else unreal.Vector(float(v), 0, 0)
            sub.inject_input_vector_for_action(a, vec, [], [])

    def step(self, w, sub):
        """One game frame. Returns False when the run is over."""
        self.frame += 1
        self.inject(sub)
        if self.frame % self.every == 0 or self.frame >= self.frames - 1:
            snap = {}
            for label, a in self.actors(w).items():
                p = metres(a.get_actor_location())
                snap[label] = p
                if self.out is None and any(math.isnan(c) or math.isinf(c) for c in p):
                    self.out = (self.frame, label, "isn't a number (%s)" % p)
                elif self.out is None and self.kill_y is not None and p[2] < self.kill_y:
                    self.out = (self.frame, label, "fell out of the world (%.1f m)" % p[2])
            self.snapshots[self.frame] = snap
            self.end = snap
            if self.watches:
                self.watched[self.frame] = {watch_key(wt): watch(w, wt) for wt in self.watches}
        if self.frame % 5 == 0:
            self.read_log()
        if self.on_frame and self.on_frame(self, w, sub) is False:
            return False
        return self.frame < self.frames - 1

    def read_log(self):
        unreal.SystemLibrary.execute_console_command(None, "FLUSHLOG")
        path = os.environ.get("GV_LOG", "")
        if not path or not os.path.exists(path):
            return
        with open(path, encoding="utf-8", errors="replace") as fh:
            fh.seek(self.log_pos)
            text = fh.read()
            self.log_pos = fh.tell()
        for line in text.splitlines():
            if NOISE.search(line):
                continue
            m = ERROR.search(line)
            if m:
                msg = m.group(1) or m.group(3) or m.group(4) or ""
                msg = re.sub(r"^Blueprint Runtime Error: ", "", msg)
                msg = re.sub(r"\s+", " ", msg).strip()
                if not any(msg == t for _, t in self.errors):
                    self.errors.append((self.frame, msg))

    def mark_log(self):
        path = os.environ.get("GV_LOG", "")
        unreal.SystemLibrary.execute_console_command(None, "FLUSHLOG")
        self.log_pos = os.path.getsize(path) if path and os.path.exists(path) else 0

    def replay(self, seed=None):
        return {"scene": self.scene, "seed": seed, "frames": self.frame + 1, "events": [e for e in self.events if e["frame"] <= self.frame],
                "end": self.end}


class Player:
    """Plays a queue of runs one after the other over editor ticks, then calls done(runs)."""

    def __init__(self, runs, done):
        self.queue, self.done, self.finished = list(runs), done, []
        self.run, self.stage, self.wait, self.handle = None, None, 0, None

    def start(self):
        self.handle = unreal.register_slate_post_tick_callback(self.tick)

    def tick(self, _dt):
        try:
            if self.wait > 0:
                self.wait -= 1
                return
            if self.run is None:
                if getattr(self, "gc", False):
                    unreal.SystemLibrary.collect_garbage()
                    self.gc = False
                if not self.queue:
                    unreal.unregister_slate_post_tick_callback(self.handle)
                    return self.done(self.finished)
                self.run = self.queue.pop(0)
                if not unreal.EditorAssetLibrary.does_asset_exist(self.run.scene):
                    raise RuntimeError("map not found: %s" % self.run.scene)
                if not editor().load_level(self.run.scene):
                    raise RuntimeError("could not open map: %s" % self.run.scene)
                self.run.prepare = getattr(self.run, "prepare", None)
                if self.run.prepare:
                    self.run.prepare()
                self.stage, self.waited = "preparing", 0
            if self.stage == "preparing":
                if getattr(self.run, "ready", None) and not self.run.ready(self.waited):
                    self.waited += 1
                    if self.waited > 3000:
                        raise RuntimeError("level preparation timed out on %s" % self.run.scene)
                    return
                self.run.mark_log()
                editor().editor_request_begin_play()
                self.stage, self.waited = "starting", 0
                return
            w = game_world()
            if self.stage == "starting":
                self.waited += 1
                if self.waited > 1200:
                    raise RuntimeError("play in editor didn't start on %s" % self.run.scene)
                if w is None or unreal.GameplayStatics.get_world_delta_seconds(w) <= 0 or unreal.GameplayStatics.get_player_pawn(w, 0) is None:
                    return
                self.sub = input_subsystem(w)
                self.stage = "playing"
            if self.stage == "playing":
                if not self.run.step(w, self.sub):
                    self.run.read_log()
                    editor().editor_request_end_play()
                    self.finished.append(self.run)
                    self.gc = True
                    self.run, self.stage, self.wait = None, None, 20
        except Exception as e:  # noqa: BLE001 - reported, and the editor still stops
            unreal.log_error("GV| %s" % e)
            try:
                editor().editor_request_end_play()
            except Exception:  # noqa: BLE001
                pass
            if self.run is not None:
                self.run.failed = str(e)
                self.finished.append(self.run)
            self.run, self.stage, self.wait = None, None, 20


def scene_name(scene):
    return scene.rsplit("/", 1)[-1]


def errors_to_findings(check, run, name):
    found = []
    for frame, text in run.errors:
        found.append(common.finding(check, "fail", "code", "%s: by frame %d (%.1f s): %s" % (name, frame, frame / FPS, text), name))
    return found


def save_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=1)


def finish(name, count, found, lines, looked_at, cfg):
    common.finish(name, {"count": count, "findings": found, "lines": lines, "looked_at": looked_at}, cfg)
    common.done()


# -- monkey -----------------------------------------------------------------------------------------------
def monkey(argv):
    cfg = common.config(argv)
    scene, frames = cfg.get("scene", ""), cfg.get("frames", 900)
    paths = actions(cfg.get("actions"))
    skip = cfg.get("skip", [])
    paths = [p for p in paths if not common.glob(p, skip)] if skip else paths
    runs = []
    for seed in cfg.get("seeds", [1, 2, 3]):
        r = Run(scene, frames, random_plan(seed, frames, paths, cfg.get("hold", [5, 40])), track=cfg.get("track"), kill_y=cfg.get("kill_y", -50))
        r.seed = seed
        runs.append(r)

    def done(finished):
        found, lines = [], []
        folder = os.path.join(common.project(), "reports", "gv", "monkey")
        for r in finished:
            label = "%s seed %d" % (scene_name(scene), r.seed)
            if getattr(r, "failed", None):
                found.append(common.finding("monkey_error", "fail", "", "%s: the run stopped: %s" % (label, r.failed)))
                continue
            file = os.path.join(folder, "%s_seed%d.json" % (scene_name(scene), r.seed))
            save_json(file, r.replay(r.seed))
            rel = os.path.relpath(file, common.project()).replace("\\", "/")
            for f in errors_to_findings("monkey_error", r, label):
                f["text"] += " (replay it: gv-unreal replay %s)" % rel
                found.append(f)
            if r.out:
                frame, who, what = r.out
                found.append(common.finding("monkey_nan" if "number" in what else "monkey_out", "fail", "code",
                                            "%s: %s %s at frame %d (replay it: gv-unreal replay %s)" % (label, who, what, frame, rel), who))
            lines.append("%-24s %d frame(s), %d input event(s), %d error(s); replay %s" % (label, r.frame + 1, len(r.events), len(r.errors), rel))
        lines.append("actions pressed: %s" % ", ".join(p.rsplit("/", 1)[-1] for p in paths))
        finish("monkey", len(finished), found, lines, "Looked at %d run(s) of %d frame(s)." % (len(finished), frames), cfg)

    Player(runs, done).start()


# -- determinism ------------------------------------------------------------------------------------------
def determinism(argv):
    cfg = common.config(argv)
    scene, frames, every = cfg.get("scene", ""), cfg.get("frames", 600), cfg.get("every", 10)
    if cfg.get("replay"):
        rp = json.load(open(os.path.join(common.project(), cfg["replay"]), encoding="utf-8"))
        scene, frames, events = rp.get("scene", scene), rp.get("frames", frames), rp["events"]
    else:
        events = random_plan(cfg.get("seed", 1), frames, actions(cfg.get("actions")))
    runs = [Run(scene, frames, events, track=cfg.get("track"), every=every) for _ in range(2)]
    tol = cfg.get("tolerance", 0.001)

    def done(finished):
        found, lines = [], []
        if len(finished) < 2 or any(getattr(r, "failed", None) for r in finished):
            found.append(common.finding("determinism_split", "fail", "", "%s: a run stopped: %s" % (scene_name(scene), [getattr(r, "failed", "") for r in finished])))
            return finish("determinism", 1, found, lines, "The runs didn't finish.", cfg)
        a, b = finished
        split = None
        for frame in sorted(set(a.snapshots) & set(b.snapshots)):
            for label in sorted(set(a.snapshots[frame]) | set(b.snapshots[frame])):
                pa, pb = a.snapshots[frame].get(label), b.snapshots[frame].get(label)
                if pa is None or pb is None:
                    split = (frame, label, "is in one run only")
                    break
                d = math.dist(pa, pb)
                if d > tol:
                    split = (frame, label, "is %.3f m apart: %s, then %s" % (d, pa, pb))
                    break
            if split:
                break
        if split:
            frame, label, what = split
            found.append(common.finding("determinism_split", "fail", "code",
                "%s: the same inputs played twice split at frame %d (%.2f s): %s %s (an unseeded random, wall-clock time, or an order that depends on something else)" % (
                    scene_name(scene), frame, frame / FPS, label, what), label))
        tracked = sorted(a.end)
        lines.append("%s: %d frame(s) twice, compared every %d frame(s): %s" % (scene_name(scene), frames, every, ", ".join(tracked)))
        finish("determinism", len(tracked) or 1, found, lines, "Looked at %d actor(s) over %d frame(s)." % (len(tracked), frames), cfg)

    Player(runs, done).start()


# -- replay -----------------------------------------------------------------------------------------------
def replay(argv):
    path = common.arg(argv, "--config", "")
    full = path if os.path.isabs(path) else os.path.join(common.project(), path)
    data = json.load(open(full, encoding="utf-8"))
    if "events" in data:
        cfg, files = {}, [full]
    else:
        cfg = data
        files = sorted(f for pat in cfg.get("replays", ["verify/replays/*.json"]) for f in glob.glob(os.path.join(common.project(), pat)))
    tol = cfg.get("tolerance", 0.05)
    runs = []
    for f in files:
        rp = json.load(open(f, encoding="utf-8"))
        r = Run(rp["scene"], rp.get("frames", 300), rp["events"], track=sorted(rp["end"]) if rp.get("end") else None,
                every=int(rp.get("every", 10)), watches=rp.get("watch"))
        r.file, r.recorded = f, rp
        runs.append(r)

    def done(finished):
        found, lines = [], []
        for r in finished:
            rel = os.path.relpath(r.file, common.project()).replace("\\", "/")
            if getattr(r, "failed", None):
                found.append(common.finding("replay_error", "fail", "", "%s: the run stopped: %s" % (rel, r.failed)))
                continue
            found += errors_to_findings("replay_error", r, rel)
            end = r.recorded.get("end")
            if not end:  # a new or hand-written replay: this run's end and route are what later runs must match
                r.recorded["end"] = r.end
                r.recorded["route"] = {str(f): v for f, v in r.snapshots.items()}
                if r.watched:
                    r.recorded["watched"] = {str(f): v for f, v in r.watched.items()}
                save_json(r.file, r.recorded)
                lines.append("%-40s had no end: saved this run's end and route (look at it once)" % rel)
                continue
            # The route on the way: a change can leave the end where it was and still change what happens (a
            # jump that no longer goes as high lands in the same place). The first frame that's off says it.
            now = {str(f): v for f, v in r.snapshots.items()}
            for frame in sorted(r.recorded.get("route", {}), key=int):
                was, at = r.recorded["route"][frame], now.get(frame)
                if not at:
                    continue
                off = sorted(((math.dist(w, at[k]), k, w, at[k]) for k, w in was.items() if at.get(k)), reverse=True)
                if off and off[0][0] > tol:
                    d, label, w, h = off[0]
                    found.append(common.finding("replay_diverged", "fail", "code", "%s: %s left the recorded route at frame %s: %s, was %s (%.2f m off): the game plays the same inputs differently" % (
                        rel, label, frame, h, w, d), label))
                    break
            worst = None
            for label, want in end.items():
                have = r.end.get(label)
                d = math.dist(want, have) if have else float("inf")
                if d > tol and (worst is None or d > worst[1]):
                    worst = (label, d, want, have)
            if worst:
                label, d, want, have = worst
                found.append(common.finding("replay_diverged", "fail", "code", "%s: %s ends %s from where it did when it was recorded (%s, now %s): the game plays the same inputs differently" % (
                    rel, label, "%.2f m" % d if have else "missing", want, have), label))
            lines.append("%-40s %d frame(s), %d event(s): %s" % (rel, r.frame + 1, len(r.events), "diverged" if worst else "same end"))
        finish("replay", len(finished), found, lines, "Looked at %d replay(s)." % len(finished), cfg)

    Player(runs, done).start()


# -- bot --------------------------------------------------------------------------------------------------
def steer_platformer(run, w, pawn, here, there, reach, move, jump, state, stuck_frames, cfg):
    """Godot's platformer bot, in Unreal: left or right toward the goal; jump when it's needed; wait at a gap a
    moving platform crosses."""
    dx = there.x - here.x
    d = (1 if dx > 0 else -1) if abs(dx) > reach * 0.3 else 0
    since = run.frame - state["since"]
    half = max(1, stuck_frames // 2)
    if state["escape"] == 0 and since >= half and since % half == 0:
        state["escape"], state["escape_dir"] = 24, -state["escape_dir"]
    if state["escape"] > 0:
        d = state["escape_dir"] if d == 0 else -d
        state["escape"] -= 1
    moving = pawn.get_movement_component() if hasattr(pawn, "get_movement_component") else None
    on_ground = moving.is_moving_on_ground() if isinstance(moving, unreal.CharacterMovementComponent) else True
    hazards, movers = cfg.get("hazards") or [], cfg.get("movers") or []
    gap = d != 0 and on_ground and not state["jumping"] and gap_ahead(w, pawn, here, d, reach, hazards)
    wait = gap and state["escape"] == 0 and bool(movers) and state["waited"] < 15 * FPS and mover_near(w, here, d, reach, movers)
    # Something harmful ahead with a drop past it ("jump_length", metres: how far a jump carries): jumping it now
    # would land in the drop. Wait for it to turn round or come closer, as a player would.
    length = cfg.get("jump_length", 0) * 100
    if gap and not wait and length and state["escape"] == 0 and state["waited"] < 15 * FPS and not floor_at(w, pawn, here, here.x + d * length, reach):
        # (One that comes right up to it at its own height is hopped in place, below.)
        wait = any(overlaps(r, here.x - reach * 4, here.z - reach * 6, here.x + reach * 4, here.z + reach * 2) for r in rects(w, hazards, moving=True))
    state["waited"] = state["waited"] + 1 if wait else (state["waited"] if gap else 0)
    value = [0.0 if wait else float(d), 0.0]
    last = next((e for e in reversed(run.events) if e["action"] == move), None)
    if last is None or last["value"] != value:
        run.events.append({"frame": run.frame + 1, "action": move, "value": value})
    if wait:
        state["recent"] = []  # standing still on purpose: not blocked when the way opens
        state["since"] = run.frame
        # Something harmful coming up from either side while it stands there (an enemy on its rounds): hop it.
        if on_ground and not state["jumping"] and hazards and any(
                overlaps(r, here.x - reach * 1.5, here.z - reach, here.x + reach * 1.5, here.z + reach) for r in rects(w, hazards)):
            run.events.append({"frame": run.frame + 1, "action": jump, "value": 1})
            state["jumping"], state["jump_until"] = True, run.frame + max(1, int(cfg.get("jump_hold", 0.3) * FPS))
        elif state["jumping"] and run.frame >= state["jump_until"]:
            run.events.append({"frame": run.frame + 1, "action": jump, "value": 0})
            state["jumping"] = False
        return
    state["recent"] = (state["recent"] + [here])[-12:]
    blocked = len(state["recent"]) == 12 and math.hypot(state["recent"][0].x - here.x, state["recent"][0].z - here.z) < reach * 0.1
    if state["jumping"]:
        if run.frame >= state["jump_until"]:
            run.events.append({"frame": run.frame + 1, "action": jump, "value": 0})
            state["jumping"] = False
        return
    wants_up = there.z > here.z + reach and abs(dx) < reach * 4
    if on_ground and (blocked or wants_up or gap):
        run.events.append({"frame": run.frame + 1, "action": jump, "value": 1})
        state["jumping"], state["jump_until"] = True, run.frame + max(1, int(cfg.get("jump_hold", 0.3) * FPS))


def named(w, names):
    """The play world's actors a name list means: a label, a label prefix ending in _, or an Outliner folder
    (Hazards: every actor in it and its subfolders)."""
    out = []
    for a in unreal.GameplayStatics.get_all_actors_of_class(w, unreal.Actor):
        label, folder = a.get_actor_label(), str(a.get_folder_path() or "")
        for n in names:
            if label == n or (n.endswith("_") and label.startswith(n)) or folder == n or folder.startswith(n + "/"):
                out.append(a)
                break
    return out


def rects(w, names, moving=False):
    """(x0, z0, x1, z1) of each named actor's colliding parts, in cm (moving: only pawns, which walk about)."""
    out = []
    for a in named(w, names):
        if moving and not isinstance(a, unreal.Pawn):
            continue
        origin, extent = a.get_actor_bounds(True)
        if extent.x > 0 or extent.z > 0:
            out.append((origin.x - extent.x, origin.z - extent.z, origin.x + extent.x, origin.z + extent.z))
    return out


def overlaps(r, x0, z0, x1, z1):
    return r[0] < x1 and r[2] > x0 and r[1] < z1 and r[3] > z0


def gap_ahead(w, pawn, here, d, reach, hazards=()):
    """No floor a step ahead (a trace down from in front of the pawn, from its middle to well below its feet), or
    something harmful ("hazards": spikes, an enemy walking this way) on the stretch ahead: a gap to jump."""
    half = 90.0
    cap = pawn.get_component_by_class(unreal.CapsuleComponent)
    if cap:
        half = cap.get_scaled_capsule_half_height()
        radius = cap.get_scaled_capsule_radius()
    else:
        radius = 40.0
    start = unreal.Vector(here.x + d * (radius + reach * 1.5), here.y, here.z)
    end = unreal.Vector(start.x, start.y, here.z - half - reach * 6)
    hit = unreal.SystemLibrary.line_trace_single(w, start, end, unreal.TraceTypeQuery.TRACE_TYPE_QUERY1, False, [pawn],
                                                 unreal.DrawDebugTrace.NONE, True)
    if hit is None:  # Unreal's Python returns the HitResult, or None when nothing was hit
        return True
    try:
        t = hit.to_tuple()  # (blocking_hit, initial_overlap, time, distance, location, impact_point, ...)
        if not t[0]:
            return True
        floor = t[5].z
    except Exception:  # noqa: BLE001 - another engine version's shape: a result means a hit, at the feet
        floor = here.z - half
    if not hazards:
        return False
    x0, x1 = here.x + d * reach * 0.5, here.x + d * reach * 3
    return any(overlaps(r, min(x0, x1), floor - reach, max(x0, x1), here.z + reach) for r in rects(w, hazards))


def floor_at(w, pawn, here, x, reach):
    """Floor under x, from above the top of a jump to six reaches below the pawn's middle (what it would land on)."""
    hit = unreal.SystemLibrary.line_trace_single(w, unreal.Vector(x, here.y, here.z + reach * 5), unreal.Vector(x, here.y, here.z - reach * 6 - 100),
                                                 unreal.TraceTypeQuery.TRACE_TYPE_QUERY1, False, [pawn], unreal.DrawDebugTrace.NONE, True)
    try:
        return hit is not None and bool(hit.to_tuple()[0])
    except Exception:  # noqa: BLE001
        return True


def mover_near(w, here, d, reach, movers):
    """A moving platform ("movers") within 16 reaches ahead, or under the player, at about its height: far enough
    to still see one at the far end of its run."""
    span = reach * 16
    x0 = here.x - reach if d > 0 else here.x - span
    return any(overlaps(r, x0, here.z - reach * 5, x0 + span + reach, here.z + reach * 5) for r in rects(w, movers))


def watch(w, wt):
    """A watched value in the play world: an actor's location (metres), hidden flag, a component's or its own property.
    "actor" is a label in the Outliner, or "Player" (the player's pawn) or "GameMode" (made at play, with no label).
    {"count": CLASS, "where": {"Collected": false}} counts the actors of a class whose properties have those values
    (the goals not yet collected)."""
    if wt.get("count"):
        cls = unreal.load_class(None, wt["count"]) if "." in wt["count"] else None
        if cls is None:
            return None
        n = 0
        for a in unreal.GameplayStatics.get_all_actors_of_class(w, cls):
            try:
                if all(same(a.get_editor_property(k), v) for k, v in (wt.get("where") or {}).items()):
                    n += 1
            except Exception:  # noqa: BLE001 - a property the class doesn't have: not counted
                pass
        return n
    label, prop = wt.get("actor", ""), str(wt.get("property", ""))
    if label == "Player":
        actor = unreal.GameplayStatics.get_player_pawn(w, 0)
    elif label == "GameMode":
        actor = unreal.GameplayStatics.get_game_mode(w)
    else:
        actor = next((a for a in unreal.GameplayStatics.get_all_actors_of_class(w, unreal.Actor) if a.get_actor_label() == label), None)
    if actor is None:
        return None
    if prop.startswith("location"):
        m = metres(actor.get_actor_location())
        return m if prop == "location" else m["xyz".index(prop[-1])]
    try:
        if prop == "hidden":
            return bool(actor.get_editor_property("hidden"))
        if "." in prop:
            comp_name, field = prop.split(".", 1)
            comp = next((c for c in actor.get_components_by_class(unreal.ActorComponent) if c.get_class().get_name() == comp_name or c.get_name() == comp_name), None)
            v = comp.get_editor_property(field) if comp else None
        else:
            v = actor.get_editor_property(prop)
    except Exception:  # noqa: BLE001 - a name the actor doesn't have reads as nothing
        return None
    return round(v, 4) if isinstance(v, float) else v if isinstance(v, (bool, int, str)) or v is None else str(v)


def watch_key(wt):
    return wt.get("name") or ("count:%s" % wt["count"] if wt.get("count") else "%s:%s" % (wt.get("actor", ""), wt.get("property", "")))


def same(a, b):
    if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool):
        return abs(float(a) - float(b)) < 1e-3
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(same(x, y) for x, y in zip(a, b))
    return a == b


def bot(argv):
    """Plays the map with the real controls, heading for each goal in turn. "runs": [{"name": "level_1", "scene":
    ..., "goals": ["Coin_5", "Goal_Exit"]}, ...]: several runs in one config (every level of a game), each with
    its own keys over the shared ones. Goals are played in the order listed (names matching one prefix, by name).
    "mode": "platformer": a side-on game along X (Z up; Y locked, as a plane-constrained Character). Distance
    counts height; the bot pushes the stick along X toward the goal and holds jump ("jump_hold", 0.3 s) when it's
    on the ground and blocked, the goal is above and near, or there's no floor a step ahead; with no progress for
    half the stuck time it backs off. "hazards": ["Hazards", "Enemies"] (labels, prefixes ending in _, or Outliner
    folders: things that hurt, whose colliding bounds are jumped like gaps, seen up to three reaches ahead);
    "movers": ["Movers"] (moving platforms that close gaps: at a gap with one nearby the bot waits until it
    closes the gap, walks on, rides it and walks off). Godot's and Unity's platformer bots, in Unreal."""
    cfg = common.config(argv)
    configs = []
    for one in cfg.get("runs") or [{}]:
        c = dict(cfg)
        c.pop("runs", None)
        c.update(one)
        configs.append(c)
    plays = [bot_run(c) for c in configs]

    def done(finished):
        found, lines, goals, seconds = [], [], 0, 0.0
        for (r, state, c), run in zip(plays, finished + [None] * (len(plays) - len(finished))):
            run = run or r
            name = c.get("name") or scene_name(c.get("scene", ""))
            if len(plays) > 1:
                lines.append("%s:" % name)
            f, l = bot_results(run, state, c, name)
            found += f
            lines += [("  " if len(plays) > 1 else "") + x for x in l]
            goals += sum(1 for _, what, _ in state["results"] if what in ("reached", "stuck", "timeout"))
            seconds += (run.frame + 1) / FPS
        looked = "Looked at %d goal(s)." % goals if len(plays) == 1 else "Played %d runs towards %d goal(s) in %.1f s of game time." % (len(plays), goals, seconds)
        finish("bot", max(1, goals), found, lines, looked, cfg)

    Player([p[0] for p in plays], done).start()


def bot_run(cfg):
    """One run of the bot: (Run, its state, its config)."""
    scene = cfg.get("scene", "")
    move, jump = cfg.get("move", "/Game/Input/IA_Move"), cfg.get("jump", "/Game/Input/IA_Jump")
    reach = cfg.get("reach", 1.0) * 100
    stuck_frames = int(cfg.get("stuck_seconds", 4) * FPS)
    timeout = int(cfg.get("timeout_seconds", 60) * FPS)
    prefixes = cfg.get("goals", ["Goal_"])
    state = {"goals": None, "i": 0, "best": None, "since": 0, "results": [], "jump_until": 0, "leg": -1, "pending": None,
             "escape": 0, "escape_dir": 1, "recent": [], "jumping": False, "waited": 0}
    platformer = cfg.get("mode") == "platformer"
    effects, effect_frames = cfg.get("effects", {}), int(cfg.get("effect_seconds", 1.0) * FPS)

    def prepare():
        if not platformer:
            unreal.SystemLibrary.execute_console_command(unreal.EditorLevelLibrary.get_editor_world(), "RebuildNavigation")

    def goal_actors(w):
        everyone = unreal.GameplayStatics.get_all_actors_of_class(w, unreal.Actor)
        out = []
        if not prefixes:
            state["results"].append(("", "missing", "no goal selectors configured"))
        for p in prefixes:  # validate each selector before deduplicating overlapping matches
            matches = [a for a in everyone if a.get_actor_label() == p or (p.endswith("_") and a.get_actor_label().startswith(p))]
            if not matches:
                state["results"].append((p, "missing", "no goal actors matched %r" % p))
            for a in sorted(matches, key=lambda a: a.get_actor_label()):
                if a not in out:
                    out.append(a)
        return out

    def on_frame(run, w, sub):
        if state["goals"] is None:
            state["goals"] = goal_actors(w)
        # Run.step ends after this frame even if we are still waiting for an effect.
        if run.frame > timeout:
            remaining = state["i"]
            if state["pending"] is not None:
                label, watches, _, _ = state["pending"]
                state["results"].append((label, "effect_timeout", watches))
                remaining += 1  # this goal was reached, only its effect is outstanding
            for g in state["goals"][remaining:]:
                state["results"].append((g.get_actor_label(), "timeout", run.frame))
            return False
        if state["pending"] is not None:
            label, watches, before, until = state["pending"]
            if run.frame < until:
                return True
            state["results"].append((label, "effects", [(wt, b, watch(w, wt)) for wt, b in zip(watches, before)]))
            state["pending"] = None
            state["i"] += 1
            state["best"], state["since"] = None, run.frame  # the next goal starts afresh
        if state["i"] >= len(state["goals"]):
            return False
        pawn = unreal.GameplayStatics.get_player_pawn(w, 0)
        goal = state["goals"][state["i"]]
        if state["leg"] != state["i"]:
            state["leg"] = state["i"]
            state["watches"] = effects.get(goal.get_actor_label(), [])
            state["before"] = [watch(w, wt) for wt in state["watches"]]
        here, there = pawn.get_actor_location(), goal.get_actor_location()
        dist = math.hypot(there.x - here.x, there.z - here.z) if platformer else math.hypot(there.x - here.x, there.y - here.y)
        if dist <= reach:
            state["results"].append((goal.get_actor_label(), "reached", run.frame))
            if state["watches"]:
                state["pending"] = (goal.get_actor_label(), state["watches"], state["before"], run.frame + effect_frames)
                run.events.append({"frame": run.frame + 1, "action": move, "value": [0, 0]})
                return True
            state["i"] += 1
            state["best"], state["since"] = None, run.frame
            return True
        if state["best"] is None or dist < state["best"] - 10:
            state["best"], state["since"] = dist, run.frame
        elif run.frame - state["since"] > stuck_frames:
            state["results"].append((goal.get_actor_label(), "stuck", (run.frame, metres(here), dist / 100)))
            state["i"] += 1
            state["best"], state["since"] = None, run.frame
            return True
        if platformer:
            steer_platformer(run, w, pawn, here, there, reach, move, jump, state, stuck_frames, cfg)
            return True
        path = unreal.NavigationSystemV1.find_path_to_location_synchronously(w, here, there)
        points = list(path.get_editor_property("path_points")) if path else []
        target = there
        for p in points[1:]:
            if math.hypot(p.x - here.x, p.y - here.y) > 30:
                target = p
                break
        dx, dy = target.x - here.x, target.y - here.y
        n = math.hypot(dx, dy) or 1.0
        value = [round(dx / n, 3), round(dy / n, 3)]
        last = next((e for e in reversed(run.events) if e["action"] == move), None)
        if last is None or last["value"] != value:
            run.events.append({"frame": run.frame + 1, "action": move, "value": value})
        if run.frame - state["since"] > FPS and run.frame >= state["jump_until"]:
            run.events.append({"frame": run.frame + 1, "action": jump, "value": 1})
            run.events.append({"frame": run.frame + 6, "action": jump, "value": 0})
            state["jump_until"] = run.frame + 30
        return True

    r = Run(scene, timeout + 2, [], on_frame=on_frame, every=30)
    r.prepare = prepare
    return r, state, cfg


def bot_results(run, state, cfg, name):
    found, lines = [], []
    if getattr(run, "failed", None):
        found.append(common.finding("bot_missing", "fail", "", "%s: the run stopped: %s" % (name, run.failed)))
    for label, what, info in state["results"]:
        if what == "reached":
            lines.append("%-24s reached in %.1f s" % (label, info / FPS))
        elif what == "stuck":
            frame, where, left = info
            found.append(common.finding("bot_stuck", "fail", "layout", "%s: the bot got no closer to %s for %s s: stuck at %s, %.1f m away (check the level: gv-unreal level reach)" % (
                name, label, cfg.get("stuck_seconds", 4), where, left), label))
            lines.append("%-24s stuck at %s, %.1f m away" % (label, where, left))
        elif what == "effects":
            for wt, before, after in info:
                name_ = "%s.%s" % (wt.get("actor", ""), wt.get("property", ""))
                if "equals" in wt:
                    if not same(after, wt["equals"]):
                        found.append(common.finding("bot_no_effect", "fail", "gameplay", "%s: reached %s, but %s is %s, wanted %s" % (name, label, name_, after, wt["equals"]), label))
                elif same(before, after):
                    found.append(common.finding("bot_no_effect", "fail", "gameplay", "%s: reached %s, but %s didn't change (still %s %s s later): the goal does nothing" % (
                        name, label, name_, after, cfg.get("effect_seconds", 1.0)), label))
        elif what == "effect_timeout":
            for wt in info:
                target = watch_key(wt) if wt.get("count") else "%s.%s" % (wt.get("actor", ""), wt.get("property", ""))
                found.append(common.finding("bot_timeout", "fail", "gameplay",
                    "%s: reached %s, but the %s s timeout expired before checking %s" % (
                        name, label, cfg.get("timeout_seconds", 60), target), label))
        elif what == "timeout":
            found.append(common.finding("bot_timeout", "fail", "layout", "%s: %s not reached in %s s" % (name, label, cfg.get("timeout_seconds", 60)), label))
        else:
            found.append(common.finding("bot_missing", "fail", "", "%s: %s" % (name, info), label))
    found += errors_to_findings("bot_error", run, name)
    file = os.path.join(common.project(), "reports", "gv", "bot", "%s.json" % name)
    save_json(file, run.replay())
    lines.append("route saved as a replay: %s" % os.path.relpath(file, common.project()).replace("\\", "/"))
    return found, lines


def run(argv, check):
    {"monkey": monkey, "determinism": determinism, "replay": replay, "bot": bot}[check](argv)
