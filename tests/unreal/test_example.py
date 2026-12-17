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

    def expect(self, args, wanted, clean=()):
        rc, found = self.run_check(*args)
        self.assertEqual(rc, 1, "%s should fail on its example" % args[0])
        for check, text in wanted:
            self.assertTrue(any(f["check"] == check and text in f["text"] for f in found), "%s: no %s about %s in %s" % (args[0], check, text, [f["text"] for f in found]))
        for name in clean:
            self.assertEqual([f["text"] for f in found if f["level"] != "note" and name in f.get("node", "")], [], "%s should be clean" % name)

    def test_input(self):
        self.expect(["input"], [("input_unbound", "IA_Dash"), ("input_shared", "SpaceBar"), ("input_no_gamepad", "IA_Interact"), ("input_no_remap", "")],
                    clean=["IA_Move"])

    def test_assets(self):
        self.expect(["assets", "verify/assets.json"], [("model_pivot", "barrel"), ("model_size", "made in metres"), ("model_upright", "fence_pole"),
                                                       ("texture_pixel_art", "hero"), ("texture_grid", "hero"), ("texture_size", "ground"),
                                                       ("credits_missing", "barrel"), ("credits_ai_blank", "crate")],
                    clean=["/bark"])

    def test_level(self):
        self.expect(["level", "verify/level.json"], [("reach", "Goal_Vault"), ("door_clearance", "medium"), ("stuck", "Goal_Buried"), ("budget", "shadow lights")],
                    clean=["Goal_Field"])
        rc, found = self.run_check("level", "verify/level.json")
        self.assertFalse(any(f["check"] == "door_clearance" and "small (" in f["text"] for f in found), "the small body fits through the gate")

    def test_audio(self):
        self.expect(["audio", "verify/audio.json"], [("peak", "click"), ("loudness", "hum"), ("audio_bus", "click"), ("audio_unused", "old_jingle"),
                                                     ("audio_heard_everywhere", "Hum_Generator"), ("audio_range", "Door_Creak")],
                    clean=["Fountain", "door_open"])

    def test_anim(self):
        self.expect(["anim", "verify/anim.json"], [("anim_loop_snap", "heroWave"), ("anim_wrong_skeleton", "heroJump")])
        rc, found = self.run_check("anim", "verify/anim.json")
        self.assertEqual([f["text"] for f in found if f["level"] != "note" and ("heroIdle" in f["text"] or "heroWalk" in f["text"])], [], "Idle and Walk loop cleanly")

    def test_ui(self):
        self.expect(["ui", "verify/ui.json"], [("text_cut", "Options and accessibility"), ("font_size", "Press A"), ("contrast", "v0.1"),
                                               ("offscreen", "Btn_Credits"), ("focus_unreachable", "Btn_Secret"), ("focus_start", "")],
                    clean=["Btn_Play", "Btn_Quit", "Title"])

    def test_save(self):
        self.expect(["save", "verify/save.json"], [("save_lost_value", "Game:Health"), ("save_lost_value", "Chest_1:Opened")])
        rc, found = self.run_check("save", "verify/save.json")
        self.assertFalse(any("Gold" in f["text"] or "Chest_2" in f["text"] for f in found), "Gold and Chest_2 round-trip")

    def test_monkey(self):
        self.expect(["monkey", "verify/monkey.json"], [("monkey_error", "Accessed None")])
        self.assertTrue(os.path.isfile(os.path.join(EXAMPLE, "reports", "gv", "monkey", "L_Play_seed1.json")), "each run is saved as a replay")

    def test_determinism(self):
        self.expect(["determinism", "verify/determinism.json"], [("determinism_split", "Leaf")])

    def test_replay(self):
        self.expect(["replay", "verify/replay.json"], [("replay_diverged", "walk.json")])

    def test_bot(self):
        self.expect(["bot", "verify/bot.json"], [("bot_stuck", "Goal_B_Pen")], clean=["Goal_A_Corner"])

    def test_physics(self):
        self.expect(["physics", "verify/physics.json"], [("physics_fell", "Crate_OnLid"), ("physics_explosion", "Crate_Stack"), ("physics_tunnel", "Wall_Thin")],
                    clean=["Crate_Resting", "Wall_Thick"])

    def test_shots(self):
        self.expect(["shots", "verify/shots.json"], [("shot_changed", "yard")])
        self.assertTrue(os.path.isfile(os.path.join(EXAMPLE, "reports", "gv", "shots", "yard_compare.png")), "a compare sheet for the changed shot")

    def test_project_tests_run(self):
        rc, found = self.run_check("test")
        self.assertEqual(rc, 0, found)


if __name__ == "__main__":
    unittest.main()
