"""sheet CONFIG: measured render sheets, as Godot's and Unity's sheets: dead-on front, side and top orthographic views
of each subject with its bounds, size, bones and named points, in one PNG per subject. The editor renders the views
and writes reports/gv/sheet_raw.json; gv-unreal draws the marks and writes the report (core/sheet.py).
Needs a GPU: gv-unreal runs this one in the editor with rendering on (-RenderOffscreen, no window).
Config (verify/sheet.json):
  {"subjects": [{"scene": "/Game/Anim/hero/hero" (a static or skeletal mesh, or a Blueprint),
                 "clip": "/Game/Anim/hero/heroWave", "time": 0.5,
                 "points": {"hand": "hand_l" (a bone, socket or component name)}}]}
The subject faces +X: front looks at it from +X, side from +Y, top from above."""
import json
import os

import unreal

from gv_unreal import common
from gv_unreal import shots

VIEW = 512
STABLE_TRIES = 40
VIEWS = (("front", (1, 0, 0), (0, 0, 1)), ("side", (0, 1, 0), (0, 0, 1)), ("top", (0, 0, 1), (1, 0, 0)))


def vec(v):
    return [v.x, v.y, v.z]


class Sheet:
    def __init__(self, argv):
        self.cfg = common.config(argv)
        self.folder = os.path.join(common.project(), "reports", "gv")
        os.makedirs(self.folder, exist_ok=True)
        self.raw = os.path.join(self.folder, "sheet_raw.json")
        if os.path.exists(self.raw):
            os.remove(self.raw)
        self.todo = list(self.cfg.get("subjects", []))
        self.findings, self.subjects = [], []
        self.sub = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
        self.stage, self.wait, self.handle = "level", 2, None
        self.actor = self.light = self.cap = None

    def start(self):
        self.handle = unreal.register_slate_post_tick_callback(self.tick)

    def warn(self, level, text):
        self.findings.append(common.finding("setup", level, "", text))

    def tick(self, _dt):
        try:
            if self.wait > 0:
                self.wait -= 1
                return
            getattr(self, "on_" + self.stage)()
        except Exception as e:  # noqa: BLE001 - reported; the next subject still runs
            unreal.log_error("GV| sheet: %s" % e)
            self.warn("fail", "%s: %s" % (self.spec.get("scene", "?") if getattr(self, "spec", None) else "?", e))
            self.clean()
            self.stage = "next"

    def on_level(self):
        common.new_temp_level("GV_Sheet")
        light = self.sub.spawn_actor_from_class(unreal.DirectionalLight, unreal.Vector(0, 0, 500), unreal.Rotator(0, -45, 210))
        try:
            light.get_component_by_class(unreal.DirectionalLightComponent).set_intensity(3.0)
        except Exception:  # noqa: BLE001
            pass
        self.light = light
        self.stage = "next"

    def on_next(self):
        if not self.todo:
            return self.finish()
        self.spec = self.todo.pop(0)
        path = self.spec.get("scene", "")
        asset = unreal.load_asset(path) if unreal.EditorAssetLibrary.does_asset_exist(path) else None
        if asset is None:
            self.warn("fail", "subject not found: %s" % path)
            return
        self.actor = self.sub.spawn_actor_from_object(asset, unreal.Vector(0, 0, 0))
        if self.actor is None:
            self.warn("fail", "%s can't be placed in a level" % path)
            return
        clip = self.spec.get("clip", "")
        skel = self.actor.get_component_by_class(unreal.SkeletalMeshComponent)
        if clip:
            anim = unreal.load_asset(clip) if unreal.EditorAssetLibrary.does_asset_exist(clip) else None
            if anim is None or skel is None:
                self.warn("warn", "%s: no clip %s%s" % (path, clip, "" if skel else " (not a skeletal mesh)"))
            else:
                skel.set_update_animation_in_editor(True)
                skel.set_animation_mode(unreal.AnimationMode.ANIMATION_SINGLE_NODE)
                skel.play_animation(anim, False)
                skel.set_position(float(self.spec.get("time", 0.0)), False)
                skel.set_play_rate(0.0)
        self.stage, self.wait = "measure", 10

    def on_measure(self):
        path = self.spec.get("scene", "")
        skel = self.actor.get_component_by_class(unreal.SkeletalMeshComponent)
        bones, points = [], {}
        if skel is not None:
            for i in range(skel.get_num_bones()):
                name = skel.get_bone_name(i)
                parent = skel.get_parent_bone(name)
                if parent and str(parent) != "None":
                    bones.append([vec(skel.get_socket_location(parent)), vec(skel.get_socket_location(name))])
        for label, where in self.spec.get("points", {}).items():
            comps = [c for c in self.actor.get_components_by_class(unreal.SceneComponent)]
            hit = None
            for c in comps:
                if c.does_socket_exist(where):
                    hit = c.get_socket_location(where)
                    break
            if hit is None:
                named = [c for c in comps if c.get_name() == where]
                hit = named[0].get_world_location() if named else None
            if hit is None:
                self.warn("warn", "%s: point '%s' not found at %s" % (path, label, where))
            else:
                points[label] = vec(hit)
        origin, extent = self.actor.get_actor_bounds(False)
        lo = [origin.x - extent.x, origin.y - extent.y, origin.z - extent.z]
        hi = [origin.x + extent.x, origin.y + extent.y, origin.z + extent.z]
        for a, b in bones:
            for p in (a, b):
                lo = [min(lo[i], p[i]) for i in range(3)]
                hi = [max(hi[i], p[i]) for i in range(3)]
        if max(hi[i] - lo[i] for i in range(3)) <= 0:
            self.warn("fail", "%s: nothing visible" % path)
            self.clean()
            self.stage = "next"
            return
        n = len(self.subjects)
        self.current = {"name": path.rsplit("/", 1)[-1], "scene": path, "clip": self.spec.get("clip", ""), "box": [lo, hi],
                        "bones": bones, "points": points, "views": []}
        self.view_todo = [(name, d, u, os.path.join(self.folder, "sheet_view_%d_%s.png" % (n, name))) for name, d, u in VIEWS]
        self.stage = "view"

    def on_view(self):
        if not self.view_todo:
            self.subjects.append(self.current)
            self.clean()
            self.stage = "next"
            return
        name, d, u, png = self.view_todo[0]
        lo, hi = self.current["box"]
        centre = unreal.Vector(*[(lo[i] + hi[i]) / 2 for i in range(3)])
        size = [hi[i] - lo[i] for i in range(3)]
        diag = sum(s * s for s in size) ** 0.5
        right = [d[1] * u[2] - d[2] * u[1], d[2] * u[0] - d[0] * u[2], d[0] * u[1] - d[1] * u[0]]  # up x dir, mirrored below
        w = sum(abs(size[i] * right[i]) for i in range(3))
        h = sum(abs(size[i] * u[i]) for i in range(3))
        span = max(w, h) * 1.25 + 1.0
        at = centre + unreal.Vector(*d) * (diag * 2 + 100)
        rot = unreal.MathLibrary.make_rot_from_xz(unreal.Vector(-d[0], -d[1], -d[2]), unreal.Vector(*u))
        cap = self.sub.spawn_actor_from_class(unreal.SceneCapture2D, at, rot)
        comp = cap.get_component_by_class(unreal.SceneCaptureComponent2D)
        comp.set_editor_property("projection_type", unreal.CameraProjectionMode.ORTHOGRAPHIC)
        comp.set_editor_property("ortho_width", span)
        comp.set_editor_property("capture_source", unreal.SceneCaptureSource.SCS_FINAL_COLOR_LDR)
        comp.set_editor_property("capture_every_frame", False)
        comp.set_editor_property("capture_on_movement", False)
        comp.set_editor_property("post_process_settings", shots.quiet_settings())
        comp.set_editor_property("post_process_blend_weight", 1.0)
        target = unreal.RenderingLibrary.create_render_target2d(shots.world(), VIEW, VIEW, unreal.TextureRenderTargetFormat.RTF_RGBA8_SRGB)
        comp.set_editor_property("texture_target", target)
        self.cap, self.comp, self.target = cap, comp, target
        self.last, self.tries = None, 0
        self.current["views"].append({"name": name, "png": png, "centre": vec(at), "right": vec(rot.get_right_vector()),
                                      "up": vec(rot.get_up_vector()), "span": span, "px": VIEW})
        self.stage, self.wait = "grab", 3

    def on_grab(self):
        name, _d, _u, png = self.view_todo[0]
        self.comp.capture_scene()
        self.tries += 1
        tmp = "sheet_try"
        unreal.RenderingLibrary.export_render_target(shots.world(), self.target, self.folder.replace("\\", "/"), tmp)
        path = os.path.join(self.folder, tmp)
        for ext in ("", ".png"):
            if os.path.exists(path + ext):
                path += ext
                break
        data = open(path, "rb").read() if os.path.exists(path) else None
        if data is not None and (data == self.last or self.tries >= STABLE_TRIES):
            os.replace(path, png)
            self.cap.destroy_actor()
            self.cap = None
            self.view_todo.pop(0)
            self.stage = "view"
            return
        self.last = data
        self.wait = 3

    def clean(self):
        for a in (self.cap, self.actor):
            if a is not None:
                try:
                    a.destroy_actor()
                except Exception:  # noqa: BLE001
                    pass
        self.cap = self.actor = None

    def finish(self):
        unreal.unregister_slate_post_tick_callback(self.handle)
        with open(self.raw, "w", encoding="utf-8", newline="\n") as fh:
            json.dump({"unit": 0.01, "findings": self.findings, "subjects": self.subjects}, fh)
        unreal.log("GV| rendered %d subject(s); drawing the sheets next" % len(self.subjects))
        common.done()


SHEET = None


def run(argv):
    global SHEET
    SHEET = Sheet(argv)  # kept alive for its tick callback
    SHEET.start()
