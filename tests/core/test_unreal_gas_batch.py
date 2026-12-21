"""Batch scoring and packaged lifecycle, independent of engine availability."""
import copy
import importlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "core"))
sys.path.insert(0, str(ROOT / "bin"))
import gas_batch as batch

MANA = "attribute:Stats.Mana"


def event(ability, key, launch, before, parent=0, base=0):
    return {"ability": ability, "key": key, "launch": launch, "commits": 1, "caught_up": 2,
            "base": base, "parent": parent, "before": {MANA: before}, "after": {MANA: before - 10}}


class Batches(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.casts = [{"name": name, "ability": ability, "outcome": "accept", "predict": {MANA: -10}}
                      for name, ability in (("one", "/A"), ("two", "/B"), ("three", "/C"), ("again", "/A"))]
        self.casts[1]["parent"] = "one"
        self.casts[2]["parent"] = "two"
        self.casts[3]["outcome"] = "reject"
        self.cfg = {"scene": "/Game/A", "stable_frames": 2, "casts": self.casts}
        entries = [event("/A", 10, 0, 100), event("/B", 11, 0, 90, 10, 10),
                   event("/C", 12, 0, 80, 11, 10), event("/A", 13, 1, 70)]
        entries[-1]["rejected"] = 1
        self.client = {"map": "/Game/A", "pid": 23, "player": 5, "role": "client", "cooked": True,
                       "events": entries, "before": {MANA: 100}, "immediate": {MANA: 60},
                       "history": [{MANA: 70}, {MANA: 70}]}
        self.host = copy.deepcopy(self.client)
        self.host.update(pid=48, role="host")
        self.host["events"] = self.host["events"][:3][::-1]

    def codes(self):
        return [f["check"] for f in batch.judge(self.cfg, self.host, self.client, True)]

    def test_only_roots_are_directly_activated(self):
        batch.prepare(self.cfg, self.folder)
        request = json.loads((self.folder / "batch.json").read_text())
        self.assertEqual(request["roots"], ["/A", "/A"])
        self.assertNotIn("outcome", json.dumps(request))

    def test_bad_chain_or_no_measurable_prediction_rejected(self):
        for index, change in [(0, {"parent": "three"}), (1, {"parent": "two"}), (1, {"parent": "absent"}),
                              (1, {"outcome": "reject"}), (0, {"name": "again"}), (2, {"predict": {MANA: 0}}),
                              (3, {"settle": {MANA: -1}}), (2, {"predict": {MANA: True}})]:
            cfg = copy.deepcopy(self.cfg)
            cfg["casts"][index].update(change)
            with self.assertRaises(ValueError):
                batch.prepare(cfg, self.folder)

    def test_server_order_does_not_determine_matching(self):
        self.assertEqual(self.codes(), [])
        self.host["events"][0]["commits"] = 2
        self.assertIn("gas_batch_decision", self.codes())

    def test_wrong_immediate_parent_even_with_correct_root(self):
        self.client["events"][2]["parent"] = 10
        self.assertEqual(self.codes(), ["gas_batch_chain"])

    def test_missing_child_and_independent_child_do_not_pass(self):
        self.client["events"][2]["base"] = 0
        self.assertIn("gas_batch_chain", self.codes())
        self.client["events"].pop(2)
        self.assertIn("gas_batch_chain", self.codes())

    def test_overlapping_predictions_need_distinct_outstanding_keys(self):
        self.client["early_decision"] = True
        self.assertIn("gas_batch_overlap", self.codes())
        self.client.pop("early_decision")
        self.client["events"][-1]["key"] = 10
        self.assertIn("gas_batch_overlap", self.codes())

    def test_immediate_and_stable_values_both_matter(self):
        self.client["immediate"][MANA] = 100
        self.assertEqual(self.codes(), ["gas_batch_overlap"])
        self.client["immediate"][MANA] = 60
        self.client["history"][0][MANA] = 60
        self.assertEqual(self.codes(), ["gas_batch_reconciliation"])

    def test_missing_rejection_or_wrong_commit_never_counts_as_rollback(self):
        last = self.client["events"][-1]
        del last["rejected"]
        self.assertEqual(self.codes(), ["gas_batch_rejection"])
        last["rejected"] = 3
        self.host["events"].append(last)
        self.assertEqual(self.codes(), ["gas_batch_rejection"])

    def test_packaged_requires_distinct_processes_and_same_player_and_map(self):
        for field, value in (("cooked", False), ("pid", 23), ("player", 7), ("map", "/Game/B"),
                             ("role", "client"), ("history", [])):
            with mock.patch.dict(self.host, {field: value}):
                self.assertEqual(self.codes(), ["gas_batch_peer"])

    def test_pie_prefix_and_same_process(self):
        self.host.update(cooked=False, pid=23, map="/Game/UEDPIE_0_A")
        self.client.update(cooked=False, map="/Game/UEDPIE_1_A")
        self.assertEqual(batch.judge(self.cfg, self.host, self.client, False), [])

    def test_partial_output_is_not_completion(self):
        (self.folder / "host.json.done").touch()
        self.assertFalse(batch.complete(self.folder))
        self.assertEqual(batch.result(self.cfg, None, True, [batch.finding("peer", "lost")])["count"], 0)

    def test_client_exit_cleans_up_our_server(self):
        exe = self.folder / "game.exe"
        exe.touch()
        (self.folder / "listening").touch()
        host, client = mock.Mock(), mock.Mock()
        host.poll.return_value = None
        client.poll.return_value = client.returncode = 1
        with mock.patch("subprocess.Popen", side_effect=[host, client]) as start:
            with self.assertRaisesRegex(RuntimeError, "client exited"):
                batch.run_processes(exe, self.cfg, self.folder, self.folder)
        self.assertIn("?listen", start.call_args_list[0].args[0][1])
        self.assertTrue(start.call_args_list[1].args[0][1].startswith("127.0.0.1:"))
        host.terminate.assert_called_once()
        client.terminate.assert_not_called()

    def test_cli_and_installed_helper(self):
        cli = importlib.import_module("gv-unreal")
        for group in (cli.COMMANDS, cli.EDITOR_CHECKS, cli.FIXED_STEP_CHECKS):
            self.assertIn("gas_batch", group)
        descriptor = ROOT / "unreal/GAS/GameDevVerifyGAS/GameDevVerifyGAS.uplugin"
        module, = json.loads(descriptor.read_text())["Modules"]
        self.assertEqual(module["Type"], "Runtime")
        self.assertIn("Development", module["TargetConfigurationAllowList"])
        self.assertNotIn("Shipping", module["TargetConfigurationAllowList"])


if __name__ == "__main__":
    unittest.main()
