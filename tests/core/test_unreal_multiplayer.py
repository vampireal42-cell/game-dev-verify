"""Exercise the actual multiplayer checks without launching Unreal. The example uses its net driver."""
import copy
import importlib
import os
from pathlib import Path
import sys
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
os.environ.setdefault("GV_CORE", str(ROOT / "core"))  # the shared rules, without asking the engine where the project is


class Multiplayer(unittest.TestCase):
    def setUp(self):
        for path in (ROOT / "unreal/Plugins/GameDevVerify/Content/Python", ROOT / "bin"):
            sys.path.insert(0, str(path))
            self.addCleanup(sys.path.remove, str(path))
        modules = mock.patch.dict(sys.modules, {"unreal": mock.Mock()})
        modules.start()
        self.addCleanup(modules.stop)
        from gv_unreal import multiplayer
        self.net = multiplayer
        self.ids = {"host": "40", "client1": "42", "client2": "41"}

    def test_registered_for_fixed_step_in_cli_and_toolset(self):
        from gv_unreal import dispatch
        cli = importlib.import_module("gv-unreal")
        for group in (dispatch.ALL, dispatch.EDITOR, dispatch.FIXED_STEP, cli.COMMANDS, cli.EDITOR_CHECKS, cli.FIXED_STEP_CHECKS):
            self.assertIn("multiplayer", group)

    def test_replication_needs_an_observable_change_on_every_peer(self):
        step = {"kind": "replication", "key": "score", "value": 10}
        old, new = dict.fromkeys(self.ids, 0), dict.fromkeys(self.ids, 10)
        self.assertFalse(self.net.problem(step, old, new, self.ids))
        self.assertIn("baseline", self.net.problem(step, new, new, self.ids))
        for peer in self.ids:
            self.assertIn(peer, self.net.problem(step, old, dict(new, **{peer: 0}), self.ids))
        del new["client1"]
        self.assertIn("missing", self.net.problem(step, old, new, self.ids))

    def test_server_and_proxies_must_keep_their_roles_and_guarded_values(self):
        step = {"kind": "authority", "actor": "Box", "key": "Box:hidden"}
        before = {p: {"replicates": True, "authority": p == "host", "value": False} for p in self.ids}
        self.assertFalse(self.net.problem(step, before, before, self.ids))
        for peer, field, value in [("host", "authority", False), ("client1", "authority", True),
                                   ("client2", "replicates", False), ("host", "value", True), ("client2", "value", True)]:
            now = copy.deepcopy(before)
            now[peer][field] = value
            self.assertIn(peer, self.net.problem(step, before, now, self.ids))

    def test_rpc_needs_effect_on_recipient_and_can_require_unicast(self):
        old = dict.fromkeys(self.ids, False)
        step = {"kind": "rpc", "on": "client1", "key": "ready", "value": True, "exclusive": True}
        self.assertIn("client1", self.net.problem(step, old, old, self.ids))
        self.assertFalse(self.net.problem(step, old, dict(old, client1=True), self.ids))
        self.assertIn("client2", self.net.problem(step, old, dict(old, client1=True, client2=True), self.ids))
        step["on"] = "host"
        self.assertFalse(self.net.problem(step, old, dict(old, host=True), self.ids))
        self.assertIn("baseline", self.net.problem(step, dict(old, host=True), dict(old, host=True), self.ids))

    def test_rosters_match_by_id_and_check_pawns_names_and_ownership(self):
        states = {peer: {pid: {"name": name, "local": peer == name, "pawn": "Hero", "position": [1, 2, 3]}
                         for name, pid in self.ids.items()} for peer in self.ids}
        states["client1"] = dict(reversed(list(states["client1"].items())))
        states["client1"]["41"]["position"][0] += 0.05
        self.assertFalse(self.net.player_problem(states, self.ids, 0.1))
        for field, value in [("name", "Other"), ("local", True), ("pawn", None), ("pawn", "Other"),
                              ("position", [1.09, 2.09, 3]), ("position", [1, 2, 5])]:
            changed = copy.deepcopy(states)
            changed["client1"]["41"][field] = value
            self.assertIn("client1", self.net.player_problem(changed, self.ids, 0.1))
        del states["client2"]["42"]
        self.assertIn("roster", self.net.player_problem(states, self.ids, 0.1))

    def test_nested_desync_respects_tolerance_and_missing_values_never_match(self):
        value = {"items": [2, False]}
        self.assertTrue(self.net.matches(value, {"items": [2.01, False]}, 0.05))
        for other in ({"items": [2, 0]}, {"items": [2.1, False]}, {"items": [2]}, {}, None):
            self.assertFalse(self.net.matches(value, other, 0.05))
        self.assertFalse(self.net.matches(None, None, 1))
        states = dict.fromkeys(self.ids)
        self.assertIn("no value", self.net.problem({"kind": "desync", "key": "missing"}, states, states, self.ids))

    def drive(self, step, samples):
        cfg = {"scene": "/Game/Map", "steps": [dict(step, name="observe")], "clients": 2, "frames": 3, "stable_frames": 2}
        session = self.net.Multiplayer(cfg)
        session.ids, session.stage = self.ids, "do"
        with mock.patch.object(self.net, "local_id", side_effect=lambda world: world), mock.patch.object(
                session, "sample", side_effect=samples):
            for frame in range(4):
                session.advance(self.ids, frame)
        return session.records[0]

    def test_settling_time_then_requires_consecutive_matching_observations(self):
        aligned = dict.fromkeys(self.ids, 1)
        stale = dict(aligned, client1=0)
        step = {"kind": "desync", "key": "Box:location.x"}
        self.assertTrue(self.drive(step, [stale, aligned, aligned])["passed"])
        failure = self.drive(step, [aligned, stale, aligned])
        self.assertFalse(failure["passed"])
        self.assertEqual(failure["frame"], 2)
        self.assertEqual(failure["observed"], stale)

    def test_authority_catches_transient_local_write_even_if_corrected(self):
        ok = {p: {"replicates": True, "authority": p == "host", "value": False} for p in self.ids}
        bad = copy.deepcopy(ok)
        bad["client1"]["value"] = True
        result = self.drive({"kind": "authority", "actor": "Box", "key": "Box:hidden"}, [ok, bad, ok, ok, ok])
        self.assertFalse(result["passed"])
        self.assertEqual(result["frame"], 0)

    def test_changed_player_identity_aborts_before_action(self):
        session = self.net.Multiplayer({"scene": "/Game/Map", "steps": [{"kind": "player_sync", "name": "players"}]})
        session.ids, session.stage = self.ids, "do"
        with mock.patch.object(self.net, "local_id", return_value="other"), mock.patch.object(session, "end") as end:
            session.advance(self.ids, 0)
            end.assert_called_once()
        self.assertEqual(session.records, [])

    def test_no_vacuous_checks_or_invalid_recipients(self):
        rpc = {"name": "notify", "kind": "rpc", "on": "host", "do": {"client1": "send"}, "key": "x", "value": 1}
        cfg = {"scene": "/Game/Map", "clients": 2, "adapter": "game.py", "steps": [rpc]}
        self.net.validate(cfg)
        for settings in (dict(cfg, steps=[]), dict(cfg, clients=0), dict(cfg, frames=2, stable_frames=3),
                         dict(cfg, network={"loss": 1.5}), dict(cfg, adapter=None)):
            with self.assertRaises(ValueError):
                self.net.validate(settings)
        for change in ({"on": "client1"}, {"on": "client2"}, {"do": {"client3": "send"}}, {"value": None},
                       {"kind": "unknown"}, {"kind": "replication"}, {"tolerance": -1}, {"do": {}}):
            with self.assertRaises(ValueError):
                self.net.validate(dict(cfg, steps=[dict(rpc, **change)]))


if __name__ == "__main__":
    unittest.main()
