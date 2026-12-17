"""shots CONFIG [--only NAME]: renders each shot to reports/gv/shots/new/NAME.png; gv-unreal then compares them
with their baselines (core/shots.py, the same comparison as Godot's and Unity's shots checks).
Needs a GPU: gv-unreal runs this one in the editor with rendering on (-RenderOffscreen, no window).
Config (verify/shots.json):
  {"shots": [{"name": "yard", "scene": "/Game/Maps/L_Shots", "size": [640, 360],
              "camera": "Cam_Yard" (the label of a CameraActor; else the map's first camera),
              "hide": ["Clock"] (actor labels hidden first), "ignore": [[x, y, w, h]]}],
   "baselines": "verify/baselines", "pixel_tolerance": 0.1, "max_changed": 0.0005, "shift": 1}
Each shot is captured again until two captures in a row match, so shaders still compiling and textures still
streaming in don't make it flaky; the effects that differ frame to frame (auto exposure, motion blur, temporal
anti-aliasing, film grain) are off in the capture."""
import os
import shutil

import unreal

from gv_unreal import common

STABLE_TRIES = 40


def world():
    return unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()


def actors():
    return unreal.get_editor_subsystem(unreal.EditorActorSubsystem).get_all_level_actors()


def quiet_settings():
    s = unreal.PostProcessSettings()
    for flag, value in (("auto_exposure_method", unreal.AutoExposureMethod.AEM_MANUAL), ("auto_exposure_bias", 0.0),
                        ("auto_exposure_apply_physical_camera_exposure", False), ("motion_blur_amount", 0.0),
                        ("film_grain_intensity", 0.0), ("vignette_intensity", 0.0), ("bloom_intensity", 0.0)):
        try:
            s.set_editor_property("override_" + flag, True)
            s.set_editor_property(flag, value)
        except Exception:  # noqa: BLE001 - a setting missing from this engine version
            pass
    return s


class Shots:
    def __init__(self, argv):
        self.cfg = common.config(argv)
        only = common.arg(argv, "--only")
        self.todo = [s for s in self.cfg.get("shots", []) if not only or s.get("name") == only]
        self.out = os.path.join(common.project(), "reports", "gv", "shots", "new")
        if os.path.isdir(self.out):
            shutil.rmtree(self.out)
        os.makedirs(self.out)
        self.handle = None
        self.shot = None
        self.capture = None
        self.last = None
        self.tries = 0
        self.wait = 0

    def start(self):
        self.handle = unreal.register_slate_post_tick_callback(self.tick)

    def tick(self, _dt):
        try:
            if self.wait > 0:
                self.wait -= 1
                return
            if self.shot is None:
                if not self.todo:
                    return self.finish()
                self.begin(self.todo.pop(0))
                self.wait = 5
                return
            self.grab()
        except Exception as e:  # noqa: BLE001 - reported, and the editor still stops
            unreal.log_error("GV| shot %s: %s" % (self.shot.get("name") if self.shot else "?", e))
            self.shot = None

    def begin(self, spec):
        self.shot, self.last, self.tries = spec, None, 0
        scene = spec.get("scene", "")
        if not unreal.EditorAssetLibrary.does_asset_exist(scene):
            unreal.log_error("GV| shot %s: map not found: %s" % (spec.get("name"), scene))
            self.shot = None
            return
        unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).load_level(scene)
        all_actors = actors()
        for a in all_actors:
            if a.get_actor_label() in spec.get("hide", []):
                a.set_is_temporarily_hidden_in_editor(True)
                a.set_actor_hidden_in_game(True)
        cams = [a for a in all_actors if isinstance(a, unreal.CameraActor)]
        want = spec.get("camera")
        cam = next((c for c in cams if c.get_actor_label() == want), None) if want else (sorted(cams, key=lambda c: c.get_actor_label()) or [None])[0]
        if cam is None:
            unreal.log_error("GV| shot %s: no camera%s in %s (place a CameraActor)" % (spec.get("name"), " labelled " + want if want else "", scene))
            self.shot = None
            return
        w, h = spec.get("size", [640, 360])
        cap = unreal.get_editor_subsystem(unreal.EditorActorSubsystem).spawn_actor_from_class(
            unreal.SceneCapture2D, cam.get_actor_location(), cam.get_actor_rotation())
        comp = cap.get_component_by_class(unreal.SceneCaptureComponent2D)
        lens = cam.get_component_by_class(unreal.CameraComponent)
        comp.set_editor_property("fov_angle", lens.get_editor_property("field_of_view"))
        comp.set_editor_property("capture_source", unreal.SceneCaptureSource.SCS_FINAL_COLOR_LDR)
        comp.set_editor_property("capture_every_frame", False)
        comp.set_editor_property("capture_on_movement", False)
        comp.set_editor_property("post_process_settings", quiet_settings())
        comp.set_editor_property("post_process_blend_weight", 1.0)
        for flag in ("TemporalAA", "MotionBlur", "EyeAdaptation", "Grain"):
            try:
                comp.set_editor_property("show_flag_settings", list(comp.get_editor_property("show_flag_settings")) +
                                         [unreal.EngineShowFlagsSetting(show_flag_name=flag, enabled=False)])
            except Exception:  # noqa: BLE001
                pass
        target = unreal.RenderingLibrary.create_render_target2d(world(), w, h, unreal.TextureRenderTargetFormat.RTF_RGBA8_SRGB)
        comp.set_editor_property("texture_target", target)
        self.capture = (cap, comp, target)

    def grab(self):
        cap, comp, target = self.capture
        comp.capture_scene()
        self.tries += 1
        name = self.shot.get("name", "shot")
        tmp = "%s_try" % name
        unreal.RenderingLibrary.export_render_target(world(), target, self.out.replace("\\", "/"), tmp)
        path = os.path.join(self.out, tmp)
        for ext in ("", ".png"):
            if os.path.exists(path + ext):
                path += ext
                break
        data = open(path, "rb").read() if os.path.exists(path) else None
        if data is not None and (data == self.last or self.tries >= STABLE_TRIES):
            os.replace(path, os.path.join(self.out, name + ".png"))
            unreal.log("GV| %s: %dx%d from %s%s" % (name, target.get_editor_property("size_x"), target.get_editor_property("size_y"),
                                                     self.shot.get("camera") or "the first camera",
                                                     "" if data == self.last else " (it never settled: %d captures)" % self.tries))
            cap.destroy_actor()
            self.shot = None
            return
        self.last = data
        self.wait = 3

    def finish(self):
        unreal.unregister_slate_post_tick_callback(self.handle)
        common.done()


SHOTS = None


def run(argv):
    global SHOTS
    SHOTS = Shots(argv)  # kept alive for its tick callback
    SHOTS.start()
