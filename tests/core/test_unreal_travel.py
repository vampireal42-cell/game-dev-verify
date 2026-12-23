"""Frame-by-frame route tests without an installed editor."""
import importlib
import os
from pathlib import Path
import sys
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
os.environ.setdefault("GV_CORE", str(ROOT / "core"))  # the shared rules, without asking the engine where the project is


class Travel(unittest.TestCase):
    def setUp(self):
        for path in (ROOT / "unreal/Plugins/GameDevVerify/Content/Python", ROOT / "bin"):
            sys.path.insert(0, str(path))
            self.addCleanup(sys.path.remove, str(path))
        modules = mock.patch.dict(sys.modules, {"unreal": mock.Mock()})
        modules.start()
        self.addCleanup(modules.stop)
        from gv_unreal import travel
        self.t = travel
        self.gs = travel.unreal.GameplayStatics
        self.pawn = self.gs.get_player_pawn.return_value
        self.pawn.get_controller.return_value = self.gs.get_player_controller.return_value
        self.pawn.get_class.return_value.get_path_name.return_value = "/Hero"
        self.pawn.get_actor_location.return_value = mock.Mock(x=0, y=0, z=100)
        self.step = {"name": "next", "to": "/Game/B", "stable_frames": 2, "frames": 4}
        self.cfg = {"scene": "/Game/A", "steps": [self.step]}
        self.route = travel.Travel(self.cfg)
        self.world = mock.Mock()
        self.world.get_path_name.return_value = "/Game/UEDPIE_2_A.A"

    def tick(self, name):
        self.world.get_path_name.return_value = "/Game/UEDPIE_2_%s.%s" % (name, name)
        self.route.play.frame += 1
        return self.route.frame(self.route.play, self.world, None)

    def test_registered_fixed_step(self):
        from gv_unreal import dispatch
        cli = importlib.import_module("gv-unreal")
        for group in (dispatch.ALL, dispatch.EDITOR, dispatch.FIXED_STEP, cli.COMMANDS, cli.FIXED_STEP_CHECKS):
            self.assertIn("travel", group)

    def test_checks_full_path_and_ignores_only_pie_prefix(self):
        self.world.get_path_name.return_value = "/Game/Other/UEDPIE_12_B.B"
        self.assertEqual(self.t.map_path(self.world), "/Game/Other/B")
        self.world.get_path_name.return_value = "/Game/UEDPIE_Level.UEDPIE_Level"
        self.assertEqual(self.t.map_path(self.world), "/Game/UEDPIE_Level")

    def test_rejects_false_baselines_and_unchecked_changes(self):
        for step in (dict(self.step, to="/Game/A"), dict(self.step, frames=1),
                     dict(self.step, preserve=["Game:Gold"]), dict(self.step, call="MissingMember")):
            with self.assertRaises(ValueError):
                self.t.validate(dict(self.cfg, steps=[step]))
        cfg = dict(self.cfg, change={"Game:Gold": 5})
        with self.assertRaises(ValueError):
            self.t.validate(cfg)
        self.step["preserve"] = ["Game:Gold"]
        with mock.patch.object(self.t.save, "read", return_value=5), mock.patch.object(self.t.save, "write"):
            with self.assertRaisesRegex(ValueError, "baseline"):
                self.t.Travel(cfg).prepare(self.world)

    def test_requires_consecutive_possession(self):
        self.assertTrue(self.tick("A"))
        self.assertTrue(self.tick("B"))
        self.pawn.is_locally_controlled.return_value = False
        self.assertTrue(self.tick("B"))
        self.pawn.is_locally_controlled.return_value = True
        self.assertTrue(self.tick("B"))
        self.assertFalse(self.tick("B"))
        self.assertTrue(self.route.records[0]["passed"])
        self.gs.open_level.assert_called_once()

    def test_wrong_map_times_out_after_one_game_trigger(self):
        self.step["call"] = "Portal:Enter"
        with mock.patch.object(self.t.save, "call") as call:
            self.tick("A")
            for _ in range(3):
                self.assertTrue(self.tick("C"))
            self.assertFalse(self.tick("C"))
            call.assert_called_once_with(self.world, "Portal:Enter")
            self.gs.open_level.assert_not_called()
        self.assertEqual(self.route.found[0]["check"], "travel_destination")

    def test_session_replacement_and_wrong_pawn_fail(self):
        self.tick("A")
        self.world.get_path_name.return_value = "/Game/B.B"
        self.assertIn("pawn", self.route.observe(self.world, dict(self.step, pawn_class="/Other")))
        self.gs.get_game_instance.return_value = "new game"
        self.assertIn("session", self.route.observe(self.world, self.step))

    def test_preserved_progress_is_checked_against_readback(self):
        self.step["preserve"] = ["Game:Gold"]
        self.route = self.t.Travel(dict(self.cfg, change={"Game:Gold": 250}))
        with mock.patch.object(self.t.save, "write"), mock.patch.object(
                self.t.save, "read", side_effect=[100, 250, 100, 250, 250]):
            self.tick("A")
            self.assertTrue(self.tick("B"))
            self.assertTrue(self.tick("B"))
            self.assertFalse(self.tick("B"))
        self.assertEqual(self.route.changed, {"Game:Gold": 250})
        self.assertFalse(self.route.found)


if __name__ == "__main__":
    unittest.main()
