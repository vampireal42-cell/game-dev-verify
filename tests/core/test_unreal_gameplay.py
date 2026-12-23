"""Gameplay in CI. Drive the real scenario runner and sample rules with a small stand-in for PIE."""
import importlib
import os
from pathlib import Path
import sys
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
os.environ.setdefault("GV_CORE", str(ROOT / "core"))  # the shared rules, without asking the engine where the project is
PLUGIN = ROOT / "unreal/Plugins/GameDevVerify/Content/Python"
EXAMPLE = ROOT / "unreal/Example"


class Gameplay(unittest.TestCase):
    def setUp(self):
        for path in (PLUGIN, ROOT / "core", ROOT / "bin"):
            sys.path.insert(0, str(path))
            self.addCleanup(sys.path.remove, str(path))
        self.ue = mock.Mock()
        self.ue.InputAction = type("InputAction", (), {})
        self.ue.load_asset.return_value = self.ue.InputAction()
        self.ue.GameplayStatics.apply_damage.side_effect = lambda target, amount, *args: amount
        self.patch(mock.patch.dict(sys.modules, {"unreal": self.ue}))
        from gv_unreal import gameplay
        self.game = gameplay
        global play_rules
        import play_rules
        self.patch(mock.patch.object(gameplay.common, "project", return_value=str(EXAMPLE)))
        self.patch(mock.patch.object(gameplay.common, "core", side_effect=importlib.import_module))
        self.finish = self.patch(mock.patch.object(gameplay.common, "finish"))
        self.patch(mock.patch.object(gameplay.common, "done"))

    def patch(self, patcher):
        self.addCleanup(patcher.stop)
        return patcher.start()

    def test_command_and_editor_use_the_same_fixed_step(self):
        from gv_unreal import dispatch
        cli = importlib.import_module("gv-unreal")
        for group in (dispatch.ALL, dispatch.EDITOR, dispatch.FIXED_STEP, cli.COMMANDS, cli.EDITOR_CHECKS, cli.FIXED_STEP_CHECKS):
            self.assertIn("gameplay", group)

    def test_five_mechanics_and_five_planted_failures(self):
        game = self.game
        props = {}
        self.patch(mock.patch.object(game.save, "write", side_effect=lambda w, key, v: props.update({key: v})))
        self.patch(mock.patch.object(game.save, "read", side_effect=lambda w, key: props[key]))
        self.patch(mock.patch.object(game.save, "find", return_value=object()))
        self.patch(mock.patch.object(game.play, "watch", side_effect=lambda w, spec: props.get(spec["actor"] + ":" + spec["property"])))
        with mock.patch.object(game.play.Player, "start", autospec=True) as start:
            game.run(["--config", "verify/gameplay.json"])
        player = start.call_args.args[0]
        for run in player.queue:
            props.clear()
            props["Chest_1:Opened"] = False
            for run.frame in range(run.frames):
                if not run.on_frame(run, "world", "input"):
                    break
        player.done(player.queue)
        result = self.finish.call_args.args[1]
        rows = result["data"]["assertions"]
        self.assertEqual(result["count"], 23)
        self.assertEqual({a["kind"] for a in rows if a["passed"]}, set(play_rules.KINDS))
        self.assertTrue(all(a["passed"] for a in rows if a["run"] == "clear the room"))
        self.assertCountEqual([f["check"] for f in result["findings"]], ["gameplay_" + k for k in play_rules.KINDS])
        burst = next(a for a in rows if a["step"] == "burst fire")
        self.assertEqual((burst["before"], burst["actual"], burst["value"]), (3, 2, -2))
        self.assertEqual(next(a["actual"] for a in rows if a["step"] == "first pickup"), 1)

    def test_missing_values_and_incorrect_types_cannot_satisfy_assertions(self):
        matches = self.game.matches
        self.assertFalse(matches(None, {"op": "!=", "value": 0}))
        self.assertFalse(matches(1, {"value": True}))
        self.assertFalse(matches(3, {"op": "delta", "value": 0}, None))
        self.assertFalse(matches("0", {"op": "<=", "value": 0}))
        self.assertTrue(matches(69.9999, {"op": "delta", "value": -30, "tolerance": 0.001}, 100))
        self.assertTrue(matches(["key"], {"op": "has", "value": "key"}))
        self.assertFalse(matches([], {"op": "has", "value": "key"}))

    def test_press_and_release_are_scheduled_once_before_sampling(self):
        step = {"name": "hit", "kind": "combat", "input": "/Game/Fire", "hold_frames": 3, "wait_frames": 2,
                "expect": [{"key": "Enemy:Health", "op": "delta", "value": -10}]}
        s = self.game.Scenario({"scene": "/Game/A", "steps": [step]})
        with mock.patch.object(self.game.play, "watch", side_effect=[100, 90]) as read:
            for s.play.frame in range(5):
                self.assertTrue(s.frame(s.play, None, "input"))
            self.assertEqual(read.call_count, 1)
            s.play.frame = 5
            self.assertFalse(s.frame(s.play, None, "input"))
        self.assertEqual([(e["frame"], e["value"]) for e in s.play.events], [(1, 1), (4, 0)])
        self.assertTrue(s.records[0]["passed"])

    def test_partial_run_never_passes(self):
        step = {"name": "open", "kind": "interaction", "call": "Door:Open",
                "expect": [{"key": "Door:Opened", "value": True}]}
        for error, code in ((None, "gameplay_timeout"), ("missing actor", "gameplay_error")):
            s = self.game.Scenario({"scene": "/Game/A", "steps": [step, dict(step, name="second")]})
            with mock.patch.object(self.game.save, "call") as call, mock.patch.object(self.game.play, "watch", return_value=True):
                s.frame(s.play, "world", None)
                s.play.frame += 1
                s.frame(s.play, "world", None)
                call.assert_called_once_with("world", "Door:Open")
            s.play.failed = error
            s.finish()
            self.assertEqual(len(s.records), 1)
            self.assertEqual(s.found[0]["check"], code)
            self.assertIn("second", s.found[0]["text"])

    def test_invalid_or_empty_config_writes_zero_count_without_starting_play(self):
        step = {"name": "use", "kind": "inventory", "call": "Player:Use", "expect": [{"key": "Player:Keys", "value": 1}]}
        for cfg in ({}, {"runs": []}, {"scene": "A", "steps": []},
                    {"scene": "A", "steps": [step, dict(step, expect=[])]},
                    {"scene": "A", "steps": [dict(step, input="/Game/Use")]},
                    {"scene": "A", "steps": [dict(step, expect=[{"key": "Player:Keys", "op": "typo", "value": 1}])]}):
            with self.subTest(cfg=cfg), mock.patch.object(self.game.common, "config", return_value=cfg), \
                    mock.patch.object(self.game.play.Player, "start") as start:
                self.game.run([])
                start.assert_not_called()
                result = self.finish.call_args.args[1]
                self.assertEqual(result["count"], 0)
                self.assertEqual(result["findings"][0]["check"], "gameplay_config")


if __name__ == "__main__":
    unittest.main()
