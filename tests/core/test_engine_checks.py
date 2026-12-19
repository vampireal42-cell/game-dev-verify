"""The checks Unity and Unreal read from project files (core/export_check.py, health_check.py, data_check.py,
rpc_audit.py, handheld.py, gv.changed_list): on the examples' planted bugs, and on small made-up projects for what the
examples don't hold."""
import contextlib
import io
import json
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
