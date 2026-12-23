"""ai CONFIG. Inspect Behavior Tree assets and observe one enemy per fixed-step PIE run."""
import math

import unreal

from gv_unreal import common, play, save
from gv_unreal.gameplay import number


def names(items):
    return isinstance(items, list) and all(isinstance(s, str) and s.strip() for s in items)


def validate_tree(spec):
    if (not isinstance(spec, dict) or set(spec) - {"asset", "tasks", "object_keys"} or not names([spec.get("asset")])
            or not all(names(spec.get(k, [])) for k in ("tasks", "object_keys"))):
        raise ValueError("each tree needs an asset path and optional lists of tasks and object_keys")


def inspect_tree(spec):
    """Walk connected children from the root, excluding disconnected editor nodes."""
    tree = unreal.load_asset(spec["asset"])
    if not isinstance(tree, unreal.BehaviorTree) or not tree.root_node:
        return False, "missing Behavior Tree or root composite"
    tasks, seen, pending = set(), set(), [tree.root_node]
    while pending:
        node = pending.pop()
        if node.get_path_name() in seen or not node.children:
            return False, "repeated or empty composite " + node.get_name()
        seen.add(node.get_path_name())
        for child in node.children:
            if child.child_composite:
                pending.append(child.child_composite)
            elif child.child_task:
                tasks.add(child.child_task.get_class().get_name())
            else:
                return False, "empty child of " + node.get_name()
    missing = sorted(set(spec.get("tasks", [])) - tasks)
    if missing:
        return False, "missing task(s) " + ", ".join(missing)
    for key in spec.get("object_keys", []):
        if not object_key(tree.blackboard_asset, key):
            return False, "missing or non-object blackboard key " + key
    return True, "connected tasks " + ", ".join(sorted(tasks))


def object_key(asset, key):
    api = unreal.BlackboardEditingSubsystem
    return (isinstance(asset, unreal.BlackboardData) and
            key in [str(k) for k in api.get_key_names(asset, include_inherited=True)] and
            isinstance(api.get_key_type(asset, key), unreal.BlackboardKeyType_Object))


def validate(checks, frames):
    if not isinstance(checks, dict) or not checks:
        raise ValueError("each run needs checks")
    for kind, spec in checks.items():
        if kind in ("behavior_tree", "pathfinding") and spec is True:
            continue
        if kind == "attack" and spec is False:
            continue
        if not isinstance(spec, dict):
            raise ValueError("invalid %s check" % kind)
        if kind == "behavior_tree":
            asset = spec.get("asset")
            start = spec.get("from_frame", frames)
            if (set(spec) - {"asset", "from_frame"} or not isinstance(asset, str)
                    or not asset.startswith("/") or not asset.rsplit("/", 1)[-1] or "." in asset):
                raise ValueError("behavior_tree needs an asset package path like /Game/AI/BT_Guard")
            if type(start) is not int or not 0 <= start <= frames:
                raise ValueError("behavior_tree from_frame must be between 0 and frames")
            continue
        if kind == "detection":
            if set(spec) - {"blackboard_key", "blackboard", "expected"} or type(spec.get("expected", True)) is not bool:
                raise ValueError("detection expects an optional boolean expected and blackboard settings")
            if "blackboard_key" in spec or "blackboard" in spec:
                if not names([spec.get("blackboard_key"), spec.get("blackboard")]):
                    raise ValueError("specify both blackboard and blackboard_key")
            continue
        allowed = {"chase": ("min_progress_m", "within_m"), "attack": ("min_damage", "max_range_m")}
        if kind not in allowed or not spec or set(spec) - set(allowed[kind]):
            raise ValueError("unknown or empty AI check or setting for %s" % kind)
        if not all(number(v) and v > 0 for v in spec.values()):
            raise ValueError("%s limits must be positive finite numbers" % kind)


def position(actor):
    at = play.metres(actor.get_actor_location())
    if not all(number(x) for x in at):
        raise ValueError("no usable position for %s: %s" % (actor.get_name(), at))
    return at


def feet(actor):
    point = actor.get_actor_location()
    if isinstance(actor, unreal.Character):
        point.z -= actor.capsule_component.get_scaled_capsule_half_height()
    return point


def path_result(path, goal):
    points = list(path.get_editor_property("path_points")) if path else []
    if not points or not path.is_valid():
        return False, "no valid navigation path"
    gap = math.dist(play.metres(points[-1]), play.metres(goal))
    if path.is_partial() or gap > 0.5:
        return False, "partial path ends %.2f m from the target" % gap
    return True, "complete path with %d points" % len(points)


class Encounter:
    def __init__(self, cfg):
        self.cfg = cfg
        self.name = cfg.get("name", cfg.get("enemy"))
        if not names([self.name, cfg.get("scene"), cfg.get("enemy"), cfg.get("target", "Player")]):
            raise ValueError("each run needs a scene and enemy label")
        frames = cfg.get("frames", 180)
        if type(frames) is not int or frames < 1:
            raise ValueError("frames must be a positive integer")
        if type(cfg.get("rebuild_navigation", False)) is not bool:
            raise ValueError("rebuild_navigation must be boolean")
        self.checks = cfg.get("checks")
        validate(self.checks, frames)
        self.tree_frame = None
        self.tree_asset = None
        self.run = play.Run(cfg["scene"], frames + 1, [], track=[], on_frame=self.frame)
        if cfg.get("rebuild_navigation"):
            self.rebuilt = None
            self.run.ready = self.ready
        self.adapter = None
        self.hits, self.observed = [], {}
        self.first_seen = None
        self.best_progress = 0.0
        self.reached = False
        self.complete = False
        self.unreadable = None

    def ready(self, ticks):
        # UE locks navigation while opening the map. A rebuild requested then is silently skipped.
        world = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()
        if unreal.NavigationSystemV1.is_navigation_being_built_or_locked(world):
            return False
        if self.rebuilt is None:
            unreal.SystemLibrary.execute_console_command(world, "RebuildNavigation")
            self.rebuilt = ticks
        return ticks >= self.rebuilt + 10

    def start(self, world):
        if self.cfg.get("adapter"):
            self.adapter = common.load_adapter(self.cfg["adapter"], "gv_ai_adapter")
            self.adapter.setup(world, self.cfg.get("args", {}))
        self.enemy = save.find(world, self.cfg["enemy"])
        self.target = save.find(world, self.cfg.get("target", "Player"))
        if not isinstance(self.enemy, unreal.Pawn) or not self.target or self.target == self.enemy:
            raise ValueError("expected an enemy pawn and a distinct target, check the actor labels")
        self.controller = self.enemy.get_controller()
        if not isinstance(self.controller, unreal.AIController):
            raise ValueError("no AIController possessing " + self.cfg["enemy"])
        self.origin = position(self.enemy)
        self.initial = self.closest = math.dist(self.origin, position(self.target))
        detect = self.checks.get("detection", {})
        if "blackboard_key" in detect:
            if not self.controller.blackboard or not object_key(unreal.load_asset(detect["blackboard"]), detect["blackboard_key"]):
                raise ValueError("no active blackboard or invalid object key " + detect["blackboard_key"])
        if "attack" in self.checks:
            self.target.on_take_any_damage.add_callable(self.damage)
        if "pathfinding" in self.checks:
            goal = feet(self.target)
            path = unreal.NavigationSystemV1.find_path_to_location_synchronously(world, feet(self.enemy), goal, self.enemy)
            self.observed["pathfinding"] = path_result(path, goal)

    def damage(self, actor, amount, damage_type, instigator, causer):
        if actor == self.target and not number(amount):  # an event's handler can't stop the run: the next frame does
            self.unreadable = "the target took damage that isn't a number (%s) at frame %d" % (amount, self.run.frame)
            return
        if actor == self.target and amount > 0 and (instigator == self.controller or causer == self.enemy):
            self.hits.append({"frame": self.run.frame, "damage": amount,
                              "range_m": math.dist(position(self.enemy), position(self.target))})

    def detects(self):
        key = self.checks["detection"].get("blackboard_key")
        if key:
            return self.controller.blackboard.get_value_as_object(key) == self.target
        perception = self.controller.get_ai_perception_component()
        if not perception or not perception.is_sense_enabled(unreal.AISense_Sight):
            raise ValueError("AI Sight unavailable, or configure a blackboard target key")
        return self.target in perception.get_currently_perceived_actors(unreal.AISense_Sight)

    def check_tree(self, frame):
        spec = self.checks["behavior_tree"]
        start = self.run.frames - 1 if spec is True else spec.get("from_frame", self.run.frames - 1)
        # Preserve the first failure even when a later switch restores the expected tree.
        if frame < start or not self.observed.get("behavior_tree", (True,))[0]:
            return
        self.tree_frame = frame
        brain = self.controller.brain_component
        active = isinstance(brain, unreal.BehaviorTreeComponent) and brain.is_running() and not brain.is_paused()
        if spec is True:
            self.observed["behavior_tree"] = (active, "running" if active else "no running behavior tree at end of run")
            return
        root = unreal.GVBehaviorTreeLibrary.get_running_root_tree(brain) if active else None
        self.tree_asset = root.get_path_name().split(".", 1)[0] if root else None
        detail = "running " + self.tree_asset if root else "no running root behavior tree"
        self.observed["behavior_tree"] = (self.tree_asset == spec["asset"], "%s at frame %d" % (detail, frame))

    def frame(self, run, world, sub):
        if run.frame == 0:
            self.start(world)
        if self.enemy.get_controller() != self.controller:
            raise RuntimeError("enemy lost its AIController during the encounter")
        if self.unreadable:
            raise ValueError(self.unreadable)
        if self.adapter and hasattr(self.adapter, "tick"):
            self.adapter.tick(world, run.frame)
        if "behavior_tree" in self.checks:
            self.check_tree(run.frame)
        if "detection" in self.checks and self.first_seen is None and self.detects():
            self.first_seen = run.frame
        if "chase" in self.checks:
            target = position(self.target)
            gap = math.dist(position(self.enemy), target)
            # Credit only progress made by the enemy. Walking the player up to a stationary guard cannot pass.
            progress = min(self.initial, math.dist(self.origin, target)) - gap
            self.best_progress = max(self.best_progress, progress)
            self.closest = min(self.closest, gap)
            chase = self.checks["chase"]
            if progress >= chase.get("min_progress_m", 0.1) and gap <= chase.get("within_m", math.inf):
                self.reached = True
        if run.frame == run.frames - 1:
            self.evaluate()
            self.complete = True
            return False
        return True

    def evaluate(self):
        if "detection" in self.checks:
            expected = self.checks["detection"].get("expected", True)
            self.observed["detection"] = ((self.first_seen is not None) == expected,
                                          "first detected at frame %s" % self.first_seen if self.first_seen is not None
                                          else "target never detected")
        if "chase" in self.checks:
            self.observed["chase"] = (self.reached, "best progress %.2f m, closest %.2f m" % (self.best_progress, self.closest))
        if "attack" in self.checks:
            want = self.checks["attack"]
            total = sum(hit["damage"] for hit in self.hits)
            farthest = max((hit["range_m"] for hit in self.hits), default=0)
            ok = not self.hits if want is False else (
                total > 0 and total >= want.get("min_damage", 0) and farthest <= want.get("max_range_m", math.inf))
            self.observed["attack"] = (ok, "%d hit(s), %.2f damage, maximum range %.2f m" % (len(self.hits), total, farthest))


def report(cfg, encounters, records, found):
    for e in encounters:
        found.extend(play.errors_to_findings("ai_error", e.run, e.name))
        if not e.complete:
            found.append(common.finding("ai_error", "fail", "code", "%s stopped at frame %d: %s" %
                                        (e.name, e.run.frame, getattr(e.run, "failed", "incomplete run")), e.name))
            continue
        for kind, spec in e.checks.items():
            ok, detail = e.observed[kind]
            record = dict(run=e.name, kind=kind, passed=ok, detail=detail, expected=spec, frame=e.run.frame)
            if kind == "attack":
                record["hits"] = e.hits
            elif kind == "behavior_tree" and spec is not True:
                record.update(actual_asset=e.tree_asset, frame=e.tree_frame)
            elif kind == "detection":
                record["first_seen_frame"] = e.first_seen
            elif kind == "chase":
                record.update(start_m=e.initial, closest_m=e.closest, best_progress_m=e.best_progress)
            records.append(record)
    lines = []
    for r in records:
        text = "%s / %s: %s" % (r["run"], r["kind"], r["detail"])
        lines.append(text)
        if not r["passed"]:
            found.append(common.finding("ai_" + r["kind"], "fail", "gameplay",
                                        text + " (expected %s)" % r["expected"], r["run"]))
    looked = "Checked %d AI assertion(s) across %d play session(s)." % (len(records), len(encounters))
    common.finish("ai", {"count": len(records), "findings": found, "lines": lines, "looked_at": looked,
                         "data": {"assertions": records, "lines": lines, "looked_at": looked}}, cfg)
    common.done()


def run(argv):
    records = []
    try:
        cfg = common.config(argv)
        common.core("play_rules").check_shape(cfg)
        trees = cfg.get("trees", [])
        runs = cfg.get("runs", [cfg] if "scene" in cfg else [])
        if not isinstance(trees, list) or not isinstance(runs, list) or not (trees or runs):
            raise ValueError("specify trees or runs")
        encounters = [Encounter({**cfg, **spec}) for spec in runs]
        if any(isinstance(e.checks.get("behavior_tree"), dict) for e in encounters) and not hasattr(unreal, "GVBehaviorTreeLibrary"):
            return report(cfg, [], [], [common.finding("ai_tree_unavailable", "fail", "code",
                          "Runtime tree identity needs the GameDevVerifyAI editor plugin. Run gv-unreal ai with this config to build and load it.")])
        for spec in trees:
            validate_tree(spec)
            ok, detail = inspect_tree(spec)
            records.append(dict(run=spec["asset"], kind="behavior_tree", passed=ok, detail=detail, expected=spec))
    except Exception as exc:
        return report({}, [], [], [common.finding("ai_config", "fail", "code", str(exc))])
    if not encounters:
        return report(cfg, [], records, [])
    play.Player([e.run for e in encounters], lambda _: report(cfg, encounters, records, [])).start()
