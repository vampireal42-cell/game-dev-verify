"""bin/nightly.py: the report says what changed since the last one."""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "bin"))
import nightly  # noqa: E402


class Changes(unittest.TestCase):
    def test_against_the_newest_earlier_report(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(nightly.last_results(folder, "2026-12-24"), ("", {}))
            for day, verdict in (("2026-12-20", "passed"), ("2026-12-22", "FAILED"), ("2026-12-24", "skipped")):
                with open(os.path.join(folder, day + ".md"), "w", encoding="utf-8") as fh:
                    fh.write("# Nightly\n\n| Step | Result | Time |\n|---|---|---|\n| core tests | passed | 9 s |\n"
                             "| unreal: planted bugs | %s | 500 s |\n" % verdict)
            day, before = nightly.last_results(folder, "2026-12-24")
        self.assertEqual((day, before), ("2026-12-22", {"core tests": "passed", "unreal: planted bugs": "FAILED"}))
        self.assertEqual(nightly.changes(before, {"core tests": "passed", "unreal: planted bugs": "passed", "new": "FAILED"}),
                         ["- unreal: planted bugs: passed, was FAILED"])


if __name__ == "__main__":
    unittest.main()
