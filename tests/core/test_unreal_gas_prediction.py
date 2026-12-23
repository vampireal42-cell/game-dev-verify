"""Prediction evidence and timing rules without an installed editor."""
import importlib
import os
from pathlib import Path
import sys
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
os.environ.setdefault("GV_CORE", str(ROOT / "core"))  # the shared rules, without asking the engine where the project is
MANA = "attribute:Stats.Mana"


def sample(host, client):
    return {"host": {MANA: host}, "client": {MANA: client}}


class Prediction(unittest.TestCase):
    def setUp(self):
        for path in (ROOT / "unreal/Plugins/GameDevVerify/Content/Python", ROOT / "bin"):
            sys.path.insert(0, str(path))
            self.addCleanup(sys.path.remove, str(path))
        modules = mock.patch.dict(sys.modules, {"unreal": mock.Mock()})
        modules.start()
        self.addCleanup(modules.stop)
        from gv_unreal import gas_prediction
        self.gas = gas_prediction
        self.step = {"name": "blast", "ability": "/Game/GA.GA_C", "outcome": "accept", "predict": {MANA: -10}}
        self.cfg = {"scene": "/Map", "steps": [self.step]}
        self.initial = dict(client_key=5, server_key=0, server_commits=0, caught_up=False, rejected=False)
        self.confirmed = dict(self.initial, server_key=5, server_commits=1, caught_up=True)

    def test_registered_for_fixed_step_and_requires_editor_helper(self):
        from gv_unreal import dispatch
        cli = importlib.import_module("gv-unreal")
        for group in (dispatch.ALL, dispatch.EDITOR, dispatch.FIXED_STEP, cli.COMMANDS, cli.FIXED_STEP_CHECKS):
            self.assertIn("gas_prediction", group)
        with mock.patch.object(cli, "plugin_dir", return_value="."), mock.patch.object(
                cli, "build_editor_plugin", side_effect=OSError("missing SDK")) as build, mock.patch.object(
                cli, "run_unreal") as launch, mock.patch.object(cli.os, "makedirs"):
            self.assertEqual(cli.cmd_check("editor", ".", "gas_prediction", ["config.json"], 10), 2)
            build.assert_called_once_with("editor", ".", 10, "GAS", "GVAbilities")
            launch.assert_not_called()

    def test_rejects_vacuous_or_ambiguous_contracts(self):
        self.gas.validate(self.cfg)
        for changes in ({"outcome": "maybe"}, {"predict": {}}, {"predict": {MANA: 0}},
                        {"predict": {MANA: False}}, {"predict": {"attribute:Mana": -1}},
                        {"predict": {"tag:Buff": float("nan")}}, {"settle": {"other": 0}},
                        {"outcome": "reject", "settle": {MANA: -1}}, {"tolerance": 20}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.gas.validate(dict(self.cfg, steps=[dict(self.step, **changes)]))
        for changes in ({"frames": 2, "stable_frames": 3}, {"network": {"loss": 1.5}},
                        {"steps": [self.step, self.step]}, {"steps": []}):
            with self.assertRaises(ValueError):
                self.gas.validate(dict(self.cfg, **changes))

    def test_local_change_must_precede_the_server(self):
        problem = self.gas.prediction_problem
        before = sample(100, 100)
        self.assertFalse(problem(self.step, before, sample(100, 90), self.initial))
        for observed in (sample(100, 100), sample(90, 90), sample(100, None), sample(100, 80)):
            self.assertTrue(problem(self.step, before, observed, self.initial))
        for change in ({"client_key": 0}, {"server_commits": 1}, {"rejected": True}, {"caught_up": True}):
            self.assertTrue(problem(self.step, before, sample(100, 90), dict(self.initial, **change)))

    def test_confirmation_requires_exactly_one_matching_commit_and_catch_up(self):
        problem = self.gas.decision_problem
        self.assertFalse(problem(self.step, self.confirmed))
        for change in ({"server_commits": 0}, {"server_commits": 2}, {"server_key": 4},
                       {"caught_up": False}, {"rejected": True}):
            self.assertTrue(problem(self.step, dict(self.confirmed, **change)))

    def test_only_explicit_rejection_without_commit_counts(self):
        deny = dict(self.step, outcome="reject")
        problem = self.gas.decision_problem
        self.assertTrue(problem(deny, self.initial))
        self.assertTrue(problem(deny, dict(self.initial, caught_up=True)))
        self.assertTrue(problem(deny, dict(self.confirmed, rejected=True)))
        # Unreal can also signal catch-up for a rejected key.
        self.assertFalse(problem(deny, dict(self.initial, rejected=True, caught_up=True)))

    def test_corrected_cost_and_rollback_on_both_peers(self):
        issue = self.gas.settlement_problem
        before = sample(100, 100)
        discount = dict(self.step, settle={MANA: -6})
        self.assertFalse(issue(discount, before, sample(94, 94)))
        for observed in (sample(94, 90), sample(90, 90), sample(80, 80), sample(94, None)):
            self.assertTrue(issue(discount, before, observed))
        denied = dict(self.step, outcome="reject")
        self.assertFalse(issue(denied, before, before))
        for observed in (sample(90, 100), sample(100, 90), sample(90, 90)):
            self.assertTrue(issue(denied, before, observed))

    def test_first_disagreement_in_final_window_is_retained(self):
        session = self.gas.Prediction(dict(self.cfg, frames=4, stable_frames=2))
        session.step, session.pid = self.step, "13"
        session.pawns = mock.Mock(return_value={"host": "H", "client": "C"})
        session.lib.find_system.side_effect = lambda pawn: pawn
        session.sample = mock.Mock(side_effect=[sample(100, 100), sample(100, 90), sample(90, 80), sample(90, 90)])
        session.events = mock.Mock(side_effect=[self.initial, self.initial] + [self.confirmed] * 3)
        session.end = mock.Mock()
        session.cls = "ability"
        session.begin({"host": "H", "client": "C"})
        for frame in range(4):
            session.advance({}, frame)
        session.end.assert_called_once_with(None)
        record, = session.records
        self.assertEqual(record["failure"], "reconciliation")
        self.assertEqual(record["frame"], 3)
        self.assertEqual(record["event_frames"], {"server_commits": 2, "caught_up": 2})
        self.assertEqual(record["observed"]["client"][MANA], 80)

    def test_initial_replication_must_converge_before_cast(self):
        session = self.gas.Prediction(self.cfg)
        session.step = self.step
        for baseline in (sample(100, None), sample(100, 20)):
            session.sample = mock.Mock(return_value=baseline)
            session.begin({"host": "H", "client": "C"})
        self.gas.unreal.GVPredictionTrace.start_cast.assert_not_called()

    def test_disconnect_cannot_be_a_rejection(self):
        session = self.gas.Prediction(self.cfg)
        with self.assertRaisesRegex(ValueError, "disconnected"):
            session.pawns({"host": "world"})


if __name__ == "__main__":
    unittest.main()
