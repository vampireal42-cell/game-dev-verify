"""The dashboard reads the report format and history and writes one page (standard library only)."""
import json, os, shutil, sys, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "core"))
import dashboard  # noqa: E402


class DashboardTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.dir)

    def write(self, name, data, md=""):
        with open(os.path.join(self.dir, name + ".json"), "w") as fh:
            json.dump(data, fh)
        with open(os.path.join(self.dir, name + ".md"), "w") as fh:
            fh.write(md)

    def test_status_per_report(self):
        self.write("level", {"count": 3, "findings": [{"check": "door_clearance", "level": "fail", "fixer": "level", "text": "Door A <too> narrow"}]},
                   "# level\nLooked at 3 area(s).\n")
        self.write("ui", {"count": 2, "findings": [{"check": "text_cut", "level": "warn", "fixer": "ui", "text": "Title cut"}]})
        self.write("audio", {"count": 0, "findings": []})
        self.write("tiles", {"count": 4, "findings": []})
        self.write("old_tool", {"areas": {"a": {"findings": [{"check": "x", "level": "fail", "text": "nested"}]}}})
        out, reports = dashboard.build(self.dir, "demo")
        status = {r["name"]: r["status"] for r in reports}
        self.assertEqual(status, {"level": "fail", "ui": "warn", "audio": "notrun", "tiles": "pass", "old_tool": "fail"})
        page = open(out, encoding="utf-8").read()
        self.assertIn("Door A &lt;too&gt; narrow", page, "finding text is escaped")
        self.assertIn("Looked at 3 area(s).", page)
        self.assertIn("2 failed", page)

    def test_history_brief_and_images(self):
        with open(os.path.join(self.dir, "history.jsonl"), "w") as fh:
            for code in (0, 1, 0):
                fh.write(json.dumps({"time": "t", "command": "level", "args": "a", "exit": code}) + "\n")
            fh.write("not json\n")
        self.write("brief", {"count": 2, "findings": [], "lines": [{"grade": "built", "text": "Doors fit", "why": ""},
                                                                    {"grade": "broken", "text": "Jump reaches", "why": "jump_gap: 0.3 m short"}]})
        os.makedirs(os.path.join(self.dir, "sheets"))
        open(os.path.join(self.dir, "sheets", "brief_view.png"), "wb").close()
        out, _ = dashboard.build(self.dir, "demo")
        page = open(out, encoding="utf-8").read()
        self.assertEqual(page.count('<i class="pass"'), 2)
        self.assertEqual(page.count('<i class="fail"'), 1)
        self.assertIn("jump_gap: 0.3 m short", page)
        self.assertIn('src="sheets/brief_view.png"', page)

    def test_trend_lines(self):
        self.write("level", {"count": 3, "findings": []})
        with open(os.path.join(self.dir, "trend.jsonl"), "w") as fh:
            for fails in (4, 2, 0):
                fh.write(json.dumps({"time": "t", "report": "level", "count": 3, "fails": fails, "warns": 1}) + "\n")
        out, _ = dashboard.build(self.dir, "demo")
        page = open(out, encoding="utf-8").read()
        self.assertIn('aria-label="3 runs; now 0 fails, 1 warnings"', page)
        self.assertEqual(dashboard.sparkline([{"fails": 1}]), "", "one run draws no line")

    def test_empty_folder(self):
        out, reports = dashboard.build(self.dir, "demo")
        self.assertEqual(reports, [])
        self.assertIn("No reports yet", open(out, encoding="utf-8").read())


if __name__ == "__main__":
    unittest.main(verbosity=1)
