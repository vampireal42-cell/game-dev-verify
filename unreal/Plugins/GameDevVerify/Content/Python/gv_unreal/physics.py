"""physics CONFIG: plays each map in the editor (Play In Editor, no window) and watches every body that
simulates physics, then fires fast balls at the thin walls and floors. Same keys as the Godot and Unity
physics checks, in metres; "kill_y" is a height (Unreal's Z).
  physics_fell       a body dropped below kill_y: through the floor, or out of the world        FAIL
  physics_explosion  a body faster than max_speed in the first moments: overlapping at spawn   FAIL
  physics_jitter     a body still moving after settle seconds, never resting                    WARN
  physics_tunnel     a ball at tunnel speed passes through a wall or floor                       FAIL
Config: {"scenes": [{"scene": "/Game/Maps/L_Physics", "seconds": 4, "settle": 2, "kill_y": -10,
                     "max_speed": 5, "ignore": ["Player"]}],
         "tunnel": {"speed": 40, "fall_speed": 20, "radius": 0.05, "max": 20, "thin": 0.5}}
Walls and floors are static mesh actors with collision whose thinnest side is under "thin" metres. The probe
balls are added to the map in memory before play (nothing is saved). max_speed is checked in the first
0.25 s only, and only sideways and upward (falling is down). Unreal pushes overlapping bodies apart gently
(1 to 3 m/s), so a max_speed of 1 catches them; a body dropped onto something bounces up slower than that."""
import unreal

from gv_unreal import common

EARLY = 0.25


def editor():
    return unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)


def game_world():
    return unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()


def body(actor):
    """The simulating primitive of an actor, or None."""
    for comp in actor.get_components_by_class(unreal.PrimitiveComponent):
        try:
            if comp.is_simulating_physics():
                return comp
        except Exception:  # noqa: BLE001
            pass
    return None


def collides(comp):
    try:
        return comp.get_collision_enabled() in (unreal.CollisionEnabled.QUERY_AND_PHYSICS, unreal.CollisionEnabled.PHYSICS_ONLY)
    except Exception:  # noqa: BLE001
        return True


class Physics:
    def __init__(self, argv):
        self.cfg = common.config(argv)
        self.todo = list(self.cfg.get("scenes", []))
        self.tunnel = self.cfg.get("tunnel")
        self.found, self.lines = [], []
        self.count = 0
        self.handle = None
        self.spec = None
        self.stage = None
        self.wait = 0

    def start(self):
        self.handle = unreal.register_slate_post_tick_callback(self.tick)

    def tick(self, dt):
        try:
            if self.wait > 0:
                self.wait -= 1
                return
            if self.stage is None:
                if not self.todo:
                    return self.finish()
                return self.begin(self.todo.pop(0))
            if self.stage == "starting":
                w = game_world()
                if w is None:
                    self.waited += 1
                    if self.waited > 600:
                        raise RuntimeError("play in editor didn't start")
                    return
                self.started(w)
                return
            if self.stage == "playing":
                self.step()
        except Exception as e:  # noqa: BLE001 - reported, and the editor still stops
            unreal.log_error("GV| physics %s: %s" % (self.spec.get("scene") if self.spec else "?", e))
            self.found.append(common.finding("physics_scene", "fail", "", "%s: the check stopped: %s" % (self.spec.get("scene") if self.spec else "?", e)))
            self.stop_play()

    # -- one map --------------------------------------------------------------------------------------------
    def begin(self, spec):
        self.spec = spec
        scene = spec.get("scene", "")
        if not unreal.EditorAssetLibrary.does_asset_exist(scene):
            self.found.append(common.finding("physics_scene", "fail", "", "map not found: %s" % scene))
            return
        editor().load_level(scene)
        self.probes = self.add_probes() if self.tunnel else []
        unreal.SystemLibrary.execute_console_command(None, "t.MaxFPS 60")
        editor().editor_request_begin_play()
        self.stage, self.waited = "starting", 0

    def add_probes(self):
        """A ball beside each thin wall and above each thin floor, gravity off, still until play starts."""
        t = self.tunnel
        thin = t.get("thin", 0.5) * 100
        radius = t.get("radius", 0.05) * 100
        sphere = unreal.load_asset("/Engine/BasicShapes/Sphere")
        subsystem = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
        probes = []
        for a in subsystem.get_all_level_actors():
            if len(probes) >= t.get("max", 20) or not isinstance(a, unreal.StaticMeshActor):
                continue
            comp = a.static_mesh_component
            if comp.get_editor_property("mobility") != unreal.ComponentMobility.STATIC and body(a) is not None:
                continue
            if not collides(comp) or comp.get_collision_profile_name() == "NoCollision":
                continue
            origin, extent = a.get_actor_bounds(True)
            sizes = [extent.x * 2, extent.y * 2, extent.z * 2]
            axis = sizes.index(min(sizes))
            if sizes[axis] >= thin or max(sizes) < radius * 8:
                continue
            gap = sizes[axis] / 2 + 150
            start = unreal.Vector(origin.x, origin.y, origin.z)
            if axis == 2:  # a floor: drop onto it
                start.z += gap
                velocity = unreal.Vector(0, 0, -t.get("fall_speed", 20) * 100)
            elif axis == 0:
                start.x -= gap
                velocity = unreal.Vector(t.get("speed", 40) * 100, 0, 0)
            else:
                start.y -= gap
                velocity = unreal.Vector(0, t.get("speed", 40) * 100, 0)
            ball = subsystem.spawn_actor_from_class(unreal.StaticMeshActor, start)
            ball.set_actor_label("GV_Probe_%s" % a.get_actor_label())
            m = ball.static_mesh_component
            m.set_editor_property("mobility", unreal.ComponentMobility.MOVABLE)
            m.set_static_mesh(sphere)
            ball.set_actor_scale3d(unreal.Vector(1, 1, 1) * (radius * 2 / 100.0))
            m.set_simulate_physics(True)
            m.set_enable_gravity(False)
            m.set_collision_profile_name("PhysicsActor")
            probes.append({"label": ball.get_actor_label(), "target": a.get_actor_label(), "axis": axis, "velocity": velocity,
                           "plane": [origin.x, origin.y, origin.z][axis], "sign": 1 if [velocity.x, velocity.y, velocity.z][axis] > 0 else -1,
                           "kind": "floor" if axis == 2 else "wall", "thick": sizes[axis] / 100})
        return probes

    def started(self, w):
        self.time = 0.0
        self.bodies = {}
        ignore = self.spec.get("ignore", [])
        probe_labels = {p["label"] for p in self.probes}
        self.balls = {}
        for a in unreal.GameplayStatics.get_all_actors_of_class(w, unreal.Actor):
            label = a.get_actor_label()
            comp = body(a)
            if comp is None:
                continue
            if label in probe_labels:
                p = next(p for p in self.probes if p["label"] == label)
                comp.set_physics_linear_velocity(p["velocity"])
                self.balls[label] = (a, p)
            elif not any(label.startswith(i) for i in ignore):
                self.bodies[label] = {"actor": a, "comp": comp, "early": 0.0, "fell": False, "moving": 0.0}
        self.stage = "playing"

    def step(self):
        dt = unreal.GameplayStatics.get_world_delta_seconds(game_world())
        self.time += dt
        s = self.spec
        kill = s.get("kill_y", -10) * 100
        for label, b in self.bodies.items():
            v = b["comp"].get_physics_linear_velocity()
            speed = v.length() / 100
            if self.time <= EARLY:
                # Pushed sideways or up: falling is down, so a body at rest has no other way to move this early.
                b["early"] = max(b["early"], (v.x ** 2 + v.y ** 2 + max(v.z, 0) ** 2) ** 0.5 / 100)
            if not b["fell"] and b["actor"].get_actor_location().z < kill:
                b["fell"] = True
            if self.time > s.get("settle", 2):
                b["moving"] = speed
        for label, (a, p) in self.balls.items():
            loc = a.get_actor_location()
            pos = [loc.x, loc.y, loc.z][p["axis"]]
            p["through"] = p.get("through") or (pos - p["plane"]) * p["sign"] > p["thick"] * 50 + 20
        if self.time >= s.get("seconds", 4):
            self.report()
            self.stop_play()

    def report(self):
        name = self.spec.get("scene", "").rsplit("/", 1)[-1]
        s = self.spec
        for label, b in sorted(self.bodies.items()):
            self.count += 1
            if b["fell"]:
                self.found.append(common.finding("physics_fell", "fail", "layout", "%s: %s fell below %s m: through the floor, or out of the world (does what it stands on have collision?)" % (
                    name, label, s.get("kill_y", -10)), label))
            elif b["early"] > s.get("max_speed", 5):
                self.found.append(common.finding("physics_explosion", "fail", "layout", "%s: %s shot off at %.1f m/s in the first %.2f s: it starts overlapping something (move them apart)" % (
                    name, label, b["early"], EARLY), label))
            elif b["moving"] > 0.05:
                self.found.append(common.finding("physics_jitter", "warn", "layout", "%s: %s is still moving at %.2f m/s after %s s: it never comes to rest" % (
                    name, label, b["moving"], s.get("settle", 2)), label))
        through = 0
        for label, (a, p) in sorted(self.balls.items()):
            self.count += 1
            if p.get("through"):
                through += 1
                self.found.append(common.finding("physics_tunnel", "fail", "layout", "%s: a ball at %s m/s went through the %s %s (%.2f m thick): fast bodies pass through it (make it thicker, or turn on CCD for fast bodies)" % (
                    name, self.tunnel.get("fall_speed", 20) if p["kind"] == "floor" else self.tunnel.get("speed", 40), p["kind"], p["target"], p["thick"]), p["target"]))
        self.lines.append("%-24s %d bod(ies) watched for %s s; tunnel probes: %d of %d wall(s) and floor(s) let a ball through" % (
            name, len(self.bodies), s.get("seconds", 4), through, len(self.balls)))

    def stop_play(self):
        try:
            editor().editor_request_end_play()
        except Exception:  # noqa: BLE001
            pass
        self.stage, self.spec = None, None
        self.wait = 30  # let play end before loading the next map

    def finish(self):
        unreal.unregister_slate_post_tick_callback(self.handle)
        common.finish("physics", {"count": self.count, "findings": self.found, "lines": self.lines,
                                  "looked_at": "Looked at %d bod(ies) and wall(s)." % self.count}, self.cfg)
        common.done()


PHYSICS = None


def run(argv):
    global PHYSICS
    PHYSICS = Physics(argv)  # kept alive for its tick callback
    PHYSICS.start()
