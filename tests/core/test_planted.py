"""core/planted.py: what counts as a missed planted bug and what as a false alarm."""
import json
import os
import shutil
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "core"))
import planted  # noqa: E402


def row(rc, fails=None, warns=None):
    return {"run": "level verify/level.json", "exit": rc, "fails": fails or {}, "warns": warns if warns is not None else {}}


class Compare(unittest.TestCase):
    def test_the_same_findings_match(self):
        self.assertEqual(planted.compare(row(1, {"reach": 2}), row(1, {"reach": 2})), [])

    def test_a_planted_bug_not_found_is_missed(self):
        problems = planted.compare(row(1, {"reach": 2, "stuck": 1}), row(1, {"reach": 1, "stuck": 1}))
        self.assertEqual(len(problems), 1)
        self.assertIn("missed 1 fail reach", problems[0])

    def test_a_finding_nobody_planted_is_a_false_alarm(self):
        problems = planted.compare(row(1, {"reach": 1}), row(1, {"reach": 1}, {"floating": 3}))
        self.assertEqual(len(problems), 1)
        self.assertIn("3 unexpected warn floating", problems[0])

    def test_a_different_exit_is_a_problem(self):
        self.assertIn("exit 2, expected 1", planted.compare(row(1, {"reach": 1}), row(2, {"reach": 1}))[0])

    def test_warns_null_leaves_machine_dependent_warnings_alone(self):
        expected = row(1, {"monkey_error": 1})
        expected["warns"] = None
        self.assertEqual(planted.compare(expected, row(1, {"monkey_error": 1}, {"perf_hitch": 4})), [])


class Reports(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.dir)

    def test_nested_findings_count_and_notes_dont(self):
        path = os.path.join(self.dir, "r.json")
        with open(path, "w", encoding="utf-8") as fh:
            json.dump({"count": 3, "findings": [{"level": "fail", "check": "reach", "text": "a"},
                                                {"level": "note", "check": "hint", "text": "b"}],
                       "areas": [{"findings": [{"level": "warn", "check": "budget", "text": "c"},
                                               {"level": "fail", "check": "reach", "text": "d"}]}]}, fh)
        self.assertEqual(planted.findings_of(path), {"fail": {"reach": 2}, "warn": {"budget": 1}})

    def test_the_last_report_is_the_one_the_marker_names(self):
        folder = os.path.join(self.dir, "reports", "gv")
        os.makedirs(folder)
        self.assertIsNone(planted.last_report(self.dir))
        report = os.path.join(folder, "level.json")
        with open(report, "w") as fh:
            fh.write("{}")
        with open(os.path.join(folder, ".last"), "w") as fh:
            fh.write(report)
        self.assertEqual(planted.last_report(self.dir), report)
        planted.clear_last(self.dir)
        self.assertIsNone(planted.last_report(self.dir))


if __name__ == "__main__":
    unittest.main()
