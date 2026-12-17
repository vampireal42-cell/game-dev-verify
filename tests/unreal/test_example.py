"""Runs the gv-unreal checks on unreal/Example and checks that each planted bug is still found.
Needs Unreal (skipped without it): python tests/unreal/test_example.py. About a minute."""
import importlib
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..", "..")
EXAMPLE = os.path.join(ROOT, "unreal", "Example")
sys.path.insert(0, os.path.join(ROOT, "bin"))
gvx = importlib.import_module("gv-unreal")
UNREAL, _ = gvx.find_unreal(EXAMPLE)


@unittest.skipUnless(UNREAL, "no Unreal editor found")
class UnrealExample(unittest.TestCase):
    def run_check(self, *args):
        rc = gvx.main(["--project", EXAMPLE] + list(args))
        data = json.load(open(os.path.join(EXAMPLE, "reports", "gv", args[0] + ".json"), encoding="utf-8"))
        return rc, data["findings"]

    def test_load_finds_each_planted_bug(self):
        rc, found = self.run_check("load")
        self.assertEqual(rc, 1)
        for check, text in [("load_missing_reference", "BP_Base"), ("load_missing_class", "BP_Door"),
                            ("load_missing_reference", "M_Base"), ("load_missing_reference", "SM_Rock"), ("load_empty_mesh", "L_Yard")]:
            self.assertTrue(any(f["check"] == check and text in f["text"] for f in found), "no %s about %s in %s" % (check, text, [f["text"] for f in found]))
        for clean in ("BP_Lamp", "L_Clean", "M_Fine", "SM_Crate"):
            self.assertEqual([f["text"] for f in found if clean in f["node"]], [], "%s should be clean" % clean)

    def test_project_tests_run(self):
        rc, found = self.run_check("test")
        self.assertEqual(rc, 0, found)


if __name__ == "__main__":
    unittest.main()
