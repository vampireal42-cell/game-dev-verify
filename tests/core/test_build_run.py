"""core/build_run.py: what a measured build run turns into, with a planted case for each finding."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "core"))
import build_run  # noqa: E402

ERRORS = r"^\s*(SCRIPT ERROR|ERROR):"


def ran(**kw):
    base = {"exit": 0, "seconds": 25.0, "first_frame": 2.0, "memory": [(t / 2.0, 500.0) for t in range(50)],
            "text": "", "hung": False, "log": "out.log"}
    base.update(kw)
    return base


def codes(res):
    return sorted((f["level"], f["check"]) for f in res["findings"])


class Analyze(unittest.TestCase):
    def frames(self, ms=5.0, n=2000):
        return {"frames_ms": [ms] * n}

    def test_a_healthy_build_passes_and_says_what_it_measured(self):
        res = build_run.analyze({}, ran(), self.frames(), ERRORS, "game.exe")
        self.assertEqual(codes(res), [])
        text = "\n".join(res["lines"])
        self.assertIn("startup: 2.00 s", text)
        self.assertIn("5.0 ms median", text)
        self.assertIn("memory: 500 MB", text)

    def test_a_build_that_quits_early_crashed(self):
        res = build_run.analyze({}, ran(exit=3221225477, seconds=1.2, first_frame=None), {}, ERRORS, "game.exe")
        self.assertEqual(codes(res), [("fail", "build_crash")])

    def test_a_build_that_never_finishes_hung(self):
        res = build_run.analyze({}, ran(hung=True), {}, ERRORS, "game.exe")
        self.assertIn(("fail", "build_hung"), codes(res))

    def test_slow_start_frames_over_budget_and_hitches(self):
        frames = [20.0] * 1000 + [80.0] * 5
        res = build_run.analyze({"startup_s": 5}, ran(first_frame=9.0), {"frames_ms": frames}, ERRORS, "game.exe")
        self.assertEqual(codes(res), [("fail", "build_frame_time"), ("fail", "build_slow_start"), ("warn", "build_hitch")])

    def test_memory_over_budget_and_growing(self):
        memory = [(t / 2.0, 400.0 + t * 4) for t in range(60)]  # 400 MB climbing to about 640
        res = build_run.analyze({"memory_mb": 600}, ran(memory=memory), self.frames(), ERRORS, "game.exe")
        self.assertEqual(codes(res), [("fail", "build_memory"), ("warn", "build_memory_growth")])

    def test_error_lines_count_but_the_machines_own_dont(self):
        text = "ERROR: WASAPI: init_output_device error.\nSCRIPT ERROR: Invalid call. Nonexistent function 'foo'\nok\n"
        res = build_run.analyze({}, ran(text=text), self.frames(), ERRORS, "game.exe")
        self.assertEqual(codes(res), [("fail", "build_error")])
        self.assertIn("foo", res["findings"][0]["text"])

    def test_ignore_errors_leaves_out_lines_the_config_names(self):
        text = "ERROR: a known third-party complaint\n"
        res = build_run.analyze({"ignore_errors": ["third-party"]}, ran(text=text), self.frames(), ERRORS, "game.exe")
        self.assertEqual(codes(res), [])

    def test_no_presses_is_said(self):
        res = build_run.analyze({}, ran(), dict(self.frames(), presses=0), ERRORS, "game.exe")
        self.assertIn("no random presses", "\n".join(res["lines"]))

    def test_percentiles(self):
        self.assertEqual(build_run.percentile(list(range(1, 101)), 50), 51)
        self.assertEqual(build_run.percentile([3.0], 95), 3.0)
        self.assertEqual(build_run.percentile([], 95), 0.0)


if __name__ == "__main__":
    unittest.main()
