"""Blueprint control flow regressions that can run in CI without the editor."""
from pathlib import Path
import sys
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]


class BlueprintLogic(unittest.TestCase):
    def setUp(self):
        sys.path.insert(0, str(ROOT / "unreal/Plugins/GameDevVerify/Content/Python"))
        self.addCleanup(sys.path.pop, 0)
        modules = mock.patch.dict(sys.modules, {"unreal": mock.Mock()})
        modules.start()
        self.addCleanup(modules.stop)
        from gv_unreal import blueprint
        self.bp = blueprint
        self.node = blueprint.Node

    def judge(self, nodes, contracts=(), implemented=(), **cfg):
        return [(f["check"], f["node"], f["level"]) for f in
                self.bp.judge("/Game/BP_Test", nodes, contracts, implemented, cfg)]

    def event(self, name, *targets, bound=False):
        return self.node("K2Node_CustomEvent", "entry Custom|" + name, False, {"then": targets}, bound)

    def call(self, name, *targets):
        return self.node("K2Node_CallFunction", "self." + name, True, {"then": targets})

    def test_terminal_calls_are_valid_and_detached_calls_do_not_reach_events(self):
        nodes = {"start": self.node("K2Node_Event", "entry self.ReceiveBeginPlay", False, {"then": ["end"]}),
                 "end": self.call("Jump"), "orphan": self.call("Fire"),
                 "fire": self.event("Fire", "hit"), "hit": self.call("Hit")}
        self.assertEqual(self.judge(nodes), [("blueprint_unconnected", "orphan", "fail"),
                                             ("blueprint_unreachable_event", "fire", "warn")])
        nodes["end"].outputs["then"] = ["orphan"]
        self.assertEqual(self.judge(nodes), [])

    def test_event_cycle_needs_a_reachable_caller(self):
        nodes = {"a": self.event("A", "b_call"), "b_call": self.call("B"),
                 "b": self.event("B", "a_call"), "a_call": self.call("A")}
        self.assertEqual(self.judge(nodes, strict_events=True),
                         [("blueprint_unreachable_event", k, "fail") for k in ("a", "b")])
        self.assertEqual(self.judge(nodes, external_events=["a"]), [])
        nodes["b"].bound = True
        self.assertEqual(self.judge(nodes), [])

    def test_branch_and_sequence_outputs_but_not_optional_input_phases(self):
        nodes = {"action": self.node("K2Node_EnhancedInputAction", "entry EnhancedInput|Fire", False,
                                     {"Started": ["branch"], "Triggered": []}),
                 "branch": self.node("K2Node_IfThenElse", "Branch", True, {"then": ["seq"], "else": []}),
                 "seq": self.node("K2Node_ExecutionSequence", "Sequence", True, {"then_0": ["end"], "then_1": []}),
                 "end": self.call("Hit")}
        self.assertEqual(self.judge(nodes), [("blueprint_unconnected", "branch", "note"),
                                             ("blueprint_unconnected", "seq", "note")])
        nodes["seq"].outputs = {"then_0": [], "then_1": ["end"]}
        self.assertIn(("blueprint_unconnected", "seq", "warn"), self.judge(nodes), "a gap before a used pin")
        nodes["seq"].outputs = {"then_0": [], "then_1": []}
        nodes["branch"].outputs = {"then": ["seq"], "else": ["end"]}
        self.assertEqual([r for r in self.judge(nodes) if r[1] == "seq"], [("blueprint_unconnected", "seq", "fail")] * 2)

    def test_sequence_pins_are_counted_not_sorted_as_text(self):
        outputs = {"then_%d" % i: ["end"] for i in range(10)}
        outputs["then_10"] = []
        nodes = {"start": self.node("K2Node_Event", "entry self.ReceiveBeginPlay", False, {"then": ["seq"]}),
                 "seq": self.node("K2Node_ExecutionSequence", "Sequence", True, outputs), "end": self.call("Hit")}
        self.assertEqual(self.judge(nodes), [("blueprint_unconnected", "seq", "note")])

    def test_an_event_another_asset_calls_is_reachable(self):
        calls = {"/Game/A": {"/game/bp_test.open"}, "/Game/Child": {"self.close"}, "/Game/BP_Test": {"self.idle"},
                 "/Game/Other": {"/game/bp_other.lost"}}
        asked = []

        def names(package, event):
            asked.append(package)
            return package == "/Game/Maps/Town" and event == "Ring"
        called = self.bp.called_elsewhere("/Game/BP_Test", ["Open", "Close", "Ring", "Idle", "Lost"], calls,
                                          ["/Game/BP_Test", "/Game/A", "/Game/Child", "/Game/Other", "/Game/Maps/Town"], names)
        self.assertEqual(called, {"open", "close", "ring"})
        self.assertEqual(set(asked), {"/Game/Maps/Town"}, "a Blueprint that was read is judged by its calls")
        nodes = {"e": self.event("Open", "end"), "end": self.call("Hit")}
        self.assertEqual(self.bp.judge("/Game/BP_Test", nodes, (), (), {}, called), [])

    def test_bound_but_empty_custom_event(self):
        self.assertEqual(self.judge({"e": self.event("Use", bound=True)}), [("blueprint_unconnected", "e", "fail")])

    def test_closed_execution_loop_has_no_entry(self):
        nodes = {"a": self.call("Jump", "b"), "b": self.call("Hit", "a")}
        self.assertEqual(self.judge(nodes), [("blueprint_unconnected", "a", "fail")])

    def test_external_events_can_be_scoped_to_one_asset(self):
        nodes = {"e": self.event("Use", "end"), "end": self.call("Hit")}
        self.assertEqual(self.judge(nodes, external_events=["/Game/BP_Test.Use"]), [])
        self.assertEqual(self.judge(nodes, external_events=["/Game/BP_Other.Use"]),
                         [("blueprint_unreachable_event", "e", "warn")])

    def test_interface_needs_the_actual_handler_and_execution_body(self):
        contract = [("/Game/BPI", "Use")]
        nodes = {"e": self.event("Use", "end", bound=True), "end": self.call("Hit")}
        self.assertEqual(self.judge(nodes, contract, {"Use"}), [("blueprint_interface", "/Game/BP_Test", "fail")])
        nodes["e"] = self.node("K2Node_Event", "entry /Game/BPI.Use", False, {"then": ["end"]})
        self.assertEqual(self.judge(nodes, contract), [("blueprint_interface", "/Game/BP_Test", "note")])
        self.assertEqual(self.judge(nodes, contract, strict_interfaces=True), [("blueprint_interface", "/Game/BP_Test", "fail")])
        self.assertEqual(self.judge(nodes, contract, {"Use"}), [])
        nodes["e"].outputs["then"] = []
        del nodes["end"]
        self.assertEqual(self.judge(nodes, contract, {"Use"}), [("blueprint_interface", "e", "fail")])

    def test_interface_function_and_pure_function(self):
        nodes = {"Use.fn": self.node("K2Node_FunctionEntry", "entry /Game/BPI.Use", False, {"then": ["Use.return"]}),
                 "Use.return": self.node("K2Node_FunctionResult", "", True, {}),
                 "pure": self.node("K2Node_FunctionEntry", "entry /Game/BPI.Score", False, {})}
        self.assertEqual(self.judge(nodes, [("/Game/BPI", "Use"), ("/Game/BPI", "Score")], {"Use", "Score"}), [])
        nodes["Use.fn"].outputs["then"] = ["Use.end"]
        nodes["Use.end"] = self.call("Hit")
        self.assertIn(("blueprint_interface", "Use.fn", "fail"),
                      self.judge(nodes, [("/Game/BPI", "Use")], {"Use"}))

    def test_empty_selection_and_failed_read_never_count_as_coverage(self):
        common = self.bp.common
        with mock.patch.object(common, "assets") as assets, mock.patch.object(common, "finish") as finish:
            assets.return_value = []
            self.bp.run([])
            self.assertEqual(finish.call_args.args[1]["count"], 0)
            asset = mock.Mock(package_name="/Game/BP_Test")
            asset.get_asset.return_value = None
            assets.return_value = [asset]
            self.bp.run([])
            result = finish.call_args.args[1]
            self.assertEqual(result["count"], 0)
            self.assertEqual(result["findings"][0]["check"], "blueprint_inspection")


if __name__ == "__main__":
    unittest.main()
