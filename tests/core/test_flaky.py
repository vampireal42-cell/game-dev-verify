"""core/flaky.py: the same rules as Godot's GVFlaky, on Unity's and Unreal's test history."""
import os
import shutil
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "core"))
import flaky  # noqa: E402


def rows(*runs):
    """runs: [(commit, {test: outcome})]"""
    out = []
    for i, (commit, outcomes) in enumerate(runs):
        for test, outcome in outcomes.items():
            out.append({"run": "r%d" % i, "commit": commit, "test": test, "outcome": outcome, "detail": "boom" if outcome == "fail" else ""})
    return out


class Classify(unittest.TestCase):
    def kinds(self, rep):
        return {t["test"]: t["kind"] for t in rep["tests"]}

    def test_stable_needs_three_runs(self):
        self.assertEqual(flaky.classify(rows(("a", {"T": "pass"})))["verdict"], "NOT ASSESSED")
        rep = flaky.classify(rows(*[("a", {"T": "pass"})] * 3))
        self.assertEqual((rep["verdict"], self.kinds(rep)), ("STABLE", {"T": "stable"}))

    def test_a_pass_on_retry_is_proven_flaky(self):
        rep = flaky.classify(rows(("a", {"T": "pass"}), ("a", {"T": "pass-on-retry"}), ("a", {"T": "pass"})))
        self.assertEqual((rep["verdict"], self.kinds(rep)), ("FLAKY", {"T": "proven flaky"}))

    def test_pass_and_fail_on_one_clean_commit_is_flaky_but_not_on_a_dirty_one(self):
        self.assertEqual(self.kinds(flaky.classify(rows(("a", {"T": "fail"}), ("a", {"T": "pass"}), ("a", {"T": "pass"})))), {"T": "proven flaky"})
        rep = flaky.classify(rows(("a+dirty", {"T": "fail"}), ("a+dirty", {"T": "pass"}), ("b", {"T": "pass"})))
        self.assertEqual(self.kinds(rep), {"T": "fixed or flaky"})

    def test_failing_and_fixed(self):
        rep = flaky.classify(rows(("a", {"T": "pass", "U": "fail"}), ("b", {"T": "fail", "U": "fail"}), ("c", {"T": "pass", "U": "fail"})))
        self.assertEqual(self.kinds(rep), {"T": "fixed or flaky", "U": "failing"})
        self.assertEqual(rep["verdict"], "FAILING")
        self.assertIn("from commit c on", [t for t in rep["tests"] if t["test"] == "T"][0]["why"])

    def test_history_file_round_trip(self):
        folder = tempfile.mkdtemp()
        try:
            path = os.path.join(folder, "h", "results.tsv")
            flaky.append(path, "r1", "abc", [{"test": "T", "outcome": "fail", "detail": "a\tb\nc"}])
            self.assertEqual(flaky.read(path), [{"run": "r1", "commit": "abc", "test": "T", "outcome": "fail", "detail": "a b c"}])
        finally:
            shutil.rmtree(folder)


if __name__ == "__main__":
    unittest.main()
