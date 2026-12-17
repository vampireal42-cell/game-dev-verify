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


if __name__ == "__main__":
    unittest.main()
