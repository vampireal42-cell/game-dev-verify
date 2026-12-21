"""Verify hard level travel within one PIE session, including round-trip progress."""
import re

import unreal

from gv_unreal import common, multiplayer, play, save
from gv_unreal.gameplay import number


def map_path(world):
    # PIE adds a prefix to the package basename. Keep the directory to distinguish namesakes.
    package = world.get_path_name().split(".", 1)[0]
    return re.sub(r"/UEDPIE_\d+_([^/]+)$", r"/\1", package)


def member(key):
    return isinstance(key, str) and key.count(":") == 1 and all(key.split(":"))


def validate(cfg):
    scene, steps, change = cfg.get("scene"), cfg.get("steps"), cfg.get("change", {})
    if not isinstance(scene, str) or not scene.startswith("/") or not isinstance(steps, list) or not steps:
        raise ValueError("provide a starting map package and nonempty steps")
    if not isinstance(change, dict) or any(not member(k) or v is None for k, v in change.items()):
        raise ValueError("change must map Actor:property keys to values")
    names, used = set(), set()
    for step in steps:
        if set(step) - {"name", "to", "call", "expect", "preserve", "pawn_class", "tolerance", "stable_frames", "frames"}:
            raise ValueError("unknown travel step setting")
        name, dest = step.get("name"), step.get("to")
        if not isinstance(name, str) or not name.strip() or name in names:
            raise ValueError("each transition needs a unique name")
        names.add(name)
        if not isinstance(dest, str) or not dest.startswith("/") or "." in dest or dest == scene:
            raise ValueError("to must name a different map package")
        scene = dest
        if "call" in step and not member(step["call"]):
            raise ValueError("call requires Actor:Function")
        if "pawn_class" in step and not str(step["pawn_class"]).startswith("/"):
            raise ValueError("pawn_class requires a full class path")
        expect, keep = step.get("expect", {}), step.get("preserve", [])
        if not isinstance(expect, dict) or any(not member(k) or v is None for k, v in expect.items()):
            raise ValueError("expect must map Actor:property keys to values")
        if not isinstance(keep, list) or any(k not in change or k in expect for k in keep):
            raise ValueError("preserve needs keys from change, separate from expect")
        used.update(keep)
        frames, stable = step.get("frames", 300), step.get("stable_frames", 5)
        if type(frames) is not int or type(stable) is not int or not 1 <= stable <= frames:
            raise ValueError("require integer frames >= stable_frames >= 1")
        if not number(step.get("tolerance", 0)) or step.get("tolerance", 0) < 0:
            raise ValueError("tolerance must be nonnegative")
    if used != set(change):
        raise ValueError("each change needs a preserve assertion on arrival")


class Travel:
    def __init__(self, cfg):
        validate(cfg)
        self.cfg, self.steps = cfg, cfg["steps"]
        self.initial, self.changed, self.records, self.found = {}, {}, [], []
        self.instance, self.start = None, None
        frames = sum(step.get("frames", 300) + 1 for step in self.steps)
        self.play = play.Run(cfg["scene"], frames, [], track=[], on_frame=self.frame)

    def prepare(self, world):
        self.instance = unreal.GameplayStatics.get_game_instance(world)
        if not self.instance or map_path(world) != self.cfg["scene"]:
            raise ValueError("wrong starting map or no GameInstance")
        change = self.cfg.get("change", {})
        self.initial = {k: save.read(world, k) for k in change}
        for key, value in change.items():
            save.write(world, key, value)
        for key, value in change.items():
            actual = save.read(world, key)
            if save.same(self.initial[key], actual) or not multiplayer.matches(actual, value, 0.0001):
                raise ValueError("could not establish a changed baseline for " + key)
            self.changed[key] = actual

    def depart(self, run, world, step):
        self.start, self.stable = run.frame, 0
        self.record = {"name": step["name"], "from": map_path(world), "to": step["to"]}
        if "call" in step:
            save.call(world, step["call"])
        else:
            unreal.GameplayStatics.open_level(world, step["to"], True, "")

    def observe(self, world, step):
        scene = map_path(world)
        self.record.update(actual_map=scene, pawn=None, observed={}, possessed=False)
        if scene != step["to"]:
            return {"destination": "expected %s, still in %s" % (step["to"], scene)}
        if unreal.GameplayStatics.get_game_instance(world) != self.instance:
            return {"session": "GameInstance changed during travel"}
        pawn = unreal.GameplayStatics.get_player_pawn(world, 0)
        pc = unreal.GameplayStatics.get_player_controller(world, 0)
        if not pawn or not pc or pawn.get_controller() != pc or not pawn.is_locally_controlled():
            return {"possession": "no locally possessed player pawn"}
        cls = pawn.get_class().get_path_name()
        self.record.update(pawn=cls, possessed=True, position=play.metres(pawn.get_actor_location()))
        errors = {}
        if step.get("pawn_class", cls) != cls:
            errors["pawn"] = "expected %s, got %s" % (step["pawn_class"], cls)
        expected = dict(step.get("expect", {}))
        expected.update({k: self.changed[k] for k in step.get("preserve", [])})
        for key, value in expected.items():
            try:
                actual = save.read(world, key)
            except (KeyError, AttributeError):
                actual = None
            self.record["observed"][key] = actual
            if not multiplayer.matches(actual, value, step.get("tolerance", 0)):
                errors[key] = "%s was %r, expected %r" % (key, actual, value)
        return errors

    def frame(self, run, world, sub):
        step = self.steps[len(self.records)]
        if self.instance is None:
            self.prepare(world)
        if self.start is None:
            self.depart(run, world, step)
            return True
        elapsed = run.frame - self.start
        errors = self.observe(world, step)
        self.stable = 0 if errors else self.stable + 1
        if self.stable < step.get("stable_frames", 5):
            if elapsed < step.get("frames", 300):
                return True
            if not errors:
                errors["stability"] = "arrival did not stay stable long enough"
        self.record.update(frames=elapsed, errors=errors, passed=not errors)
        self.records.append(self.record)
        for key, reason in errors.items():
            kind = "persistence" if key in step.get("preserve", []) else "state" if member(key) else key
            self.found.append(common.finding("travel_" + kind, "fail", "gameplay",
                                             "%s after %d frames: %s" % (step["name"], elapsed, reason), key))
        self.start = None
        return len(self.records) < len(self.steps) and not (set(errors) & {"destination", "session", "possession"})

    def finish(self, runs):
        self.found.extend(play.errors_to_findings("travel_error", self.play, "travel"))
        if getattr(self.play, "failed", None) or len(self.records) < len(self.steps) and not self.found:
            self.found.append(common.finding("travel_error", "fail", "gameplay",
                                             getattr(self.play, "failed", None) or "route did not complete"))
        lines = ["%s -> %s in %d frames, %s" % (r["from"], r["actual_map"], r["frames"],
                                                r["errors"] or "passed") for r in self.records]
        finish(self.cfg, self.found, self.records, self.initial, self.changed, lines)


def finish(cfg, found, records, initial, changed, lines):
    looked = "Checked %d of %d map transition(s)." % (len(records), len(cfg.get("steps", [])))
    common.finish("travel", {"count": len(records), "findings": found, "lines": lines, "looked_at": looked,
                             "data": {"steps": records, "initial": initial, "changed": changed,
                                      "lines": lines, "looked_at": looked}}, cfg)
    common.done()


def run(argv):
    try:
        route = Travel(common.config(argv))
        for step in route.steps:
            if not unreal.EditorAssetLibrary.does_asset_exist(step["to"]):
                raise ValueError("missing destination " + step["to"])
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
        return finish({}, [common.finding("travel_config", "fail", "code", str(exc))], [], {}, {}, [])
    play.Player([route.play], route.finish).start()
