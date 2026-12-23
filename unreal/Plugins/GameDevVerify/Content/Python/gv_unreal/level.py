"""level CONFIG: reach, door clearance, stuck markers and budgets for a map, with the keys of the Godot and Unity
level configs (metres). Runs in the editor, not a commandlet: navigation builds over editor ticks, so the check
waits for it (gv-unreal starts the editor with -ExecCmds and stops it when the check logs GV|done).
The map's RecastNavMesh is set to the config's agent (radius, height, climb, slope) in memory, and a nav
bounds volume is added around the level if it has none; nothing is saved.
  reach            no path from a start marker to a goal for the agent                         FAIL
  door_clearance   a body in must_fit doesn't fit through a door (others: a note)              FAIL
  stuck            a marker inside solid geometry: whatever spawns there is stuck              FAIL
  budget           more triangles, meshes, lights or shadow-casting lights than the budget     WARN
  navmesh          the navigation build produced nothing to walk on                            FAIL
  level_missing_marker  a configured check has no matching actors for a required marker         FAIL
  level_missing_body    door clearance has no bodies or a required body has no dimensions       FAIL
Config: {"scene": "/Game/Maps/Level1", "agent": {"radius": 0.35, "height": 1.8, "climb": 0.35, "slope": 45},
  "bodies": {"small": [0.3, 1.0]}, "must_fit": ["small"], "markers": {"spawn": "Spawn_", "door": "Door_", "goal": "Goal_"},
  "checks": {"reach": {"from": "spawn", "to": ["goal"]}, "door_clearance": {"markers": "door", "depth": 1.0},
             "stuck": {"markers": ["spawn", "goal"]}, "budget": {"tris": 1500000, "meshes": 2000, "lights": 32, "shadow_lights": 4}}}
Markers are actors whose label (the name in the Outliner) starts with the prefix; a door's forward (X, red) axis
points through it."""
import time
import traceback

import unreal

from gv_unreal import common

STATIC = [unreal.ObjectTypeQuery.OBJECT_TYPE_QUERY1, unreal.ObjectTypeQuery.OBJECT_TYPE_QUERY2]  # WorldStatic, WorldDynamic


UNLOCK = 60  # seconds to wait for that; a project can also keep navigation locked in the editor on purpose


def world():
    return unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()


def actors():
    return unreal.get_editor_subsystem(unreal.EditorActorSubsystem).get_all_level_actors()


def set_props(obj, values):
    for k, v in values.items():
        try:
            obj.set_editor_property(k, v)
        except Exception:  # noqa: BLE001 - names move between engine versions; the rest still applies
            pass


def fmt(v):
    return "(%.1f, %.1f, %.1f)" % (v.x / 100, v.y / 100, v.z / 100)


def capsule_blocked(at, radius_cm, height_cm, ignore):
    half = max(radius_cm, height_cm / 2)
    centre = unreal.Vector(at.x, at.y, at.z + half + 5)
    hits = unreal.SystemLibrary.capsule_overlap_actors(world(), centre, radius_cm, half, STATIC, None, ignore)
    if isinstance(hits, tuple):
        hits = hits[-1]
    return [a for a in (hits or []) if a is not None]


class Level:
    def __init__(self, argv):
        self.cfg = common.config(argv)
        self.ticks = 0
        self.stage = "load"
        self.opened = time.time()
        self.handle = None
        self.found, self.lines = [], []
        self.count = 0
        agent = self.cfg.get("agent", {})
        self.radius = agent.get("radius", 0.35) * 100
        self.height = agent.get("height", 1.8) * 100
        self.climb = agent.get("climb", 0.35) * 100
        self.slope = agent.get("slope", 45)
        self.cell = agent.get("cell", 0) * 100 or max(5.0, self.radius / 4)
        self.name = self.cfg.get("scene", "").rsplit("/", 1)[-1]

    def start(self):
        scene = self.cfg.get("scene", "")
        if not scene or not unreal.EditorAssetLibrary.does_asset_exist(scene):
            self.found.append(common.finding("navmesh", "fail", "", "map not found: %s (set \"scene\" in the config)" % scene))
            return self.finish(count=0)
        if not unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).load_level(scene):
            self.found.append(common.finding("navmesh", "fail", "", "could not open map: %s" % scene))
            return self.finish(count=0)
        try:  # meshes still being built have no collision yet: navigation would be measured on a level with holes
            unreal.AutomationLibrary.finish_loading_before_screenshot()
        except Exception as e:  # noqa: BLE001
            unreal.log("GV| couldn't wait for the level's meshes to finish building: %s" % e)
        self.handle = unreal.register_slate_post_tick_callback(self.tick)

    def tick(self, _dt):
        try:
            self.ticks += 1
            if self.stage == "load" and self.ticks >= 3:
                # Unreal locks navigation while a map's meshes load in the background, and ignores a build until then.
                if unreal.NavigationSystemV1.is_navigation_being_built_or_locked(world()) and time.time() - self.opened < UNLOCK:
                    return
                # A first build makes the RecastNavMesh actor (if the map has none); then it gets the config's agent.
                self.bounds()
                unreal.SystemLibrary.execute_console_command(world(), "RebuildNavigation")
                self.stage, self.waited = "first", 0
            elif self.stage == "first":
                self.waited += 1
                navs = [a for a in actors() if isinstance(a, unreal.RecastNavMesh)]
                if (navs and not unreal.NavigationSystemV1.is_navigation_being_built(world()) and self.waited > 10) or self.waited > 1200:
                    for nav in navs:
                        set_props(nav, {"agent_radius": self.radius, "agent_height": self.height, "agent_max_step_height": self.climb,
                                        "agent_max_slope": float(self.slope), "cell_size": self.cell, "cell_height": 10.0})
                        self.resolution(nav)
                    unreal.SystemLibrary.execute_console_command(world(), "RebuildNavigation")
                    self.stage, self.waited = "building", 0
            elif self.stage == "building":
                self.waited += 1
                if self.waited % 10 == 0 and ((not unreal.NavigationSystemV1.is_navigation_being_built(world()) and self.ready()) or self.waited > 3000):
                    self.stage = "done"
                    self.measure()
                    self.finish()
        except Exception:  # noqa: BLE001 - reported, and the editor still stops
            for line in traceback.format_exc().splitlines():
                unreal.log_error("GV| " + line)
            self.finish(count=0)

    def resolution(self, nav):
        """Unreal 5 keeps the cell size per resolution (low, default, high). Its default (19 cm) closes a doorway a
        little wider than the agent; a quarter of the radius, or "cell" (metres) when given, keeps it open."""
        try:
            params = list(nav.get_editor_property("nav_mesh_resolution_params"))
            for p in params:
                set_props(p, {"cell_size": self.cell, "cell_height": 10.0, "agent_max_step_height": self.climb})
            nav.set_editor_property("nav_mesh_resolution_params", params)
        except Exception as e:  # noqa: BLE001
            self.lines.append("couldn't set the navigation's cell size (%s): narrow doorways may read as closed" % e)

    def ready(self):
        """The navigation answers near the first start marker (or there is none to ask about)."""
        starts = self.markers().get(self.cfg.get("checks", {}).get("reach", {}).get("from", ""), [])
        if not starts:
            return self.waited > 30
        a = starts[0].get_actor_location()
        p = unreal.NavigationSystemV1.find_path_to_location_synchronously(world(), a, a + unreal.Vector(30, 0, 0))
        return bool(p and list(p.get_editor_property("path_points")))

    def bounds(self):
        everything = actors()
        if not [a for a in everything if isinstance(a, unreal.NavMeshBoundsVolume)]:
            lo, hi = None, None
            for a in everything:
                if isinstance(a, unreal.StaticMeshActor):
                    origin, extent = a.get_actor_bounds(False)
                    lo = origin - extent if lo is None else unreal.Vector(min(lo.x, origin.x - extent.x), min(lo.y, origin.y - extent.y), min(lo.z, origin.z - extent.z))
                    hi = origin + extent if hi is None else unreal.Vector(max(hi.x, origin.x + extent.x), max(hi.y, origin.y + extent.y), max(hi.z, origin.z + extent.z))
            if lo is not None:
                vol = unreal.get_editor_subsystem(unreal.EditorActorSubsystem).spawn_actor_from_class(unreal.NavMeshBoundsVolume, (lo + hi) * 0.5)
                vol.set_actor_scale3d((hi - lo) * 0.005 + unreal.Vector(0.1, 0.1, 1))  # the volume's brush is 200 cm across
                self.lines.append("added a nav bounds volume around the level (in memory)")

    def markers(self):
        prefixes = self.cfg.get("markers", {})
        everything = actors()
        return {kind: sorted([a for a in everything if prefix and a.get_actor_label().startswith(prefix)], key=lambda a: a.get_actor_label())
                for kind, prefix in prefixes.items()}

    def measure(self):
        checks = self.cfg.get("checks", {})
        marks = self.markers()
        self.lines.append("%s: %s" % (self.name, ", ".join("%d %s" % (len(v), k) for k, v in marks.items())))
        w = world()

        def required(kind, check):
            matches = marks.get(kind, [])
            if not matches:
                prefix = self.cfg.get("markers", {}).get(kind)
                self.found.append(common.finding("level_missing_marker", "fail", "layout",
                    "%s: %s needs %s markers, found 0 (prefix %r)" % (self.name, check, kind, prefix), kind))
            return matches

        reach = checks.get("reach")
        if reach:
            starts = required(reach.get("from", ""), "reach.from")
            far = unreal.Vector(1e6, 1e6, 1e6)
            if starts and not self.near(w, starts[0].get_actor_location(), far):
                self.found.append(common.finding("navmesh", "fail", "layout", "%s: Unreal built no navigation in this map, so reach wasn't measured (is there walkable "
                    "collision inside its nav bounds, and is navigation locked in the editor?)" % self.name, self.name))
                starts, reach = [], {}
                self.count += 1
            for kind in reach.get("to") or [""]:
                for goal in required(kind, "reach.to"):
                    for start in starts:
                        self.count += 1
                        why = self.path(w, start.get_actor_location(), goal.get_actor_location())
                        if why:
                            self.found.append(common.finding("reach", "fail", "layout", "%s: %s can't be reached from %s: %s" % (
                                self.name, goal.get_actor_label(), start.get_actor_label(), why), goal.get_actor_label()))
        door = checks.get("door_clearance")
        if door:
            depth = door.get("depth", 1.0) * 100
            must = self.cfg.get("must_fit", [])
            bodies = self.cfg.get("bodies", {})
            missing = [body for body in must if body not in bodies]
            if not bodies or missing:
                self.found.append(common.finding("level_missing_body", "fail", "layout",
                    "%s: door_clearance needs body dimensions for %s" % (self.name, ", ".join(missing) or "at least one body")))
            for d in required(door.get("markers", "door"), "door_clearance"):
                for body, size in bodies.items():
                    self.count += 1
                    r, h = size[0] * 100, size[1] * 100
                    fwd = d.get_actor_forward_vector()
                    o = -depth / 2
                    while o <= depth / 2 + 0.1:
                        at = d.get_actor_location() + fwd * o
                        hit = capsule_blocked(at, r, h, [d])
                        if hit:
                            ok = body in must
                            self.found.append(common.finding("door_clearance", "fail" if ok else "note", "art",
                                "%s: %s (%.2f m wide, %.2f m tall) doesn't fit through %s: blocked %.2f m into the doorway by %s%s" % (
                                    self.name, body, size[0] * 2, size[1], d.get_actor_label(), (o + depth / 2) / 100, hit[0].get_actor_label(),
                                    "" if ok else " (not in must_fit)"), d.get_actor_label()))
                            break
                        o += 10
        stuck = checks.get("stuck")
        if stuck:
            for kind in stuck.get("markers") or [""]:
                for m in required(kind, "stuck"):
                    self.count += 1
                    hit = capsule_blocked(m.get_actor_location(), self.radius * 0.9, self.height, [m])
                    if hit:
                        self.found.append(common.finding("stuck", "fail", "layout", "%s: %s: whatever is placed there is inside %s" % (
                            self.name, m.get_actor_label(), hit[0].get_actor_label()), m.get_actor_label()))
        budget = checks.get("budget")
        if budget:
            self.count += 1
            self.budget(budget)

    def near(self, w, at, extent):
        """The walkable ground closest to a point, no farther than extent (cm), or None."""
        spot = unreal.NavigationSystemV1.project_point_to_navigation(w, at, None, None, extent)
        return (spot[-1] if spot[0] else None) if isinstance(spot, tuple) else spot

    def path(self, w, a, b):
        # Unreal looks for the ground within 50 cm; a button on a wall is farther from it than that. Look as far as
        # the path may end from the goal.
        reach = max(100, self.radius * 2)
        off = []
        for name, at in (("start", a), ("goal", b)):
            spot = self.near(w, at, unreal.Vector(reach, reach, 250))
            if spot is None:
                off.append("the %s %s has no walkable ground within %.1f m" % (name, fmt(at), reach / 100))
            elif name == "start":
                a = spot
            else:
                target = spot
        if off:
            return "no path at all: " + ", and ".join(off)
        p = unreal.NavigationSystemV1.find_path_to_location_synchronously(w, a, target)
        points = list(p.get_editor_property("path_points")) if p else []
        if not points:
            return "no path at all between %s and %s" % (fmt(a), fmt(b))
        end = points[-1]
        gap = ((end.x - b.x) ** 2 + (end.y - b.y) ** 2) ** 0.5
        if p.is_partial() or gap > max(100, self.radius * 2):
            rise = (b.z - end.z) / 100
            return "the closest the agent gets on foot is %.1f m away%s, at %s" % (
                gap / 100, " and %.1f m %s it" % (abs(rise), "below" if rise > 0 else "above") if abs(rise) >= 1 else "", fmt(end))
        return None

    def budget(self, budget):
        tris = meshes = 0
        lights = shadows = 0
        for a in actors():
            for comp in a.get_components_by_class(unreal.StaticMeshComponent):
                mesh = comp.get_editor_property("static_mesh")
                meshes += 1
                if mesh:
                    try:
                        tris += mesh.get_num_triangles(0)
                    except Exception:  # noqa: BLE001
                        pass
            meshes += len(a.get_components_by_class(unreal.SkeletalMeshComponent))
            for comp in a.get_components_by_class(unreal.LightComponent):
                if comp.get_editor_property("visible"):
                    lights += 1
                    shadows += 1 if comp.get_editor_property("cast_shadows") else 0
        have = {"tris": tris, "meshes": meshes, "lights": lights, "shadow_lights": shadows}
        for key, value in have.items():
            if key in budget and value > budget[key]:
                self.found.append(common.finding("budget", "warn", "art", "%s: %d %s, budget %d" % (self.name, value, key.replace("_", " "), budget[key])))
        self.lines.append("    %d triangle(s), %d mesh(es), %d light(s), %d casting shadows" % (tris, meshes, lights, shadows))

    def finish(self, count=None):
        if self.handle is not None:
            unreal.unregister_slate_post_tick_callback(self.handle)
            self.handle = None
        res = {"count": self.count if count is None else count, "findings": self.found, "lines": self.lines,
               "looked_at": "Looked at %d measurement(s) in %s, after %d editor tick(s) for navigation." % (self.count, self.name, self.ticks)}
        common.finish("level", res, self.cfg)
        common.done()


LEVEL = None


def run(argv):
    global LEVEL
    LEVEL = Level(argv)  # kept alive for its tick callback
    LEVEL.start()
