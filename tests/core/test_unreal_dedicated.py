"""Dedicated PIE checks, including negative paths that a successful editor run cannot exercise."""
import importlib
import os
from pathlib import Path
import sys
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
os.environ.setdefault("GV_CORE", str(ROOT / "core"))  # the shared rules, without asking the engine where the project is


class Dedicated(unittest.TestCase):
    def setUp(self):
        for path in (ROOT / "unreal/Plugins/GameDevVerify/Content/Python", ROOT / "bin"):
            sys.path.insert(0, str(path))
            self.addCleanup(sys.path.remove, str(path))
        modules = mock.patch.dict(sys.modules, {"unreal": mock.Mock()})
        modules.start()
        self.addCleanup(modules.stop)
        from gv_unreal import dedicated
        self.ds = dedicated
        self.step = {"name": "join", "kind": "late_join", "do": "start", "expect": {"round": 1}}
        self.cfg = {"scene": "/Map", "adapter": "a.py", "steps": [self.step]}

    def test_registration_and_missing_toolchain(self):
        from gv_unreal import dispatch
        cli = importlib.import_module("gv-unreal")
        for group in (dispatch.ALL, dispatch.EDITOR, dispatch.FIXED_STEP, cli.COMMANDS, cli.FIXED_STEP_CHECKS):
            self.assertIn("dedicated", group)
        with mock.patch.object(cli, "plugin_dir", return_value="."), mock.patch.object(
                cli, "build_editor_plugin", side_effect=OSError("missing SDK")), mock.patch.object(
                cli, "run_unreal") as launch, mock.patch.object(cli.os, "makedirs"):
            self.assertEqual(cli.cmd_check("editor", ".", "dedicated", ["config.json"], 10), 2)
            launch.assert_not_called()

    def test_must_join_before_reconnecting(self):
        back = dict(self.step, kind="reconnect", name="back", client="client2")
        self.ds.validate(dict(self.cfg, steps=[self.step, back]))
        for bad in (back, dict(self.step, client="client2"), dict(self.step, expect={}),
                    dict(self.step, expect={"round": None}), dict(self.step, tolerance=-1)):
            with self.assertRaises(ValueError):
                self.ds.validate(dict(self.cfg, steps=[bad]))

    def test_unchanged_missing_and_stale_state(self):
        ready = {"round": 1}
        for before in ({}, ready):
            self.assertIn("baseline", dict(self.ds.check_values(self.step, before, {"host": ready}))["round"])
        for bad in ({}, {"round": True}, {"round": 0}):
            observed = {"host": ready, "client2": bad}
            self.assertIn("client2", dict(self.ds.check_values(self.step, {"round": 0}, observed))["round"])
        self.assertFalse(dict(self.ds.check_values(self.step, {"round": 0}, {"host": ready, "client2": ready})))

    def test_reconnect_waits_for_server_removal_and_offline_slot(self):
        session = self.ds.Dedicated.__new__(self.ds.Dedicated)
        session.step = dict(self.step, kind="reconnect")
        session.stage, session.until, session.target = "absent", 10, "client2"
        session.slots, session.ids, session.record = {"client1": 1, "client2": 2}, {"client1": "42"}, {}
        session.lib, session.adapter = mock.Mock(), mock.Mock()
        session.snapshot, session.state = mock.Mock(return_value=None), mock.Mock(return_value={"round": 0})
        worlds = {"host": "server", 1: "A", 2: "B"}
        session.advance(worlds, 1)
        session.snapshot.assert_not_called()
        session.lib.is_connected_client.side_effect = lambda world: world == "A"
        session.advance(worlds, 2)
        session.adapter.step.assert_not_called()
        session.snapshot.return_value = (session.ids, {})
        session.advance(worlds, 3)
        session.adapter.step.assert_called_once()
        session.advance(worlds, 4)
        session.lib.reconnect.assert_not_called()
        session.state.return_value, session.timeout = {"round": 1}, 10
        session.advance(worlds, 5)
        session.lib.reconnect.assert_called_once_with("B", "server")

    def test_listen_server_cannot_satisfy_dedicated(self):
        session = self.ds.Dedicated.__new__(self.ds.Dedicated)
        session.clients = 1
        self.assertFalse(session.connected({0: "listen", 1: "client"}))


if __name__ == "__main__":
    unittest.main()
