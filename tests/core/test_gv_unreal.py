"""bin/gv-unreal.py without Unreal: reading the load log and the automation report, finding things, install."""
import importlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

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
            self.assertEqual(res["count"], 2, "only completed tests count")
            self.assertEqual([f["check"] for f in res["findings"]], ["test_failed", "test_skipped"])
            self.assertIn("Expected 2, was 3", res["findings"][0]["text"])
        finally:
            shutil.rmtree(d)

    def test_no_completed_automation_is_not_a_pass(self):
        with tempfile.TemporaryDirectory() as root:
            index = Path(root, "reports", "gv", "unreal_tests", "index.json")

            def editor(*args):
                index.write_text(json.dumps({"tests": [{"fullTestPath": "Project." + s, "state": s} for s in states]}))
                return 0, ""

            with mock.patch.object(gvx, "run_unreal", editor):
                for states in ([], ["NotRun", "Skipped"], ["InProcess"], ["Success", "Skipped"]):
                    with self.subTest(states=states):
                        expected = 0 if "Success" in states else 2
                        self.assertEqual(gvx.cmd_test("ue", root, [], 30), expected)
                        self.assertEqual(gvx.cmd_scenarios("ue", root, [], 30), expected)
                        if expected == 2:
                            self.assertFalse(Path(root, "Saved", "gv_history", "results.tsv").exists())
                self.assertEqual(gvx.cmd_scenarios("ue", root, ["--repeat", "0"], 30), 2)


class Changed(unittest.TestCase):
    def test_force_asks_unreal_build_tool_even_with_a_newer_dll(self):
        with tempfile.TemporaryDirectory() as root:
            project = Path(root)
            (project / "Game.uproject").write_text("{}")
            for name in ("Source/GameEditor.Target.cs", "Binaries/Win64/UnrealEditor-Game.dll",
                         "Engine/Build/BatchFiles/Build.bat"):
                path = project / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.touch()
            editor = (project / "Engine/Binaries/Win64/UnrealEditor-Cmd.exe").as_posix()
            with mock.patch.object(gvx.os, "name", "nt"), mock.patch.object(gvx.subprocess, "run") as run:
                run.return_value.returncode = 0
                self.assertEqual(gvx.build_modules(editor, root, 60), (True, ""))
                run.assert_not_called()
                ok, message = gvx.build_modules(editor, root, 60, force=True)
                self.assertTrue(ok, message)
                self.assertEqual(run.call_args.args[0][1:4], ["GameEditor", "Win64", "Development"])

    def test_cpp_change_requires_a_fresh_build_and_full_load(self):
        with tempfile.TemporaryDirectory() as root:
            def git(*args):
                subprocess.run(["git", "-C", root, *args], check=True, capture_output=True)

            git("init", "-q")
            Path(root, "Game.uproject").write_text("{}")
            Path(root, "Source").mkdir()
            source = Path(root, "Source", "Player.cpp")
            source.write_text("// original")
            git("add", ".")
            git("-c", "user.name=Test", "-c", "user.email=t@example.com", "commit", "-qm", "base")
            argv = ["--project", root, "changed"]
            self.assertEqual(gvx.main(argv), 0)
            source.write_text("// changed")
            self.assertEqual(gvx.main(argv), 2, "no editor target to build")
            Path(root, "Source", "GameEditor.Target.cs").touch()
            Path(root, "Content").mkdir()
            Path(root, "Content", "Map.umap").touch()
            with mock.patch.object(gvx, "find_unreal", return_value=("ue", "")), \
                    mock.patch.object(gvx, "build_modules", return_value=(False, "build failed")) as build, \
                    mock.patch.object(gvx, "cmd_load", return_value=1) as load:
                self.assertEqual(gvx.main(argv), 2)
                load.assert_not_called()
                build.return_value = (True, "")
                self.assertEqual(gvx.main(argv), 1)
                self.assertTrue(build.call_args.kwargs["force"])
                self.assertNotIn("--only-file", load.call_args.args[2])
                with mock.patch.object(gvx, "warm_pid", return_value=123), \
                        mock.patch.object(gvx, "cmd_stop") as stop, mock.patch.object(gvx, "cmd_warm") as warm:
                    self.assertEqual(gvx.main(argv), 1)
                    stop.assert_called_once()
                    warm.assert_called_once()
                source.write_text("// original")
                Path(root, "Source", "GameEditor.Target.cs").unlink()
                self.assertEqual(gvx.main(argv), 1)
                self.assertIn("--only-file", load.call_args.args[2])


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
        helper = Path(self.dir, "tools", "unreal-ai", "GameDevVerifyAI")
        self.assertTrue((helper / "GameDevVerifyAI.uplugin").is_file())
        self.assertTrue((helper / "Source/GameDevVerifyAI/Private/GVBehaviorTreeLibrary.cpp").is_file())
        network = Path(self.dir, "tools", "unreal-network", "GameDevVerifyNetwork")
        self.assertTrue((network / "Source/GameDevVerifyNetwork/Private/GVDedicatedLibrary.cpp").is_file())
        gas = Path(self.dir, "tools", "unreal-gas", "GameDevVerifyGAS")
        self.assertTrue((gas / "Source/GameDevVerifyGAS/Private/GVAbilityLibrary.cpp").is_file())
        self.assertTrue((gas / "Source/GameDevVerifyGAS/Private/GVPredictionTrace.cpp").is_file())
        self.assertTrue((gas / "Source/GameDevVerifyGAS/Private/GVBatchProbe.cpp").is_file())
        self.assertTrue(Path(self.dir, "tools/core/gas_batch.py").is_file())
        self.assertEqual(gvx.plugin_dir(self.dir), os.path.join(self.dir, "Plugins", "GameDevVerify"))

    def test_only_exact_runtime_checks_request_the_native_plugin(self):
        config = Path(self.dir, "ai.json")
        exact = {"behavior_tree": {"asset": "/Game/BT"}}
        for spec, needed in [({"trees": [{"asset": "/Game/BT"}]}, False),
                             ({"checks": {"behavior_tree": True}}, False),
                             ({"checks": exact}, True),
                             ({"checks": exact, "runs": [{"name": "guard"}]}, True),
                             ({"runs": [{"checks": {"pathfinding": True}}, {"checks": exact}]}, True)]:
            config.write_text(json.dumps(spec), encoding="utf-8")
            for args in (["ai.json"], ["--config", str(config)]):
                self.assertEqual(gvx.needs_tree_plugin(self.dir, args), needed)

    def test_unavailable_tree_plugin_does_not_run_a_weaker_check(self):
        with mock.patch.object(gvx, "plugin_dir", return_value=self.dir), mock.patch.object(
                gvx, "needs_tree_plugin", return_value=True), mock.patch.object(
                gvx, "build_tree_plugin", side_effect=OSError("missing SDK")), mock.patch.object(gvx, "run_unreal") as run:
            self.assertEqual(gvx.cmd_check("editor", self.dir, "ai", ["ai.json"], 10), 2)
            run.assert_not_called()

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
    def test_known_findings_and_history_on_shared_checks(self):
        with tempfile.TemporaryDirectory() as root:
            folder = Path(root, "verify")
            folder.mkdir()
            pair = {"name": "keys", "colors": ["#d03030", "#30a030"], "min_delta": 15}
            config = folder / "a11y.json"
            config.write_text(json.dumps({"colors": [pair]}))
            args = ["--project", root, "a11y", "verify/a11y.json"]
            self.assertEqual(gvx.main(args + ["--accept-known"]), 1)
            self.assertTrue((folder / "known/a11y.json").exists())
            self.assertEqual(gvx.main(args + ["--new"]), 0)
            config.write_text(json.dumps({"colors": [pair, dict(pair, name="teams")]}))
            self.assertEqual(gvx.main(args + ["--new"]), 1)
            history = Path(root, "reports/gv/history.jsonl").read_text().splitlines()
            self.assertEqual([json.loads(line)["exit"] for line in history], [1, 0, 1])
            baseline = folder / "known/a11y.json"
            previous = baseline.read_bytes()
            config.write_text("{}")
            self.assertEqual(gvx.main(args + ["--accept-known"]), 2)
            self.assertEqual(baseline.read_bytes(), previous, "an empty check must not erase the baseline")

    def test_export_applies_known_before_recording_history(self):
        with tempfile.TemporaryDirectory() as root:
            args = ["--project", root, "export"]
            self.assertEqual(gvx.main(args + ["--accept-known"]), 1, "no default map")
            self.assertEqual(gvx.main(args + ["--new"]), 0)
            self.assertEqual(gvx.gv.last_run(root)["exit"], 0)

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

class ExternalActors(unittest.TestCase):
    """Maps with One File Per Actor or World Partition save each placed actor in __ExternalActors__. On Stack'O'Bot
    these gave 1632 false load failures."""
    ACTOR = "/Game/__ExternalActors__/Maps/Town/00/4M/F12X4CDOGMXNY5TGVD75J"

    def test_actor_files_belong_to_their_map(self):
        self.assertEqual(gvx.owner_map(self.ACTOR), "/Game/Maps/Town")
        self.assertEqual(gvx.owner_map("/Game/__ExternalObjects__/Town/0/AB/X"), "/Game/Town")
        self.assertIsNone(gvx.owner_map("/Game/Maps/Town"))

    def test_an_actor_file_is_not_a_broken_asset_but_its_missing_mesh_is_found(self):
        item = {"package": self.ACTOR, "class": "StaticMeshActor", "external": True, "loaded": False, "missing": ["/Game/SM_Gone"]}
        found = gvx.read_load("", {"assets": [item]})
        self.assertEqual([f["check"] for f in found], ["load_missing_reference"])
        self.assertTrue(found[0]["text"].startswith("/Game/Maps/Town: the placed actor in the file F12X4CDOGMXNY5TGVD75J refers to /Game/SM_Gone"), found[0]["text"])

    def test_a_deleted_mesh_is_reported_once_by_the_actors_name(self):
        actor = {"package": self.ACTOR, "class": "StaticMeshActor", "external": True, "missing": ["/Game/SM_Gone"]}
        town = {"package": "/Game/Maps/Town", "class": "World", "loaded": True, "opened": True, "actors": 9, "actor_files": 9,
                "labels": {self.ACTOR: "Cable"}, "empty_meshes": ["Cable.StaticMeshComponent0", "Lamp.StaticMeshComponent0"]}
        for items in ([actor, town], [town, actor]):
            found = gvx.read_load("", {"assets": items})
            self.assertEqual(sorted(f["check"] for f in found), ["load_empty_mesh", "load_missing_reference"])
            self.assertTrue(any("the placed actor Cable refers to /Game/SM_Gone" in f["text"] for f in found))
            self.assertTrue(any("Lamp" in f["text"] for f in found), "a mesh nobody set is its own finding")
        town["empty_meshes"].append("Cable.Second")
        self.assertEqual(sum(f["check"] == "load_empty_mesh" for f in gvx.read_load("", {"assets": [actor, town]})), 3)

    def test_a_map_that_only_partly_loaded_says_so(self):
        town = {"package": "/Game/Maps/Town", "class": "World", "loaded": True, "opened": True, "actors": 40, "actor_files": 429}
        self.assertEqual([(f["check"], f["level"]) for f in gvx.read_load("", {"assets": [town]})], [("load_partial_map", "warn")])
        self.assertEqual(gvx.read_load("", {"assets": [dict(town, actors=429)]}), [])


class Sound(unittest.TestCase):
    def test_sound_is_rendered_offline_where_the_engine_can(self):
        with tempfile.TemporaryDirectory() as root:
            editor = os.path.join(root, "Engine", "Binaries", "Win64", "UnrealEditor-Cmd.exe")
            self.assertEqual(gvx.sound_flag(editor), "-nosound")
            os.makedirs(os.path.join(root, "Engine", "Build"))
            for minor, flag in ((8, "-nosound"), (9, "-DeterministicAudio"), (10, "-DeterministicAudio")):
                with open(os.path.join(root, "Engine", "Build", "Build.version"), "w", encoding="utf-8") as fh:
                    json.dump({"MajorVersion": 5, "MinorVersion": minor}, fh)
                self.assertEqual(gvx.sound_flag(editor), flag)


class BuildFailureReason(unittest.TestCase):
    """Real UnrealBuildTool endings (Stack'O'Bot, made for 5.5, on 5.9): the reason is the engine's, not just 'failed'."""

    def test_the_compiler_the_project_asks_for_is_missing(self):
        log = ("StackOBotEditor.Target.cs(10,25): warning CS0618: 'Unreal5_5' is obsolete\n"
               "Visual Studio 2022 x64 must be installed in order to build this target.\n\n"
               "Result: Failed (OtherCompilationError)\nTrace written to file Trace.uba with size 4.4kb\n")
        reason = gvx.build_failure(log)
        self.assertTrue(reason.startswith("Visual Studio 2022 x64 must be installed"), reason)
        self.assertIn("DefaultEngine.ini", reason)

    def test_old_target_settings(self):
        log = ("Warning: [Upgrade]\nWrote partial receipt to StackOBotEditor.target\n"
               "StackOBotEditor modifies the values of properties: [ X: Off != Error ]. This is not allowed\n"
               "Remove the modified setting\n\nResult: Failed (OtherCompilationError)\n")
        self.assertEqual(gvx.build_failure(log), "StackOBotEditor modifies the values of properties: [ X: Off != Error ]. "
                         "This is not allowed Remove the modified setting")

    def test_compile_errors_come_first_and_silence_is_silent(self):
        self.assertIn("error C2065", gvx.build_failure("a.cpp(3): error C2065: 'x': undeclared\n\nResult: Failed (X)\n"))
        self.assertEqual(gvx.build_failure("[1/4] Compile a.cpp\n"), "")


if __name__ == "__main__":
    unittest.main()
