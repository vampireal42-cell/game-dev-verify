"""core/findings.py and core/postrun.py: known findings and trends for any engine's report."""
import json
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "core"))
import findings as F  # noqa: E402
import postrun  # noqa: E402


def f(check, node, text, level="fail"):
    return {"check": check, "node": node, "text": text, "level": level, "fixer": "level"}


class Findings(unittest.TestCase):
    def setUp(self):
        self.project = tempfile.mkdtemp()
        self.folder = os.path.join(self.project, "reports", "gv")
        os.makedirs(self.folder)

    def tearDown(self):
        shutil.rmtree(self.project)

    def test_key_matches_godot(self):
        # tests/test_known.gd asserts the same string.
        self.assertEqual(F.known_key(f("door_clearance", "Door_A", "the player stops 0.2 m into the doorway, -3,5 deep")),
                         "door_clearance|Door_A|the player stops # m into the doorway, # deep")

    def test_known_becomes_note_new_still_fails(self):
        F.save_known(self.project, "tiles", [f("gap", "A", "0.2 m gap")])
        later = [f("gap", "A", "0.3 m gap"), f("gap", "B", "0.2 m gap")]
        self.assertEqual(F.apply_known(self.project, "tiles", later), 1)
        self.assertEqual([x["level"] for x in later], ["note", "fail"])

    def run_post(self, report, rc, args):
        path = os.path.join(self.folder, "tiles.json")
        with open(path, "w") as fh:
            json.dump(report, fh)
        with open(os.path.join(self.folder, ".last"), "w") as fh:
            fh.write(path)
        return postrun.main([self.project, str(rc)] + args)

    def test_postrun_accept_then_new_passes(self):
        report = {"count": 3, "findings": [f("gap", "A", "0.2 m gap"), f("loose", "B", "a warning", "warn")]}
        self.assertEqual(self.run_post(report, 1, ["--accept-known"]), 1, "accepting doesn't pass this run")
        self.assertEqual(self.run_post(report, 1, ["--new"]), 0)
        report["findings"].append(f("gap", "C", "1.0 m gap"))
        self.assertEqual(self.run_post(report, 1, ["--new"]), 1, "a new place fails")
        trend = open(os.path.join(self.folder, "trend.jsonl")).read().splitlines()
        self.assertEqual(len(trend), 3)
        self.assertEqual(json.loads(trend[1])["fails"], 0)

    def test_fail_on_warn_and_not_run(self):
        F.save_known(self.project, "tiles", [f("gap", "A", "0.2 m gap")])
        report = {"count": 3, "fail_on": "warn", "findings": [f("gap", "A", "0.2 m gap"), f("loose", "B", "w", "warn")]}
        self.assertEqual(self.run_post(report, 1, ["--new"]), 1, "the warning still fails with fail_on warn")
        self.assertEqual(self.run_post({"count": 0, "findings": []}, 2, ["--new"]), 2)

    def test_nested_and_handled(self):
        report = {"count": 2, "known_handled": True, "areas": [{"name": "yard", "findings": [f("gap", "A", "x")]}]}
        self.assertEqual(self.run_post(report, 1, ["--new"]), 1, "the level audit regrades itself")
        line = json.loads(open(os.path.join(self.folder, "trend.jsonl")).read())
        self.assertEqual(line["fails"], 1, "nested findings are counted")

    def test_no_marker_keeps_code(self):
        self.assertEqual(postrun.main([self.project, "1"]), 1)


if __name__ == "__main__":
    unittest.main()
