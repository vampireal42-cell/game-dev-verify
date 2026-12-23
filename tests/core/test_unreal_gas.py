"""GAS config, sampling and action boundaries without an engine install."""
import importlib
import os
from pathlib import Path
import sys
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
os.environ.setdefault("GV_CORE", str(ROOT / "core"))  # the shared rules, without asking the engine where the project is


class Abilities(unittest.TestCase):
    def setUp(self):
        for path in (ROOT / "unreal/Plugins/GameDevVerify/Content/Python", ROOT / "bin"):
            sys.path.insert(0, str(path))
            self.addCleanup(sys.path.remove, str(path))
        modules = mock.patch.dict(sys.modules, {"unreal": mock.Mock()})
        modules.start()
        self.addCleanup(modules.stop)
        from gv_unreal import gas
        self.gas = gas
        self.step = {"name": "cast", "activate": True, "expect": [{"key": "activated", "value": False}]}
        self.cfg = {"scene": "/Map", "ability": "/Game/GA.GA_C", "steps": [self.step]}
        self.s = gas.Scenario(self.cfg)
        self.s.system = mock.Mock(return_value="asc")
        self.lib = self.s.lib

    def test_registered_fixed_step(self):
        from gv_unreal import dispatch
        cli = importlib.import_module("gv-unreal")
        for group in (dispatch.ALL, dispatch.EDITOR, dispatch.FIXED_STEP, cli.COMMANDS, cli.FIXED_STEP_CHECKS):
            self.assertIn("gas", group)

    def test_invalid_steps(self):
        for bad in (dict(self.step, activate=False), dict(self.step, do="setup"),
                    dict(self.step, wait_frames=0), dict(self.step, expect=[{"key": "activated", "value": 0}]),
                    dict(self.step, expect=[{"key": "attribute:Mana", "value": 0}]),
                    dict(self.step, expect=[{"key": "unknown", "value": False}]),
                    {"name": "stale", "expect": self.step["expect"]}):
            with self.assertRaises(ValueError):
                self.gas.validate(bad, "adapter.py")

    def test_missing_grant_cannot_pass_as_blocked_activation(self):
        self.lib.has_ability.return_value = False
        with self.assertRaisesRegex(ValueError, "ungranted"):
            self.s.begin(self.s.play, "world", None, self.step)
        self.lib.try_activate.assert_not_called()

    def test_missing_evidence_is_not_zero(self):
        self.s.cls = "ability"
        self.lib.has_ability.return_value = False
        self.lib.count_tag.return_value = -1
        self.lib.read_attribute.return_value = None
        self.lib.effect_stacks.return_value = -1
        keys = ["active", "cooldown", "attribute:Stats.Mana", "tag:Missing", "stacks:/Script/Test.Effect"]
        self.assertEqual(self.s.sample("world", keys), dict.fromkeys(keys))

    def test_cost_measured_once_across_delayed_observation(self):
        self.lib.has_ability.return_value = True
        self.lib.try_activate.return_value = True
        self.lib.read_attribute.side_effect = [20, 10]
        self.step.update(wait_frames=3, expect=[{"key": "attribute:Stats.Mana", "op": "delta", "value": -10},
                                                {"key": "activated", "value": True}])
        for frame in range(4):
            self.s.play.frame = frame
            self.assertEqual(self.s.frame(self.s.play, "world", None), frame < 3)
        self.lib.try_activate.assert_called_once()
        self.assertEqual(self.lib.read_attribute.call_count, 2)
        self.assertTrue(all(row["passed"] for row in self.s.records))

    def test_missing_component_is_an_error(self):
        del self.s.system
        self.lib.find_system.return_value = None
        with self.assertRaisesRegex(ValueError, "Ability System Component"):
            self.s.system("world")


if __name__ == "__main__":
    unittest.main()
