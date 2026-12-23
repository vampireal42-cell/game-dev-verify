"""The checks Unity and Unreal read from project files (core/export_check.py, health_check.py, data_check.py,
rpc_audit.py, handheld.py, gv.changed_list): on the examples' planted bugs, and on small made-up projects for what the
examples don't hold."""
import contextlib
import io
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "core"))
sys.path.insert(0, os.path.join(ROOT, "bin"))
import data_check  # noqa: E402
import export_check  # noqa: E402
import gv  # noqa: E402
import handheld  # noqa: E402
import health_check  # noqa: E402
import pieces  # noqa: E402
import png  # noqa: E402
import sheet  # noqa: E402
import tiles  # noqa: E402
import anim2d  # noqa: E402
import brief  # noqa: E402
import anim_frames  # noqa: E402
import grip_fit  # noqa: E402
import coop_steps  # noqa: E402
import udp_relay  # noqa: E402
import rpc_audit  # noqa: E402

UNITY = os.path.join(ROOT, "unity", "Example")
UNREAL = os.path.join(ROOT, "unreal", "Example")


def codes(res, level=None):
    return sorted(f["check"] for f in res["findings"] if level is None or f["level"] == level)


def write(root, rel, text, binary=False):
    path = os.path.join(root, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb" if binary else "w", **({} if binary else {"encoding": "utf-8"})) as fh:
        fh.write(text)
    return path


class Export(unittest.TestCase):
    def test_unity_example(self):
        res = export_check.unity(UNITY, {})
        self.assertEqual(codes(res), ["export_editor_code", "export_resource_missing", "export_scene_missing", "export_scene_not_in_build"])
        text = " ".join(f["text"] for f in res["findings"])
        self.assertIn("'Credits'", text)
        self.assertNotIn("'Clean'", text, "a scene in the build loads fine")

    def test_unreal_example(self):
        res = export_check.unreal(UNREAL, {})
        self.assertEqual(codes(res), ["export_data_left", "export_map_missing", "export_map_not_cooked"])

    def test_editor_code_inside_unity_editor_is_fine(self):
        self.assertTrue(export_check.guarded_by_editor_define("#if UNITY_EDITOR\nUnityEditor.Selection.activeObject = null;\n#endif\n"))
        self.assertFalse(export_check.guarded_by_editor_define("#if !UNITY_EDITOR\n#endif\nUnityEditor.EditorUtility.SetDirty(x);\n"))

    def test_unreal_editor_module_and_staged_data(self):
        root = tempfile.mkdtemp()
        try:
            write(root, "Config/DefaultEngine.ini", "[/Script/EngineSettings.GameMapsSettings]\nGameDefaultMap=/Game/L_A.L_A\n")
            write(root, "Content/L_A.umap", b"", binary=True)
            write(root, "Content/Data/a.json", "{}")
            write(root, "Config/DefaultGame.ini", '[/Script/UnrealEd.ProjectPackagingSettings]\n+DirectoriesToAlwaysStageAsUFS=(Path="Data")\n')
            write(root, "Source/Game/Game.Build.cs", 'PublicDependencyModuleNames.AddRange(new[] { "Core", "UnrealEd" });')
            write(root, "Source/GameEditor/GameEditor.Build.cs", 'PublicDependencyModuleNames.AddRange(new[] { "UnrealEd" });')
            self.assertEqual(codes(export_check.unreal(root, {})), ["export_editor_module"])
        finally:
            shutil.rmtree(root)


class Health(unittest.TestCase):
    def test_unity_example(self):
        res = health_check.unity(UNITY, {})
        self.assertEqual(codes(res, "fail"), ["connection"])
        self.assertEqual(codes(res, "warn"), ["node_path"])
        self.assertIn("QuitToDesktop", res["findings"][0]["text"])
        dead = [f["node"] for f in res["findings"] if f["check"] == "dead_file"]
        self.assertIn("Assets/Audio/old_jingle.wav", dead)
        self.assertNotIn("Assets/Scripts/Menus.cs", dead, "a scene's UnityEvent uses it")

    def test_unreal_unused_assets(self):
        root = tempfile.mkdtemp()
        try:
            write(root, "Content/__ExternalActors__/Maps/Town/00/4M/F12X.uasset", b"\x00/Game/Props/SM_Crate\x00", binary=True)
            write(root, "Content/Props/SM_Crate.uasset", b"\x00/Game/Props/SM_Crate\x00", binary=True)
            write(root, "Content/Props/SM_Lost.uasset", b"\x00/Game/Props/SM_Lost\x00/Game/Props/SM_Lost2.SM_Lost2\x00", binary=True)
            write(root, "Content/Props/SM_Lost2.uasset", b"\x00", binary=True)
            write(root, "Content/UI/W_Hud.uasset", b"\x00", binary=True)
            write(root, "Config/DefaultGame.ini", b"HudClass=/Game/UI/W_Hud.W_Hud_C\n", binary=True)
            dead = [f["node"] for f in health_check.unreal(root, {})["findings"] if f["check"] == "dead_file"]
            self.assertEqual(dead, ["/Game/Props/SM_Lost"], "placed actors aren't unused, what they use is used, naming itself isn't use")
        finally:
            shutil.rmtree(root)

    def test_unreal_redirector(self):
        root = tempfile.mkdtemp()
        try:
            write(root, "Content/Old/BP_Torch.uasset", b"\x00\x00ObjectRedirector\x00/Game/New/BP_Torch\x00", binary=True)
            write(root, "Content/New/BP_Torch.uasset", b"\x00BlueprintGeneratedClass\x00", binary=True)
            self.assertIn("redirector", codes(health_check.unreal(root, {})))
        finally:
            shutil.rmtree(root)


class Data(unittest.TestCase):
    SPEC = {"name": "items", "fields": {"weight": {"min": 0, "max": 50}, "title": {"required": True},
                                        "kind": {"one_of": ["tool", "food"]}, "icon": {"exists": True}}, "unique": ["id"]}

    def test_rules(self):
        records = [("a", {"id": "x", "weight": 4, "title": "A", "kind": "tool", "icon": "ok"}),
                   ("b", {"id": "x", "weight": "60", "title": " ", "kind": "rock", "icon": "gone"}),
                   ("c", {"id": "y", "title": "C", "kind": "food", "icon": None})]
        found, table = data_check.check_set(self.SPEC, records, lambda v: v == "ok")
        self.assertEqual(sorted(f["check"] for f in found), ["data_field", "data_missing", "data_range", "data_required", "data_unique", "data_value"])
        self.assertEqual(table[0], "items (3)")

    def test_unity_example(self):
        import json
        res = data_check.unity(UNITY, json.load(open(os.path.join(UNITY, "verify", "data.json"), encoding="utf-8")))
        self.assertEqual(codes(res), ["data_range", "data_required"])


class Rpc(unittest.TestCase):
    def test_unity_example(self):
        res = rpc_audit.unity(UNITY, {})
        self.assertEqual(codes(res), ["rpc_objects", "rpc_sender"])
        self.assertIn("OpenDoorRpc", " ".join(f["text"] for f in res["findings"]))

    def test_unreal_example(self):
        res = rpc_audit.unreal(UNREAL, {})
        self.assertEqual(codes(res), ["rpc_param", "rpc_validate"])

    def test_mirror_and_netcode_rules(self):
        with tempfile.TemporaryDirectory() as root:
            write(root, "Assets/A.cs", """
public class A : NetworkBehaviour {
    [Command(requiresAuthority = false)]
    public void CmdTake(GameObject thing) { Destroy(thing); }
    [Command(requiresAuthority = false)]
    void CmdSay(string s, NetworkConnectionToClient sender = null) { Log(sender, s); }
    [Command]
    void CmdMove(Vector3 to) { transform.position = to; }
    [ServerRpc(RequireOwnership = false)]
    void HitServerRpc(int d) => hp -= d;
    [Rpc(SendTo.Server, InvokePermission = RpcInvokePermission.Server)]
    void OnlyServerRpc() { }
    // [Rpc(SendTo.Server)] void Commented() { }
    void Load() { JsonConvert.DeserializeObject(s, new JsonSerializerSettings { TypeNameHandling = TypeNameHandling.Auto }); }
}""")
            res = rpc_audit.unity(root, {"trusted": []})
            self.assertEqual(codes(res), ["rpc_objects", "rpc_param", "rpc_sender", "rpc_sender"])
            names = " ".join(f["text"] for f in res["findings"] if f["check"] == "rpc_sender")
            self.assertIn("CmdTake", names)
            self.assertIn("HitServerRpc", names)
            self.assertEqual(codes(rpc_audit.unity(root, {"trusted": ["CmdTake", "HitServerRpc"]})), ["rpc_objects", "rpc_param"])

    def test_unreal_class_and_subclass_params(self):
        with tempfile.TemporaryDirectory() as root:
            write(root, "Source/G/P.h", """
UFUNCTION(Server, Reliable, WithValidation)
void ServerSpawn(TSubclassOf<AActor> Kind, FVector At);
UFUNCTION(Client, Reliable)
void ClientShow(UObject* Thing);
""")
            res = rpc_audit.unreal(root, {})
            self.assertEqual(codes(res), ["rpc_param"])


def quad(x0, x1, y, z0, z1, up=True):
    """Two triangles of a horizontal quad at height y, facing up (or down), as the engines write them."""
    n = [0, 1 if up else -1, 0]
    return [[x0, y, z0, x1, y, z0, x1, y, z1] + n, [x0, y, z0, x1, y, z1, x0, y, z1] + n]


def cube(x0, x1, y0, y1, z0, z1):
    """A closed box's 12 triangles with outward normals."""
    t = []
    t += quad(x0, x1, y1, z0, z1, True) + quad(x0, x1, y0, z0, z1, False)
    for x, n in ((x0, -1), (x1, 1)):
        t += [[x, y0, z0, x, y1, z0, x, y1, z1, n, 0, 0], [x, y0, z0, x, y1, z1, x, y0, z1, n, 0, 0]]
    for z, n in ((z0, -1), (z1, 1)):
        t += [[x0, y0, z, x1, y0, z, x1, y1, z, 0, 0, n], [x0, y0, z, x1, y1, z, x0, y1, z, 0, 0, n]]
    return t


class Pieces(unittest.TestCase):
    def test_overlapping_tops_fight(self):
        found = pieces.piece_zfight({"tris": quad(0, 2, 1, 0, 2) + quad(1, 3, 1, 0, 2)}, 1.0, 1)
        self.assertEqual(len(found), 1)
        self.assertIn("z-fighting", found[0])

    def test_side_by_side_and_buried_faces_dont(self):
        self.assertEqual(pieces.piece_zfight({"tris": quad(0, 1, 1, 0, 1) + quad(1, 2, 1, 0, 1)}, 1.0, 1), [])
        # A small box's top sits in the big box's top plane but inside it? No: a box inside a box shares no plane.
        # A plank lying on the floor: its bottom faces down at the lowest level, never seen.
        self.assertEqual(pieces.piece_zfight({"tris": cube(0, 1, 0, 0.1, 0, 1) + quad(-1, 2, 0, -1, 2, False)}, 1.0, 1), [])
        # A face buried inside another solid: the small box's top lies in the big box's middle, under its top.
        self.assertEqual(pieces.piece_zfight({"tris": cube(0, 4, 0, 2, 0, 4) + quad(1, 3, 1, 1, 3) + quad(1.5, 2.5, 1, 1, 3)}, 1.0, 1), [])

    def test_run_against_the_next_piece(self):
        wall = cube(-0.1, 2.1, 0, 3, 0, 0.2)  # 2.2 m wide, butted every 2 m: the ends overlap by 0.2 m
        self.assertEqual(pieces.piece_zfight({"tris": wall}, 1.0, 1), [])
        found = pieces.piece_zfight({"tris": wall, "run": 2.0}, 1.0, 1)
        self.assertTrue(any("next piece" in f for f in found), found)

    def test_unreal_units_and_up_axis(self):
        cm = [[t[0] * 100, t[2] * 100, t[1] * 100, t[3] * 100, t[5] * 100, t[4] * 100, t[6] * 100, t[8] * 100, t[7] * 100, t[9], t[11], t[10]]
              for t in quad(0, 2, 1, 0, 2) + quad(1, 3, 1, 0, 2)]
        found = pieces.piece_zfight({"tris": cm}, 0.01, 2)
        self.assertEqual(len(found), 1)
        self.assertIn("1.00", found[0])  # positions in metres


class Sheet(unittest.TestCase):
    def test_marks_land_where_the_camera_sees_them(self):
        with tempfile.TemporaryDirectory() as root:
            folder = os.path.join(root, "reports", "gv")
            os.makedirs(folder)
            view = os.path.join(folder, "v.png")
            png.write(view, 64, 64, [bytearray(b"\x00\x00\x00\xff" * 64) for _ in range(64)])
            # A front view of a 1 m box at the origin: the camera on +Z, right = +X, up = +Y, 2 m across.
            raw = {"unit": 1.0, "findings": [], "subjects": [{
                "name": "Box", "scene": "Assets/Box.prefab", "clip": "", "box": [[-0.5, 0, -0.5], [0.5, 1, 0.5]],
                "bones": [[[0, 0, 0], [0, 1, 0]]], "points": {"top": [0, 1, 0]},
                "views": [{"name": "front", "png": view, "centre": [0, 0.5, 5], "right": [1, 0, 0], "up": [0, 1, 0], "span": 2.0, "px": 64}]}]}
            with open(os.path.join(folder, "sheet_raw.json"), "w") as fh:
                json.dump(raw, fh)
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(sheet.main(root), 0)
            w, h, rows = png.read(os.path.join(folder, "sheet_Box.png"))
            px = lambda x, y: tuple(rows[y][x * 4:x * 4 + 3])  # noqa: E731
            self.assertEqual(px(16, 40), sheet.YELLOW)  # the box's left edge: x = -0.5 m -> 16 px
            self.assertEqual(px(32, 40), sheet.CYAN)    # the bone up the middle
            self.assertEqual(px(32, 16), sheet.RED)     # the point at the top: y = 1 m -> 16 px
            self.assertFalse(os.path.exists(view))       # the bare view is folded into the sheet


def picture(path, w, h, drawn):
    """A w x h PNG with the pixels where drawn(x, y) is true opaque."""
    png.write(path, w, h, [bytearray(b"".join(b"\xff\xff\xff\xff" if drawn(x, y) else b"\x00\x00\x00\x00" for x in range(w))) for y in range(h)])
    return path


class Tiles(unittest.TestCase):
    def test_godots_rules(self):
        with tempfile.TemporaryDirectory() as root:
            full = tiles.Pictures().get(picture(os.path.join(root, "a.png"), 16, 16, lambda x, y: True))
            half = tiles.Pictures().get(picture(os.path.join(root, "b.png"), 16, 16, lambda x, y: y >= 8))
            square = [[[-8, -8], [8, -8], [8, 8], [-8, 8]]]
            low = [[[-8, 0], [8, 0], [8, 8], [-8, 8]]]
            def grade(pic, shapes):
                return sorted(f["check"] for f in tiles.grade({"name": "t", "path": "p", "rect": [0, 0, 16, 16], "shapes": shapes}, pic, {})[0])
            self.assertEqual(grade(full, square), [])
            self.assertEqual(grade(half, low), [])                 # collision where it's drawn
            self.assertEqual(grade(half, square), ["tile_collision"])
            self.assertEqual(grade(full, []), ["tile_no_collision"])
            self.assertEqual(grade(full, [[[-8, -8], [8, -8], [8, 12], [-8, 12]]]), ["tile_bounds"])

    def test_invisible_wall(self):
        with tempfile.TemporaryDirectory() as root:
            empty = tiles.Pictures().get(picture(os.path.join(root, "c.png"), 16, 16, lambda x, y: False))
            found, _ = tiles.grade({"name": "t", "path": "p", "rect": [0, 0, 16, 16], "shapes": [[[-8, -8], [8, -8], [8, 8], [-8, 8]]]}, empty, {})
            self.assertEqual([f["check"] for f in found], ["tile_invisible"])


class Anim2D(unittest.TestCase):
    def test_feet_measured_from_the_pivot(self):
        with tempfile.TemporaryDirectory() as root:
            a = picture(os.path.join(root, "a.png"), 8, 12, lambda x, y: y <= 11)
            b = picture(os.path.join(root, "b.png"), 8, 12, lambda x, y: y <= 9)   # feet two rows up
            c = picture(os.path.join(root, "c.png"), 8, 14, lambda x, y: y <= 13)  # taller, pivot moved with it
            frame = lambda p, h: {"texture": p, "rect": [0, 0, 8, h], "pivot_y": h}  # noqa: E731
            pics = tiles.Pictures()
            found, _, n = anim2d.grade_sprite({"label": "run", "frames": [frame(a, 12), frame(b, 12)]}, pics, {})
            self.assertEqual([f["check"] for f in found], ["frame_baseline"])
            self.assertEqual(n, 2)
            found, _, _ = anim2d.grade_sprite({"label": "run", "frames": [frame(a, 12), frame(c, 14)]}, pics, {})
            self.assertEqual([f["check"] for f in found], ["frame_size"])  # sizes differ, feet stay on the pivot
            found, _, _ = anim2d.grade_sprite({"label": "run", "frames": [frame(a, 12), None]}, pics, {})
            self.assertEqual([f["check"] for f in found], ["frame_empty"])


class Brief(unittest.TestCase):
    TEXT = """# Brief
Some prose with <b>no</b> tag.
- Doors fit <!-- gv: level verify/level.json | check=door_clearance -->
- [ ] A menu <!-- gv: exists Assets/Menu.unity -->
1. It's fun
| a table | row |
```
- not a line
```
"""

    def test_parse(self):
        items = brief.parse(self.TEXT)
        self.assertEqual([(i["line"], i["tool"], i["text"]) for i in items],
                         [(3, "level", "Doors fit"), (4, "exists", "A menu"), (5, "", "It's fun")])
        self.assertEqual(items[0]["args"], ["verify/level.json"])
        self.assertEqual(items[0]["filters"], {"check": "door_clearance"})

    def test_grades(self):
        item = {"tool": "level", "args": [], "filters": {"check": "door_*"}}
        run = {"code": 1, "count": 3, "error": "", "findings": [{"check": "door_clearance", "level": "fail", "text": "Door_A"}, {"check": "reach", "level": "fail", "text": "x"}]}
        brief.grade_item(item, run)
        self.assertEqual(item["grade"], "broken")
        item = {"tool": "level", "args": [], "filters": {"check": "stuck"}}
        brief.grade_item(item, run)
        self.assertEqual(item["grade"], "built")
        brief.grade_item(item, {"code": 2, "count": 0, "error": "", "findings": []})
        self.assertEqual(item["grade"], "missing")
        item = {"tool": "rpc", "args": [], "filters": {"check": "rpc_sender"}}
        brief.grade_item(item, {"code": 0, "count": 1, "error": "", "findings": [{"check": "rpc_sender", "level": "warn", "text": ""}]})
        self.assertEqual(item["grade"], "built")  # warnings break a line only with level=warn
        item["filters"]["level"] = "warn"
        brief.grade_item(item, {"code": 0, "count": 1, "error": "", "findings": [{"check": "rpc_sender", "level": "warn", "text": ""}]})
        self.assertEqual(item["grade"], "broken")

    def test_exists_on_both_engines(self):
        self.assertTrue(brief.exists(UNITY, "unity", "Assets/Prefabs/Hero.prefab::Armature")[0])
        self.assertFalse(brief.exists(UNITY, "unity", "Assets/Prefabs/Hero.prefab::Tail")[0])
        self.assertFalse(brief.exists(UNITY, "unity", "Assets/Scenes/Pause.unity")[0])
        self.assertTrue(brief.exists(UNREAL, "unreal", "/Game/Maps/L_Play")[0])
        self.assertFalse(brief.exists(UNREAL, "unreal", "/Game/UI/WBP_Pause")[0])


class AnimFrames(unittest.TestCase):
    """The frame rules on hand-made samples: one bone chain Hips -> Foot, a held item."""

    def clip(self, soles, name="walk", loops=True, speed=0.0, held=None, rot=None):
        frames = []
        for i, s in enumerate(soles):
            q = rot[i] if rot else [0, 0, 0, 1]
            fr = {"t": i / 10.0, "soles": [s], "locals": [q + [0, 1, 0], [0, 0, 0, 1, 0, -1, 0]],
                  "globals": [[0, 1, 0], [0, 0, 0]]}
            if held:
                fr["held"] = [held[i]]
            frames.append(fr)
        return {"clip": name, "loops": loops, "fps": 30, "length": len(soles) / 10.0, "speed": speed,
                "bones": ["Hips", "Foot"], "parents": [-1, 0], "frames": frames}

    def judge(self, clip, cfg=None):
        base = {"feet": [{"bone": "Foot"}]}
        base.update(cfg or {})
        found, _, _ = anim_frames.judge({"characters": [{"character": "Hero", "clips": [clip]}]}, base)
        return sorted(f["check"] for f in found)

    def test_good_walk(self):
        self.assertEqual(self.judge(self.clip([[0, 0, 0]] * 5 + [[0, 0.1, 0]] * 5)), [])

    def test_sink_and_float(self):
        self.assertIn("foot_sink", self.judge(self.clip([[0, 0, 0], [0, -0.1, 0], [0, 0, 0]])))
        self.assertIn("foot_float", self.judge(self.clip([[0, 0.2, 0]] * 3)))
        self.assertNotIn("foot_float", self.judge(self.clip([[0, 0.2, 0]] * 3, name="jump"), {"airborne": ["jump*"]}) if False else
                         self.judge(dict(self.clip([[0, 0.2, 0]] * 3, name="jump"), airborne=True)))

    def test_slide(self):
        soles = [[0, 0, z * 0.05] for z in range(6)]
        self.assertIn("foot_slide", self.judge(self.clip(soles)))
        self.assertNotIn("foot_slide", self.judge(self.clip(soles, speed=-0.5)))  # moving back at the clip speed

    def test_pop_and_loop(self):
        turned = [0, 0.7071, 0, 0.7071]
        rot = [[0, 0, 0, 1], [0, 0, 0, 1], turned, turned]
        found = self.judge(self.clip([[0, 0, 0]] * 4, rot=rot))
        self.assertIn("pop", found)
        self.assertIn("loop", found)

    def test_held(self):
        good = {"grip": [0, 1, 0], "hand": [0, 1.01, 0], "points": [[0.5, 1, 0]]}
        far = {"grip": [0, 1, 0], "hand": [0, 1.2, 0], "points": [[0, 0.5, 0]]}
        cfg = {"held": [{"item": "Gun", "max_gap": 0.04, "ignore_bones": []}]}
        self.assertEqual(self.judge(self.clip([[0, 0, 0]] * 2, held=[good, good]), cfg), [])
        found = self.judge(self.clip([[0, 0, 0]] * 2, held=[good, far]), cfg)
        self.assertIn("held_grip", found)
        self.assertIn("held_through_body", found)


class GripFit(unittest.TestCase):
    """A stick held at its grip points into a pillar of body beside the hand: the fit turns it away."""

    def raw(self):
        ident = {"pos": [0, 1, 0], "rot": [[1, 0, 0], [0, 1, 0], [0, 0, 1]]}
        frames = [{"clip": "hold", "t": k / 4.0, "hand": ident, "palm": [0, 1, 0], "support": None,
                   "segs": [[[0.3, 0, 0], [0.3, 2, 0], 0.15, "Spine"]], "aim": False, "hold": True} for k in range(4)]
        item = {"item": "Stick", "hand": "Hand", "attached": True, "t0": {"pos": [0, 0, 0], "rot": [[1, 0, 0], [0, 1, 0], [0, 0, 1]]},
                "points": [[x / 10.0, 0, 0] for x in range(7)], "grip": [0, 0, 0], "fore": None, "barrel": [1, 0, 0], "up": [0, 1, 0],
                "frames": frames}
        return {"characters": [{"character": "Holder", "forward": [0, 0, 1],
                                "config": {"held": [{"item": "Stick", "max_gap": 0.04}]}, "items": [item]}]}

    def test_turns_out_of_the_body(self):
        if grip_fit.np is None:
            self.skipTest("numpy")
        findings, lines, results = grip_fit.solve(self.raw(), max_evals=1500)
        r = results[0]
        self.assertGreater(r["before"]["depth"], 0.1)
        self.assertLess(r["after"]["depth"], 0.011)
        self.assertLess(r["after"]["grip"], 0.04)
        self.assertTrue(r["ok"])
        self.assertEqual([f["check"] for f in findings], ["fit"])
        self.assertEqual(findings[0]["level"], "note")

    def test_rotations(self):
        if grip_fit.np is None:
            self.skipTest("numpy")
        self.assertEqual(len(grip_fit.axis_rotations()), 24)
        R = grip_fit.rot_axis([0, 1, 0], math.pi / 2)
        self.assertEqual(grip_fit.euler_deg(R), [0.0, 90.0, 0.0])


class CoopSteps(unittest.TestCase):
    LABELS = ["host", "client1", "client2"]

    def test_expect_and_same(self):
        step = {"expect": [{"on": "all", "key": "players", "op": "==", "value": 3}, {"on": "clients", "key": "net.rtt_ms", "op": ">=", "value": 80}],
                "same": [{"key": "boxes", "tolerance": 0.05}, "painted"]}
        states = {"host": {"players": 3, "boxes": [5.0], "painted": 1},
                  "client1": {"players": 3, "boxes": [5.02], "painted": 1, "net": {"rtt_ms": 120}},
                  "client2": {"players": 2, "boxes": [4.0], "painted": 0, "net": {"rtt_ms": 20}}}
        problems = coop_steps.judge(step, states, self.LABELS)["problems"]
        self.assertEqual([coop_steps.finding(p) for p in problems], ["coop_expect", "coop_expect", "coop_desync", "coop_desync"])
        self.assertTrue(all("client2" in p for p in problems))

    def test_missing_peer_and_actions(self):
        problems = coop_steps.judge({}, {"host": {}}, self.LABELS)["problems"]
        self.assertEqual([coop_steps.finding(p) for p in problems], ["coop_peer", "coop_peer"])
        self.assertEqual(coop_steps.actions({"do": {"all": "move", "client2": "jump", "host": "spawn"}}, self.LABELS),
                         {"host": "spawn", "client1": "move", "client2": "jump"})


class UdpRelay(unittest.TestCase):
    """An echo server behind the relay: packets come back, late by about twice the latency, and some are lost."""

    def test_delays_and_drops(self):
        import socket
        import threading
        import time
        echo = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        echo.bind(("127.0.0.1", 0))
        echo.settimeout(0.1)
        stop = []

        def serve():
            while not stop:
                try:
                    data, addr = echo.recvfrom(1024)
                    echo.sendto(data, addr)
                except (socket.timeout, OSError):
                    pass
        threading.Thread(target=serve, daemon=True).start()
        relay = udp_relay.Relay(echo.getsockname()[1], latency_ms=50).start()
        c = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        c.settimeout(2)
        t = time.time()
        c.sendto(b"hi", ("127.0.0.1", relay.port))
        self.assertEqual(c.recvfrom(1024)[0], b"hi")
        self.assertGreater(time.time() - t, 0.09)
        lossy = udp_relay.Relay(echo.getsockname()[1], loss=1.0).start()
        c.settimeout(0.3)
        c.sendto(b"gone", ("127.0.0.1", lossy.port))
        self.assertRaises(socket.timeout, c.recvfrom, 1024)
        for r in (relay, lossy):
            r.stop()
        stop.append(1)
        echo.close()
        c.close()


class Handheld(unittest.TestCase):
    def test_unity_text_field_and_no_scaler(self):
        root = tempfile.mkdtemp()
        try:
            write(root, "Assets/A.unity", "--- !u!223 &1\nCanvas:\n  m_Enabled: 1\n--- !u!114 &2\nMonoBehaviour:\n"
                                         "  m_Script: {fileID: 11500000, guid: %s, type: 3}\n" % handheld.UGUI_INPUT_FIELDS[1])
            found = handheld.unity_static(root, [{"scene": "Assets/A.unity"}])
            self.assertEqual(sorted(f["check"] for f in found), ["handheld_stretch", "handheld_text_input"])
        finally:
            shutil.rmtree(root)

    def test_unity_example_scales(self):
        self.assertEqual(handheld.unity_static(UNITY, [{"scene": "Assets/Scenes/Menu.unity"}]), [])


class Changed(unittest.TestCase):
    def test_lists_changed_and_new_files_as_the_load_check_names_them(self):
        root = tempfile.mkdtemp()
        try:
            git = lambda *a: subprocess.run(["git", "-C", root] + list(a), capture_output=True, check=True)  # noqa: E731
            git("init", "-q")
            git("config", "user.email", "t@example.com")
            git("config", "user.name", "t")
            write(root, "Assets/A.cs", "a")
            write(root, "Content/M/SM_A.uasset", "a")
            git("add", ".")
            git("commit", "-qm", "one")
            write(root, "Assets/A.cs", "b")
            write(root, "Assets/B.prefab.meta", "m")
            write(root, "Content/M/SM_B.uasset", "b")
            path, n = gv.changed_list(root, "HEAD", "unity")
            self.assertEqual(open(path, encoding="utf-8").read().split(), ["Assets/A.cs", "Assets/B.prefab"])
            path, n = gv.changed_list(root, "HEAD", "unreal")
            self.assertEqual(open(path, encoding="utf-8").read().split(), ["/Game/M/SM_B"])
        finally:
            shutil.rmtree(root, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
