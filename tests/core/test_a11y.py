"""core/a11y.py: colour pairs under colour-blind vision, subtitles, views, the report."""
import json
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..", "..")
sys.path.insert(0, os.path.join(ROOT, "core"))
import a11y  # noqa: E402
import png  # noqa: E402


class A11y(unittest.TestCase):
    def test_red_green_fail_blue_orange_pass(self):
        self.assertEqual(len(a11y.check_colors("teams", ["#c83c32", "#3c9a3c"], 15)), 1)
        self.assertEqual(len(a11y.check_colors("markers", ["#1f5fbf", "#f0a020"], 15)), 0)
        self.assertIn("to everyone", a11y.check_colors("same", ["#808080", "#828282"], 15)[0]["text"])

    def test_greys_stay_grey(self):
        for kind in ("deuteranopia", "protanopia", "tritanopia"):
            self.assertLess(a11y.delta((0.5, 0.5, 0.5), a11y.simulate((0.5, 0.5, 0.5), kind)), 1.0, kind)

    def test_subtitles_srt_json_csv(self):
        subs = a11y.read_subtitles(os.path.join(ROOT, "examples", "a11y", "intro.srt"))
        self.assertEqual(len(subs), 4)
        self.assertAlmostEqual(subs[1]["start"], 3.6)
        got = sorted("%s#%s" % (f["check"], f["text"].split("#")[1].split(" ")[0]) for f in a11y.check_subtitles("intro", subs, {}))
        self.assertEqual(got, ["a11y_sub_fast#2", "a11y_sub_fast#4", "a11y_sub_long#2", "a11y_sub_long#4", "a11y_sub_overlap#3", "a11y_sub_short#2"])
        d = tempfile.mkdtemp()
        try:
            with open(os.path.join(d, "s.json"), "w") as fh:
                json.dump([{"start": "00:00:01,000", "end": 2.5, "text": "Hi"}], fh)
            with open(os.path.join(d, "s.csv"), "w") as fh:
                fh.write("start,end,text\n1.0,2.5,\"Hello, you\"\n")
            self.assertEqual(a11y.read_subtitles(os.path.join(d, "s.json"))[0]["start"], 1.0)
            self.assertEqual(a11y.read_subtitles(os.path.join(d, "s.csv"))[0]["text"], "Hello, you")
        finally:
            shutil.rmtree(d)

    def test_png_round_trip_and_views(self):
        d = tempfile.mkdtemp()
        try:
            rows = [bytearray(b"\xc8\x3c\x32\xff\x3c\x9a\x3c\xff") for _ in range(2)]
            png.write(os.path.join(d, "a.png"), 2, 2, rows)
            w, h, back = png.read(os.path.join(d, "a.png"))
            self.assertEqual((w, h, back), (2, 2, rows))
            a11y.views(os.path.join(d, "a.png"), os.path.join(d, "v.png"))
            self.assertEqual(png.read(os.path.join(d, "v.png"))[0], 4 * (2 + 8))
            w, h, _ = png.read(os.path.join(ROOT, "examples", "shots", "baselines", "menu.png"))
            self.assertGreater(w * h, 0, "reads a PNG Godot saved")
        finally:
            shutil.rmtree(d)

    def test_report_and_exit(self):
        d = tempfile.mkdtemp()
        try:
            with open(os.path.join(d, "c.json"), "w") as fh:
                json.dump({"colors": [{"name": "t", "colors": ["#c83c32", "#3c9a3c"]}]}, fh)
            self.assertEqual(a11y.main([d, "c.json"]), 1)
            report = json.load(open(os.path.join(d, "reports", "gv", "a11y.json")))
            self.assertEqual(report["count"], 2)
            self.assertTrue(os.path.exists(os.path.join(d, "reports", "gv", ".last")))
            with open(os.path.join(d, "e.json"), "w") as fh:
                json.dump({}, fh)
            self.assertEqual(a11y.main([d, "e.json"]), 2, "nothing checked is not a pass")
        finally:
            shutil.rmtree(d)


if __name__ == "__main__":
    unittest.main()
