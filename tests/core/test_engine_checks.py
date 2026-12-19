"""The checks Unity and Unreal read from project files (core/export_check.py, health_check.py, data_check.py,
handheld.py, gv.changed_list): on the examples' planted bugs, and on small made-up projects for what the
examples don't hold."""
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
