"""AI verification regressions for CI without Unreal. The real guard runs in tests/unreal/test_example.py."""
import importlib
import os
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
os.environ.setdefault("GV_CORE", str(ROOT / "core"))  # the shared rules, without asking the engine where the project is


def point(x):
    return SimpleNamespace(x=x * 100, y=0, z=0)


class Actor:
    def __init__(self, x):
        self.x = x

    def get_actor_location(self):
        return point(self.x)


class AI(unittest.TestCase):
    def setUp(self):
        for path in (ROOT / "unreal/Plugins/GameDevVerify/Content/Python", ROOT / "bin"):
            sys.path.insert(0, str(path))
            self.addCleanup(sys.path.remove, str(path))
        self.ue = mock.Mock()
        self.ue.BehaviorTree = self.ue.BehaviorTreeComponent = SimpleNamespace
        modules = mock.patch.dict(sys.modules, {"unreal": self.ue})
        modules.start()
        self.addCleanup(modules.stop)
        from gv_unreal import ai
        self.ai = ai

    def encounter(self, **checks):
        e = self.ai.Encounter({"scene": "/Game/Map", "enemy": "Guard", "frames": 2, "checks": checks})
        e.enemy, e.target, e.controller = Actor(0), Actor(7), mock.Mock()
        e.enemy.get_controller = lambda: e.controller
        e.origin, e.initial, e.closest = [0, 0, 0], 7, 7
        return e

    def test_registered_for_fixed_step_in_cli_and_toolset(self):
        from gv_unreal import dispatch
        cli = importlib.import_module("gv-unreal")
        for group in (dispatch.ALL, dispatch.EDITOR, dispatch.FIXED_STEP, cli.COMMANDS, cli.EDITOR_CHECKS, cli.FIXED_STEP_CHECKS):
            self.assertIn("ai", group)

    def test_tree_checks_connected_tasks_and_rejects_empty_children(self):
        child = SimpleNamespace(child_task=mock.Mock(), child_composite=None)
        child.child_task.get_class().get_name.return_value = "BTTask_MoveTo"
        root = SimpleNamespace(children=[child], get_path_name=lambda: "Root", get_name=lambda: "Root")
        self.ue.load_asset.return_value = SimpleNamespace(root_node=root)
        spec = {"asset": "/Game/BT", "tasks": ["BTTask_MoveTo"]}
        self.assertTrue(self.ai.inspect_tree(spec)[0])
        spec["tasks"].append("BTTask_Wait")
        self.assertFalse(self.ai.inspect_tree(spec)[0])
        child.child_task = None
        self.assertFalse(self.ai.inspect_tree({"asset": "/Game/BT"})[0])
        child.child_composite = root
        self.assertFalse(self.ai.inspect_tree({"asset": "/Game/BT"})[0])

    def test_tree_must_be_running_and_unpaused(self):
        for running, paused in [(False, False), (True, True), (True, False)]:
            e = self.encounter(behavior_tree=True)
            e.controller.brain_component = SimpleNamespace(is_running=lambda: running, is_paused=lambda: paused)
            e.check_tree(2)
            self.assertEqual(e.observed["behavior_tree"][0], running and not paused)

    def test_exact_tree_reads_live_root_and_does_not_trust_the_default(self):
        guard = mock.Mock()
        guard.get_path_name.return_value = "/Game/AI/BT_Guard.BT_Guard"
        other = mock.Mock()
        other.get_path_name.return_value = "/Game/Other/BT_Guard.BT_Guard"
        read = self.ue.GVBehaviorTreeLibrary.get_running_root_tree
        for root, passed in [(guard, True), (other, False), (None, False)]:
            e = self.encounter(behavior_tree={"asset": "/Game/AI/BT_Guard"})
            brain = SimpleNamespace(is_running=lambda: True, is_paused=lambda: False, default_behavior_tree_asset=guard)
            e.controller.brain_component = brain
            read.return_value = root
            e.check_tree(1)
            self.assertNotIn("behavior_tree", e.observed)
            e.check_tree(2)
            read.assert_called_with(brain)
            self.assertEqual(e.observed["behavior_tree"][0], passed)

    def test_first_wrong_tree_survives_a_later_recovery(self):
        e = self.encounter(behavior_tree={"asset": "/Game/AI/BT_Guard", "from_frame": 0})
        e.controller.brain_component = SimpleNamespace(is_running=lambda: True, is_paused=lambda: False)
        root = self.ue.GVBehaviorTreeLibrary.get_running_root_tree.return_value
        for frame, name in enumerate(["BT_Guard", "BT_Idle", "BT_Guard"]):
            root.get_path_name.return_value = "/Game/AI/" + name + "." + name
            e.check_tree(frame)
        self.assertFalse(e.observed["behavior_tree"][0])
        self.assertEqual(e.tree_frame, 1)
        self.assertEqual(e.tree_asset, "/Game/AI/BT_Idle")

    def test_exact_tree_cannot_pass_on_a_paused_component_or_missing_reader(self):
        e = self.encounter(behavior_tree={"asset": "/Game/AI/BT_Guard"})
        e.controller.brain_component = SimpleNamespace(is_running=lambda: True, is_paused=lambda: True)
        e.check_tree(2)
        self.assertFalse(e.observed["behavior_tree"][0])
        self.ue.GVBehaviorTreeLibrary.get_running_root_tree.assert_not_called()
        del self.ue.GVBehaviorTreeLibrary
        with mock.patch.object(self.ai.common, "config", return_value=e.cfg), mock.patch.object(
                self.ai.common, "finish") as finish, mock.patch.object(self.ai.common, "done"):
            self.ai.run([])
        data = finish.call_args.args[1]
        self.assertEqual(data["count"], 0)
        self.assertEqual(data["findings"][0]["check"], "ai_tree_unavailable")

    def test_tree_identity_requires_a_package_path_and_observable_frames(self):
        for spec in [False, {}, {"asset": "BT_Guard"}, {"asset": "/Game/BT", "from_frame": -1},
                     {"asset": "/Game/BT", "from_frame": 3}, {"asset": "/Game/BT", "frame": 1}]:
            with self.assertRaises(ValueError):
                self.encounter(behavior_tree=spec)

    def test_navigation_waits_until_build_unlocks_then_requests_one_rebuild(self):
        e = self.encounter(pathfinding=True)
        e.rebuilt = None
        self.ue.NavigationSystemV1.is_navigation_being_built_or_locked.side_effect = [True, False, True, False]
        command = self.ue.SystemLibrary.execute_console_command
        self.assertFalse(e.ready(0))
        command.assert_not_called()
        self.assertFalse(e.ready(20))
        self.assertFalse(e.ready(31))
        self.assertTrue(e.ready(32))
        command.assert_called_once_with(mock.ANY, "RebuildNavigation")

    def test_partial_missing_and_projected_paths_do_not_pass(self):
        self.assertFalse(self.ai.path_result(None, point(8))[0])
        path = mock.Mock()
        for valid, partial, end, ok in [(False, False, 8, False), (True, True, 8, False),
                                         (True, False, 5, False), (True, False, 8, True)]:
            path.get_editor_property.return_value = [point(0), point(end)]
            path.is_valid.return_value = valid
            path.is_partial.return_value = partial
            self.assertEqual(self.ai.path_result(path, point(8))[0], ok)

    def test_detection_is_target_specific_and_remembers_a_transient_sighting(self):
        e = self.encounter(detection={"expected": False})
        sight = e.controller.get_ai_perception_component.return_value
        sight.get_currently_perceived_actors.side_effect = [[Actor(7)], [e.target], []]
        self.assertFalse(e.detects())
        for frame in (1, 2):
            e.run.frame = frame
            e.frame(e.run, None, None)
        self.assertEqual(e.first_seen, 1)
        self.assertFalse(e.observed["detection"][0])
        sight.is_sense_enabled.return_value = False
        with self.assertRaises(ValueError):
            e.detects()

    def test_blackboard_requires_exact_target(self):
        e = self.encounter(detection={"blackboard": "/Game/BB", "blackboard_key": "Enemy"})
        e.controller.blackboard.get_value_as_object.side_effect = [None, Actor(7), e.target]
        self.assertEqual([e.detects() for _ in range(3)], [False, False, True])

    def test_chase_requires_enemy_progress_and_arrival_together(self):
        for enemy, target, ok in [(0, 1, False), (3, 7, False), (6, 7, True)]:
            e = self.encounter(chase={"within_m": 1.5, "min_progress_m": 3})
            e.enemy.x, e.target.x = enemy, target
            e.run.frame = 2
            e.frame(e.run, None, None)
            self.assertEqual(e.observed["chase"][0], ok)

    def test_damage_is_attributed_to_the_enemy_and_checked_at_hit_time(self):
        e = self.encounter(attack={"min_damage": 10, "max_range_m": 2})
        e.damage(e.enemy, 100, None, e.controller, e.enemy)
        e.damage(e.target, 100, None, None, Actor(0))
        self.assertEqual(e.hits, [])
        e.damage(e.target, 15, None, e.controller, Actor(0))
        e.enemy.x = 6
        e.evaluate()
        self.assertFalse(e.observed["attack"][0])
        e.hits.clear()
        e.damage(e.target, 5, None, None, e.enemy)
        e.evaluate()
        self.assertFalse(e.observed["attack"][0])
        e.damage(e.target, 5, None, None, e.enemy)
        e.evaluate()
        self.assertTrue(e.observed["attack"][0])
        e.checks["attack"] = False
        e.evaluate()
        self.assertFalse(e.observed["attack"][0])

    def test_missing_coverage_and_invalid_rules(self):
        for checks in [{}, {"attack": {}}, {"detection": {"blackboard_key": "Enemy"}},
                       {"chase": {"within_m": float("nan")}}, {"pathfinding": False}, {"bogus": True}]:
            with self.assertRaises(ValueError):
                self.encounter(**checks)
        e = self.encounter(attack=False)
        e.enemy.get_controller = lambda: None
        e.run.frame = 1
        with self.assertRaisesRegex(RuntimeError, "lost its AIController"):
            e.frame(e.run, None, None)
        e.run.failed = "no pawn"
        with mock.patch.object(self.ai.common, "finish") as finish, mock.patch.object(self.ai.common, "done"):
            self.ai.report({}, [e], [], [])
            data = finish.call_args.args[1]
            self.assertEqual(data["count"], 0)
            self.assertEqual(data["findings"][0]["check"], "ai_error")


if __name__ == "__main__":
    unittest.main()
