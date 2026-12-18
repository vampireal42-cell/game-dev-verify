"""bin/gv-unreal.py without Unreal: reading the load log and the automation report, finding things, install."""
import importlib
import json
import os
import shutil
import sys
import tempfile
import unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
sys.path.insert(0, os.path.join(ROOT, "bin"))
gvx = importlib.import_module("gv-unreal")

LOG = """[2026.12.17-10.00.00:000][  0]LogInit: Display: Starting
[2026.12.17-10.00.01:000][  0]LogPython: GV|asset /Game/Blueprints/BP_Door Blueprint
[2026.12.17-10.00.01:100][  0]LogLinker: Warning: [AssetLog] C:\\p\\Content\\Blueprints\\BP_Door.uasset: Failed to load '/Game/Blueprints/BP_Base': Can't find file.
[2026.12.17-10.00.01:100][  0]LogLinker: Warning: [AssetLog] C:\\p\\Content\\Blueprints\\BP_Door.uasset: Failed to load '/Game/Blueprints/BP_Base': Can't find file.
[2026.12.17-10.00.01:200][  0]LogPython: GV|asset /Game/Blueprints/BP_Lamp Blueprint
[2026.12.17-10.00.01:300][  0]LogSomething: Warning: harmless chatter
[2026.12.17-10.00.01:400][  0]LogPython: GV|asset /Game/Materials/MI_Crate MaterialInstanceConstant
[2026.12.17-10.00.01:500][  0]LogScript: Error: Script Msg: something broke
[2026.12.17-10.00.02:000][  0]LogPython: GV|end
[2026.12.17-10.00.02:100][  0]LogLinker: Warning: after the end: not counted
"""


class ReadLoad(unittest.TestCase):
    def test_findings_by_asset(self):
        results = {"assets": [
            {"package": "/Game/Blueprints/BP_Door", "class": "Blueprint", "loaded": True},
            {"package": "/Game/Blueprints/BP_Lamp", "class": "Blueprint", "loaded": True},
            {"package": "/Game/Materials/MI_Crate", "class": "MaterialInstanceConstant", "loaded": True, "missing": ["/Game/Materials/M_Base"]},
            {"package": "/Game/Maps/L_Yard", "class": "World", "loaded": True, "empty_meshes": ["Rock.StaticMeshComponent0"]},
            {"package": "/Game/Broken", "class": "Texture2D", "loaded": False},
        ]}
        found = gvx.read_load(LOG, results)
        checks = [(f["check"], f["node"]) for f in found]
        self.assertIn(("load_missing_reference", "/Game/Blueprints/BP_Door"), checks)
        self.assertEqual(checks.count(("load_missing_reference", "/Game/Blueprints/BP_Door")), 1, "the same line twice is one finding")
        self.assertIn("BP_Base", [f for f in found if f["node"] == "/Game/Blueprints/BP_Door"][0]["text"])
        self.assertIn(("load_error", "/Game/Materials/MI_Crate"), checks)
        self.assertTrue(any(f["check"] == "load_missing_reference" and "M_Base" in f["text"] for f in found), "from the registry, not the log")
        self.assertIn(("load_empty_mesh", "/Game/Maps/L_Yard"), checks)
        self.assertIn(("load_broken_asset", "/Game/Broken"), checks)
        self.assertNotIn("/Game/Blueprints/BP_Lamp", [f["node"] for f in found], "a harmless warning isn't a finding")
        self.assertFalse(any("after the end" in f["text"] for f in found))


class ReadTests(unittest.TestCase):
    def test_report(self):
        d = tempfile.mkdtemp()
        try:
            path = os.path.join(d, "index.json")
            with open(path, "w", encoding="utf-8-sig") as fh:
                json.dump({"tests": [
                    {"fullTestPath": "Project.A.Passes", "state": "Success", "entries": []},
                    {"fullTestPath": "Project.A.Fails", "state": "Fail", "entries": [{"event": {"type": "Error", "message": "Expected 2, was 3"}}]},
                    {"fullTestPath": "Project.A.Later", "state": "NotRun", "entries": []},
                ]}, fh)
            res = gvx.read_tests(path, "Project.")
            self.assertEqual(res["count"], 3)
            self.assertEqual([f["check"] for f in res["findings"]], ["test_failed", "test_skipped"])
            self.assertIn("Expected 2, was 3", res["findings"][0]["text"])
        finally:
            shutil.rmtree(d)


class Finding(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        with open(os.path.join(self.dir, "Game.uproject"), "w") as fh:
            json.dump({"FileVersion": 3, "EngineAssociation": "5.9", "Plugins": [{"Name": "PythonScriptPlugin", "Enabled": False}]}, fh)
        os.makedirs(os.path.join(self.dir, "Content", "Maps"))

    def tearDown(self):
        shutil.rmtree(self.dir)

    def test_project_found_from_below(self):
        argv = []
        cwd = os.getcwd()
        try:
            os.chdir(os.path.join(self.dir, "Content", "Maps"))
            self.assertEqual(os.path.realpath(gvx.find_project(argv)), os.path.realpath(self.dir))
        finally:
            os.chdir(cwd)

    def test_no_plugin_is_not_run(self):
        self.assertEqual(gvx.cmd_load("unreal-that-must-not-start", self.dir, [], 5), 2)

    def test_install_enables_the_plugins(self):
        self.assertEqual(gvx.cmd_install(self.dir), 0)
        project = json.load(open(os.path.join(self.dir, "Game.uproject"), encoding="utf-8"))
        enabled = {p["Name"] for p in project["Plugins"] if p["Enabled"]}
        self.assertEqual(enabled, {"PythonScriptPlugin", "EditorScriptingUtilities", "GameDevVerify"})
        self.assertTrue(os.path.isfile(os.path.join(self.dir, "Plugins", "GameDevVerify", "Content", "Python", "gv_run.py")))
        self.assertTrue(os.path.isfile(os.path.join(self.dir, "tools", "core", "report.py")))
        self.assertEqual(gvx.plugin_dir(self.dir), os.path.join(self.dir, "Plugins", "GameDevVerify"))

    def test_explain(self):
        self.assertIn("C++", gvx.explain(1, "The following modules are missing or built with a different engine version"))
        self.assertIsNone(gvx.explain(0, "all fine"))


OWN_NAMES = ("types", "categories", "bodies", "models", "bus_for", "change")  # keys under these are the person's own names


def keys(value, prefix=""):
    """Every key path in a config: checks.reach.from. Lists are walked through as one; a name under OWN_NAMES is *."""
    out = set()
    if isinstance(value, dict):
        own = prefix.rstrip(".").rsplit(".", 1)[-1] in OWN_NAMES
        for k, v in value.items():
            k = "*" if own else k
            out.add(prefix + k)
            out |= keys(v, prefix + k + ".")
    elif isinstance(value, list):
        for v in value:
            out |= keys(v, prefix)
    return out


class Presets(unittest.TestCase):
    def test_init_writes_each_config_once(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(gvx.main(["--project", d, "init", "nope"]), 2)
            self.assertEqual(gvx.main(["--project", d, "init", "action-3d"]), 0)
            written = sorted(os.listdir(os.path.join(d, "verify")))
            self.assertIn("level.json", written)
            with open(os.path.join(d, "verify", "level.json"), "w") as fh:
                fh.write("{}")
            self.assertEqual(gvx.main(["--project", d, "init", "topdown-3d"]), 0)
            self.assertEqual(open(os.path.join(d, "verify", "level.json")).read(), "{}", "init overwrote a config")

    def test_preset_keys_are_ones_the_checks_read(self):
        """Every key a preset writes is in the working example's config for that check (or is _todo), so a
        filled-in preset is a config the check understands. Names under types/categories/bodies/models are
        the person's own."""
        folder = os.path.join(ROOT, "unreal", "presets")
        example = os.path.join(ROOT, "unreal", "Example", "verify")
        for preset in os.listdir(folder):
            for name, config in json.load(open(os.path.join(folder, preset), encoding="utf-8"))["configs"].items():
                known = keys(json.load(open(os.path.join(example, name + ".json"), encoding="utf-8"))) | {"_todo"}
                for k in sorted(keys(config) - known):
                    self.fail("%s: %s.json sets %s, which the example's config doesn't" % (preset, name, k))

class CoreChecks(unittest.TestCase):
    def test_a11y_and_l10n_run_without_the_editor(self):
        root = tempfile.mkdtemp()
        try:
            open(os.path.join(root, "Game.uproject"), "w").close()
            os.makedirs(os.path.join(root, "verify"))
            with open(os.path.join(root, "verify", "a11y.json"), "w") as fh:
                json.dump({"colors": [{"name": "keys", "colors": ["#d03030", "#30a030"], "min_delta": 15}]}, fh)
            gvu = importlib.import_module("gv-unity")
            for tool in (gvx, gvu):
                rc = tool.main(["--project", root, "a11y", "verify/a11y.json"])
                self.assertEqual(rc, 1, "red and green can't be told apart: %s" % tool.TOOL_NAME)
                self.assertTrue(os.path.exists(os.path.join(root, "reports", "gv", "a11y.json")))
                self.assertEqual(tool.main(["--project", root, "l10n"]), 2, "no translations: not run")
        finally:
            shutil.rmtree(root, ignore_errors=True)



class Reasons(unittest.TestCase):
    def test_a_message_box_and_an_unbuilt_module_are_the_reason(self):
        text = "[0]Message dialog closed, result: Ok, title: Message, text: The game module 'Robo' could not be found. Please ensure that this module exists and that it is compiled.\n"
        self.assertIn("C++ modules aren't built", gvx.explain(1, text))
        other = "[0]Message dialog closed, result: Ok, title: Message, text: Something else went wrong.\n"
        self.assertEqual(gvx.explain(1, other), "Unreal stopped: Something else went wrong.")
        self.assertIsNone(gvx.explain(1, "LogInit: nothing to see"))

    def test_editor_target_only_for_cpp_projects(self):
        root = tempfile.mkdtemp()
        try:
            self.assertIsNone(gvx.editor_target(root), "Blueprint-only: nothing to build")
            os.makedirs(os.path.join(root, "Source"))
            open(os.path.join(root, "Source", "RoboEditor.Target.cs"), "w").close()
            open(os.path.join(root, "Source", "Robo.Target.cs"), "w").close()
            self.assertEqual(gvx.editor_target(root), "RoboEditor")
        finally:
            shutil.rmtree(root, ignore_errors=True)

if __name__ == "__main__":
    unittest.main()
