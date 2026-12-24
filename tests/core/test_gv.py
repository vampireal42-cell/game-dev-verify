"""bin/gv.py: commands become the right Godot calls; a broken tool script or a hang stops the run."""
import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "bin"))
import gv  # noqa: E402


class Calls(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.orig = gv.Runner.godot
        gv.Runner.godot = lambda runner, args, windowed=False, quiet=False: self.calls.append((args, windowed)) or 0
        self.project = tempfile.mkdtemp()

    def tearDown(self):
        gv.Runner.godot = self.orig
        shutil.rmtree(self.project)

    def run_gv(self, *argv):
        return gv.main(["--project", self.project] + list(argv))

    def test_a_soak_isnt_stopped_before_it_can_finish(self):
        saved = os.environ.pop("GV_TIMEOUT", None)  # a nightly run sets one; this is about the default
        self.addCleanup(lambda: saved is None or os.environ.__setitem__("GV_TIMEOUT", saved))
        os.makedirs(os.path.join(self.project, "verify"))
        with open(os.path.join(self.project, "verify", "soak.json"), "w", encoding="utf-8") as fh:
            json.dump({"seconds": 900, "warmup": 60}, fh)
        seen = []
        gv.Runner.godot = lambda runner, args, windowed=False, quiet=False: seen.append(runner.timeout) or 0
        self.run_gv("soak", "res://verify/soak.json")
        self.assertEqual(seen[-1], 900 + 60 + 120, "its length, its warmup and two minutes")
        self.run_gv("soak", "res://verify/soak.json", "--seconds", "30")
        self.assertEqual(seen[-1], 600, "a short soak keeps GV_TIMEOUT")

    def test_config_required_optional_and_none(self):
        self.assertEqual(self.run_gv("level", "res://verify/level.json", "--scene", "res://x.tscn"), 0)
        self.assertEqual(self.calls[-1][0], ["res://addons/game_dev_verify/level_audit/level_audit.tscn", "--", "--config",
                                             "res://verify/level.json", "--scene", "res://x.tscn"])
        self.assertEqual(self.run_gv("level"), 2, "a missing config is not run")
        self.run_gv("input", "--new")
        self.assertEqual(self.calls[-1][0][-1], "--new", "an optional config can be left out")
        self.run_gv("input", "res://i.json")
        self.assertEqual(self.calls[-1][0][-2:], ["--config", "res://i.json"])
        self.run_gv("changed")
        self.assertEqual(self.calls[-1][0][-2:], ["--changed", "HEAD"])

    def test_windowed_and_perf(self):
        self.run_gv("shots", "c.json")
        self.assertTrue(self.calls[-1][1])
        self.run_gv("replay", "c.json", "--record", "walk")
        self.assertTrue(self.calls[-1][1], "recording needs a window")
        self.run_gv("replay", "c.json")
        self.assertFalse(self.calls[-1][1])
        self.run_gv("replay", "c.json")
        self.assertEqual(self.calls[-1][0][:2], ["--fixed-fps", "60"], "a replay counts frames: as fast as it can")
        self.run_gv("replay", "c.json", "--record", "walk")
        self.assertNotIn("--fixed-fps", self.calls[-1][0], "a person plays a recording in real time")
        self.run_gv("monkey", "c.json")
        self.assertEqual(self.calls[-1][0][:3], ["--fixed-fps", "60", "res://addons/game_dev_verify/play/monkey.tscn"])
        self.run_gv("perf", "c.json")
        self.assertEqual(self.calls[-1][0][:2], ["--fixed-fps", "60"])

    def test_history_and_again(self):
        self.run_gv("tiles", "res://t.json")
        self.run_gv("level", "res://l.json")
        self.run_gv("again", "tiles", "--new")
        self.assertEqual(self.calls[-1][0][-3:], ["--config", "res://t.json", "--new"])
        runs = [json.loads(l) for l in open(os.path.join(self.project, "reports", "gv", "history.jsonl"))]
        self.assertEqual([r["command"] for r in runs], ["tiles", "level", "tiles"])
        self.assertEqual(self.run_gv("again", "nosuch"), 2)

    def test_all_plans_batch_and_separate(self):
        os.makedirs(os.path.join(self.project, "verify"))
        for name in ("ui", "physics", "level", "notacheck"):
            open(os.path.join(self.project, "verify", name + ".json"), "w").write("{}")
        self.run_gv("all", "--skip", "physics")
        batch_call = self.calls[0][0]
        self.assertEqual(batch_call[0], "res://addons/game_dev_verify/core/batch.tscn")
        plan = json.load(open(batch_call[batch_call.index("--plan") + 1]))
        self.assertEqual([p["command"] for p in plan], ["ui"], "physics skipped, level isn't a GVTool check")
        self.assertEqual(self.calls[1][0][0], "res://addons/game_dev_verify/level_audit/level_audit.tscn", "level runs on its own")
        self.assertEqual(len(self.calls), 2, "notacheck.json is ignored")

    def test_unknown_command(self):
        self.assertEqual(self.run_gv("nosuch"), 2)


FAKE = r'''
import sys, time
mode = sys.argv[sys.argv.index("--path") + 2]
if mode == "broken":
    print("SCRIPT ERROR: Parse Error: Expected parameter name.", flush=True)
    print("   at: GDScript::reload (res://addons/game_dev_verify/physics/physics_check.gd:300)", flush=True)
elif mode == "unicode":
    print("éè中文 " * 20000, flush=True)
    sys.exit(1)
time.sleep(60)
'''


class Runs(unittest.TestCase):
    """A fake Godot (a Python script) behind the real Runner."""

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        fake = os.path.join(self.dir, "fake_godot.py")
        with open(fake, "w", encoding="utf-8") as fh:
            fh.write(FAKE)
        self.runner = gv.Runner(self.dir)
        self.runner.exe = sys.executable
        self.fake = fake

    def tearDown(self):
        shutil.rmtree(self.dir)

    def go(self, mode, timeout=30):
        self.runner.timeout = timeout
        orig = self.runner.check_exe
        self.runner.check_exe = lambda: None
        # The Runner puts --headless --path PROJECT first; the fake reads its mode after the path.
        self.runner.exe = sys.executable
        args = [mode]
        real_popen = gv.subprocess.Popen
        def popen(cmd, **kw):
            return real_popen([sys.executable, self.fake] + cmd[1:], **kw)
        gv.subprocess.Popen = popen
        try:
            return self.runner.godot(args, quiet=True)
        finally:
            gv.subprocess.Popen = real_popen
            self.runner.check_exe = orig

    def test_broken_tool_script_stops_fast(self):
        import time
        start = time.time()
        self.assertEqual(self.go("broken"), 2)
        self.assertLess(time.time() - start, 10)

    def test_timeout(self):
        self.assertEqual(self.go("sleep", timeout=2), 124)

    def test_lots_of_unicode_output(self):
        self.assertEqual(self.go("unicode"), 1, "a big non-ASCII output is drained, not a hang")



class Install(unittest.TestCase):
    def test_the_build_probe_autoload_is_added_once(self):
        folder = tempfile.mkdtemp()
        try:
            for start in ('config_version=5\n', 'config_version=5\n\n[autoload]\n\nGame="*res://game.gd"\n'):
                path = os.path.join(folder, "project.godot")
                with open(path, "w", encoding="utf-8") as f:
                    f.write(start)
                self.assertTrue(gv.add_build_probe(path))
                self.assertFalse(gv.add_build_probe(path), "a second install adds nothing")
                text = open(path, encoding="utf-8").read()
                self.assertEqual(text.count("[autoload]"), 1)
                self.assertEqual(text.count("GVBuildProbe="), 1)
                self.assertEqual(text.count('Game="*res://game.gd"'), start.count("Game="))
        finally:
            shutil.rmtree(folder)

    def test_old_addon_folder_is_replaced(self):
        project = tempfile.mkdtemp()
        try:
            os.makedirs(os.path.join(project, "addons", "godot_verify"))
            with open(os.path.join(project, "project.godot"), "w", encoding="utf-8") as f:
                f.write('[editor_plugins]\nenabled=PackedStringArray("res://addons/godot_verify/plugin.cfg")\n')
            gv.cmd_install(project)
            self.assertFalse(os.path.exists(os.path.join(project, "addons", "godot_verify")))
            self.assertTrue(os.path.isfile(os.path.join(project, "addons", "game_dev_verify", "plugin.cfg")))
            with open(os.path.join(project, "project.godot"), encoding="utf-8") as f:
                self.assertIn("res://addons/game_dev_verify/plugin.cfg", f.read())
        finally:
            shutil.rmtree(project)


class Annotations(unittest.TestCase):
    def said(self, on):
        with mock.patch.dict(os.environ, {"GITHUB_ACTIONS": on}), contextlib.redirect_stdout(io.StringIO()) as out:
            gv.annotate("Core: test_x", "FAIL: a\n100% wrong")
        return out.getvalue()

    def test_a_failure_is_one_line_on_the_runs_page(self):
        self.assertEqual(self.said("true"), "::error title=Core: test_x::FAIL: a%0A100%25 wrong\n")
        self.assertEqual(self.said(""), "")


if __name__ == "__main__":
    unittest.main()
