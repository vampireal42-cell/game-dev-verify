"""Use the Unreal plugin's real decision logic on CI machines without the editor."""
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

PLUGIN = Path(__file__).resolve().parents[2] / "unreal/Plugins/GameDevVerify/Content/Python"


class Coverage(unittest.TestCase):
    def setUp(self):
        sys.path.insert(0, str(PLUGIN))
        self.addCleanup(sys.path.remove, str(PLUGIN))
        self.ue = mock.Mock()
        modules = mock.patch.dict(sys.modules, {"unreal": self.ue})
        modules.start()
        self.addCleanup(modules.stop)
        from gv_unreal import level, play
        self.level, self.play = level, play

    def test_selectors_overlap_and_effect_finishes_on_deadline(self):
        goal = mock.Mock()
        goal.get_actor_label.return_value = "Goal_A"
        goal.get_actor_location.return_value = SimpleNamespace(x=0, y=0, z=0)
        self.ue.GameplayStatics.get_player_pawn.return_value = goal
        self.ue.GameplayStatics.get_all_actors_of_class.return_value = [goal]
        cfg = {"goals": ["Goal_", "Goal_A", "Goal_B"], "timeout_seconds": 1, "effect_seconds": 1,
               "effects": {"Goal_A": [{"actor": "Lamp", "property": "hidden"}]}}
        run, state, _ = self.play.bot_run(cfg)
        with mock.patch.object(self.play, "watch", side_effect=[False, True]):
            run.frame = 0
            self.assertTrue(run.on_frame(run, None, None))
            run.frame = 60
            self.assertFalse(run.on_frame(run, None, None))
        self.assertEqual([(label, result) for label, result, _ in state["results"]],
                         [("Goal_B", "missing"), ("Goal_A", "reached"), ("Goal_A", "effects")])

    def test_timeout_keeps_the_pending_effect_and_remaining_goals(self):
        run, state, _ = self.play.bot_run({"timeout_seconds": 1})
        other = mock.Mock()
        other.get_actor_label.return_value = "Goal_B"
        state["goals"] = [mock.Mock(), other]
        state["pending"] = ("Goal_A", [{"actor": "Lamp", "property": "hidden"}], [False], 90)
        run.frame = run.frames - 1
        self.assertFalse(run.on_frame(run, None, None))
        self.assertEqual([(label, result) for label, result, _ in state["results"]],
                         [("Goal_A", "effect_timeout"), ("Goal_B", "timeout")])

    def test_only_enabled_checks_require_markers(self):
        cfg = {"markers": {"spawn": "Spawn_", "goal": "Goal_", "door": "Door_"},
               "checks": {"budget": {"lights": 5}}}
        with mock.patch.object(self.level.common, "config", return_value=cfg), \
                mock.patch.object(self.level, "actors", return_value=[]):
            check = self.level.Level([])
            check.measure()
            self.assertEqual(check.count, 1)
            self.assertEqual(check.found, [])
            cfg["checks"].update(reach={"from": "spawn", "to": ["goal"]}, stuck={"markers": ["door"]})
            check = self.level.Level([])
            check.measure()
            self.assertEqual({f["node"] for f in check.found if f["check"] == "level_missing_marker"},
                             {"spawn", "goal", "door"})


if __name__ == "__main__":
    unittest.main()
