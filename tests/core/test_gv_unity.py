"""bin/gv-unity.py without Unity: test results, compile errors, reasons a run stopped, finding the editor."""
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..", "..")
sys.path.insert(0, os.path.join(ROOT, "bin"))
import importlib  # noqa: E402

gvu = importlib.import_module("gv-unity")

NUNIT = """<?xml version="1.0" encoding="utf-8"?>
<test-run total="3" passed="1" failed="1" skipped="1">
  <test-suite type="Assembly" name="ExampleTests.dll">
    <test-case fullname="ExampleTests.Passes" result="Passed"/>
    <test-case fullname="ExampleTests.Fails" result="Failed"><failure><message><![CDATA[  a fan that turns backwards
  Expected: greater than 0]]></message></failure></test-case>
    <test-case fullname="ExampleTests.Later" result="Skipped"/>
  </test-suite>
</test-run>
"""


class GvUnity(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.dir)

    def test_nunit_results_become_a_report(self):
        path = os.path.join(self.dir, "r.xml")
        open(path, "w", encoding="utf-8").write(NUNIT)
        res = gvu.read_nunit(path, "EditMode")
        self.assertEqual(res["count"], 3)
        self.assertEqual([f["check"] for f in res["findings"]], ["test_failed", "test_skipped"])
        self.assertEqual(res["findings"][0]["text"], "ExampleTests.Fails: a fan that turns backwards")
        self.assertIn("1 passed, 1 failed", res["lines"][0])

    def test_compile_errors_and_reasons(self):
        log = ("Assets\\Scripts\\Broken.cs(1,31): error CS0029: Cannot implicitly convert type 'string' to 'int'\n" * 3
               + "Aborting batchmode due to failure:\n")
        self.assertEqual(gvu.compile_errors(log), [("Assets\\Scripts\\Broken.cs(1,31)", "CS0029", "Cannot implicitly convert type 'string' to 'int'")],
                         "Unity logs each error several times: once each")
        self.assertIn("don't compile", gvu.explain(1, log))
        self.assertIn("close it", gvu.explain(1, "It looks like another Unity instance is running with this project open."))
        self.assertIsNone(gvu.explain(0, "all fine"))
        self.assertEqual(gvu.explain(2, "GV|   can't read verify/level.json: Could not find file\nGV| LEVEL NOT RUN\n"),
                         "can't read verify/level.json: Could not find file", "the check's own reason, not \"Unity stopped\"")

    def test_project_and_editor_version(self):
        os.makedirs(os.path.join(self.dir, "ProjectSettings"))
        open(os.path.join(self.dir, "ProjectSettings", "ProjectVersion.txt"), "w").write("m_EditorVersion: 6000.7.0f1\nm_EditorVersionWithRevision: x\n")
        os.makedirs(os.path.join(self.dir, "Assets", "Deep"))
        old = os.getcwd()
        try:
            os.chdir(os.path.join(self.dir, "Assets", "Deep"))
            project, rest = gvu.find_project(["load"])
        finally:
            os.chdir(old)
        self.assertEqual(os.path.realpath(project), os.path.realpath(self.dir))
        self.assertEqual(rest, ["load"])
        self.assertEqual(gvu.editor_version(self.dir), "6000.7.0f1")

    def test_no_test_framework_is_not_run(self):
        os.makedirs(os.path.join(self.dir, "Packages"))
        open(os.path.join(self.dir, "Packages", "manifest.json"), "w").write('{"dependencies": {}}')
        self.assertEqual(gvu.cmd_test("unity-that-must-not-start", self.dir, [], 5), 2)



class ProjectSettingsStayClean(unittest.TestCase):
    def test_no_navmesh_agent_types_are_registered(self):
        """NavMesh.CreateSettings() adds an agent type to the project's NavMeshAreas.asset on every run."""
        package = os.path.join(ROOT, "unity", "Packages", "com.gamedevverify.unity")
        for base, _, files in os.walk(package):
            for name in (f for f in files if f.endswith(".cs")):
                with open(os.path.join(base, name), encoding="utf-8") as fh:
                    code = "\n".join(line.split("//")[0] for line in fh)
                self.assertNotIn("NavMesh.CreateSettings(", code, name)
        with open(os.path.join(ROOT, "unity", "Example", "ProjectSettings", "NavMeshAreas.asset"), encoding="utf-8") as fh:
            self.assertEqual(fh.read().count("agentTypeID:"), 1)


class Warm(unittest.TestCase):
    def test_a_ready_file_from_an_editor_that_quit_is_no_warm_editor(self):
        project = tempfile.mkdtemp()
        try:
            self.assertIsNone(gvu.warm_pid(project))  # none started
            os.makedirs(gvu.serve_dir(project))
            with open(os.path.join(gvu.serve_dir(project), "ready"), "w") as fh:
                fh.write("999999")  # no such process
            self.assertIsNone(gvu.warm_pid(project))
            with open(os.path.join(gvu.serve_dir(project), "ready"), "w") as fh:
                fh.write(str(os.getpid()))  # a process that runs
            self.assertEqual(gvu.warm_pid(project), os.getpid())
        finally:
            shutil.rmtree(project)


class UnityPresets(unittest.TestCase):
    def test_every_preset_key_is_read_by_a_check(self):
        """A key a preset writes ("min_font_px": ...) is one some Unity check reads, so setup never fills in a
        number nothing looks at."""
        import glob
        import json
        root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
        # Code only: the doc comments name keys too.
        source = "".join(line for f in glob.glob(os.path.join(root, "unity", "Packages", "**", "*.cs"), recursive=True)
                         for line in open(f, encoding="utf-8") if not line.strip().startswith("//"))
        # shots and audio finish in the core (core/shots.py, core/audio.py).
        source += "".join(open(f, encoding="utf-8").read() for f in glob.glob(os.path.join(root, "core", "*.py")))

        def keys(v):
            if isinstance(v, dict):
                for k, x in v.items():
                    yield k
                    yield from keys(x)
            elif isinstance(v, list):
                for x in v:
                    yield from keys(x)

        for path in glob.glob(os.path.join(root, "unity", "presets", "*.json")):
            preset = json.load(open(path, encoding="utf-8"))
            self.assertIn("description", preset)
            for check, config in preset["configs"].items():
                self.assertTrue('["%s"] = ' % check in source or 'Register("%s"' % check in source,
                                "%s: no Unity check called %s" % (os.path.basename(path), check))
                for key in set(keys(config)) - {"_todo"}:
                    # Map and type names the user picks (body sizes, categories, asset types) aren't keys a check reads.
                    if key in ("player", "character", "prop", "ui", "music", "sfx", "spawn", "door", "goal") or ":" in key or "REPLACE" in key:
                        continue
                    self.assertTrue('"%s"' % key in source, "%s: %s.%s is read by no Unity check" % (os.path.basename(path), check, key))


if __name__ == "__main__":
    unittest.main()
