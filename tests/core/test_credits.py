"""core/credits.py: the credits table every engine's assets check reads."""
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "core"))
import credits  # noqa: E402


class Credits(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        with open(os.path.join(self.dir, "CREDITS.md"), "w", encoding="utf-8") as fh:
            fh.write("# Credits\n\n| File | Author | AI tool |\n|---|---|---|\n| crate.obj | me | none |\n| `rock.png` | me |  |\n| tree.fbx | me | SomeTool |\n\nAfter.\n")

    def tearDown(self):
        shutil.rmtree(self.dir)

    def test_rows(self):
        found, tools = credits.check(self.dir, {}, [("SM_Crate", ["SM_Crate", "crate.obj"]), ("T_Rock", ["T_Rock", "rock.png"]),
                                                    ("SM_Tree", ["tree.fbx"]), ("SM_Lost", ["SM_Lost", "lost.obj"])])
        self.assertEqual(sorted((f["check"], f["node"]) for f in found), [("credits_ai_blank", "T_Rock"), ("credits_missing", "SM_Lost")])
        self.assertEqual(tools, {"none": 1, "SomeTool": 1})

    def test_no_file(self):
        found, _ = credits.check(self.dir, {"file": "NOPE.md"}, [("A", ["a"])])
        self.assertEqual([f["check"] for f in found], ["credits_missing"])


if __name__ == "__main__":
    unittest.main()
