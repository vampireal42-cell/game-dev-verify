"""The gameplay, travel and ai rules every engine shares: python tests/core/test_play_rules.py"""
import contextlib
import copy
import io
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "core"))
import play_rules as rules  # noqa: E402


def kinds(res):
    return [f["check"] for f in res["findings"]]


class Matching(unittest.TestCase):
    def test_a_missing_value_never_passes(self):
        for want in ({"value": None}, {"op": "!=", "value": 1}, {"op": "delta", "value": 0}):
            self.assertFalse(rules.matches(None, want, None))
        self.assertFalse(rules.same(None, None))

    def test_values(self):
        self.assertTrue(rules.matches(2, {"op": "delta", "value": -1}, 3))
        self.assertTrue(rules.matches(["key"], {"op": "has", "value": "key"}))
        self.assertFalse(rules.matches(True, {"value": 1}), "true is not the number 1")
        self.assertTrue(rules.same([1, {"a": 2.04}], [1, {"a": 2}], 0.05))


class Gameplay(unittest.TestCase):
    CFG = {"scene": "Room", "steps": [
        {"name": "hit", "kind": "damage", "call": "Guard:hurt", "expect": [{"key": "Guard:health", "op": "delta", "value": -30}]},
        {"name": "open", "kind": "interaction", "input": "use", "expect": [{"key": "Chest:opened", "value": True}]}]}

    def judge(self, steps, **more):
        return rules.judge_gameplay(rules.plan_gameplay(copy.deepcopy(self.CFG)), {"runs": [dict(steps=steps, **more)]})

    def test_healthy(self):
        res = self.judge([{"frame": 1, "before": {"Guard:health": 80}, "after": {"Guard:health": 50}}, {"frame": 9, "before": {}, "after": {"Chest:opened": True}}])
        self.assertEqual((res["count"], res["findings"]), (2, []))

    def test_wrong_and_unreadable(self):
        res = self.judge([{"frame": 1, "before": {"Guard:health": 80}, "after": {"Guard:health": 20}}, {"frame": 9, "before": {}, "after": {}}])
        self.assertEqual(kinds(res), ["gameplay_damage", "gameplay_interaction"])

    def test_a_run_that_stops_early_fails(self):
        one = [{"frame": 1, "before": {"Guard:health": 80}, "after": {"Guard:health": 50}}]
        self.assertEqual(kinds(self.judge(one)), ["gameplay_timeout"])
        self.assertEqual(kinds(self.judge(one, error="no control 'use'")), ["gameplay_error"])

    def test_engine_errors_fail(self):
        res = self.judge([{"frame": 1, "before": {"Guard:health": 80}, "after": {"Guard:health": 50}}, {"frame": 9, "before": {}, "after": {"Chest:opened": True}}],
                         engine_errors=["null reference"])
        self.assertEqual(len(res["findings"]), 1)

    def test_bad_configs(self):
        for change in ({"kind": "magic"}, {"expect": []}, {"do": "fire"}, {"call": "Guard:hurt", "input": "use"}, {"expect": [{"key": "ammo", "value": 1}]}):
            cfg = copy.deepcopy(self.CFG)
            cfg["steps"][0].update(change)
            with self.assertRaises(ValueError, msg=str(change)):
                rules.plan_gameplay(cfg)


class Travel(unittest.TestCase):
    CFG = {"scene": "Town", "player": "Hero", "change": {"Bag:gold": 250},
           "steps": [{"name": "leave", "to": "Cave", "preserve": ["Bag:gold"], "stable_frames": 3, "player_type": "Hero"}]}

    def judge(self, trace, changed=250, **more):
        return rules.judge_travel(rules.plan_travel(copy.deepcopy(self.CFG)), dict({
            "initial": {"Bag:gold": 100}, "changed": {"Bag:gold": changed}, "steps": [{"from": "Town", "trace": trace}]}, **more))

    @staticmethod
    def at(frame, scene="Cave", gold=250, player="Hero"):
        return {"frame": frame, "scene": scene, "player": player and {"type": player}, "values": {"Bag:gold": gold}}

    def test_healthy(self):
        res = self.judge([self.at(1, "Town"), self.at(4), self.at(60)])
        self.assertEqual(res["findings"], [])
        self.assertEqual(res["data"]["steps"][0]["frames"], 6)

    def test_each_problem(self):
        for trace, want in (([self.at(300, "Town")], "travel_destination"), ([self.at(300, player=None)], "travel_possession"),
                            ([self.at(300, player="Ghost")], "travel_pawn"), ([self.at(300, gold=100)], "travel_persistence"),
                            ([self.at(299, "Town"), self.at(300)], "travel_stability")):
            self.assertEqual(kinds(self.judge(trace)), [want])

    def test_a_change_that_did_not_take_proves_nothing(self):
        self.assertIn("travel_config", kinds(self.judge([self.at(1), self.at(60)], changed=100)))

    def test_no_transition_fails(self):
        self.assertIn("travel_error", kinds(rules.judge_travel(self.CFG, {"initial": {}, "changed": {}, "steps": [], "error": "no scene Cave"})))

    def test_bad_configs(self):
        for change in ({"change": {}}, {"steps": []}, {"steps": [dict(self.CFG["steps"][0], to="Town")]}, {"steps": [dict(self.CFG["steps"][0], preserve=[])]}):
            with self.assertRaises(ValueError, msg=str(change)):
                rules.plan_travel(dict(copy.deepcopy(self.CFG), **change))


class Ai(unittest.TestCase):
    def judge(self, checks, trace, path=None, **more):
        cfg = {"scene": "Arena", "enemy": "Guard", "frames": max(1, len(trace) - 1), "checks": checks}
        return kinds(rules.judge_ai(rules.plan_ai(cfg), {"runs": [dict(trace=trace, path=path, **more)]}))

    @staticmethod
    def walk(player_moves=False, health=(100, 85), **values):
        return [{"frame": i, "enemy": [0 if player_moves else i, 0, 0], "target": [5 - i if player_moves else 5, 0, 0],
                 "values": dict({"P:health": health[0] if i < 4 else health[1]}, **values)} for i in range(5)]

    def test_chase_counts_only_the_enemys_own_steps(self):
        spec = {"chase": {"min_progress_m": 3}}
        self.assertEqual(self.judge(spec, self.walk()), [])
        self.assertEqual(self.judge(spec, self.walk(player_moves=True)), ["ai_chase"])

    def test_attack(self):
        self.assertEqual(self.judge({"attack": {"health": "P:health", "min_damage": 15, "max_range_m": 1.5}}, self.walk()), [])
        self.assertEqual(self.judge({"attack": {"health": "P:health", "max_range_m": 0.5}}, self.walk()), ["ai_attack"])
        self.assertEqual(self.judge({"attack": {"health": "P:health"}}, self.walk(health=(100, 100))), ["ai_attack"])
        self.assertEqual(self.judge({"attack": {"health": "Q:health", "expected": False}}, self.walk()), ["ai_attack"], "unreadable health is not 'no hits'")

    def test_detection(self):
        spec = {"detection": {"key": "G:enemy", "expected": False}}
        self.assertEqual(self.judge(spec, self.walk(**{"G:enemy": None})), [])
        self.assertEqual(self.judge(spec, self.walk()), ["ai_detection"], "a key that names nothing is not 'never detected'")
        self.assertEqual(self.judge(spec, self.walk(**{"G:enemy": "Player"})), ["ai_detection"])

    def test_state_and_path(self):
        self.assertEqual(self.judge({"state": {"key": "G:state", "value": "chase"}}, self.walk(**{"G:state": "idle"})), ["ai_state"])
        whole, partial = {"points": 2, "complete": True, "gap_m": 0.1}, {"points": 2, "complete": False, "gap_m": 6}
        self.assertEqual(self.judge({"pathfinding": True}, self.walk(), whole), [])
        self.assertEqual(self.judge({"pathfinding": True}, self.walk(), partial), ["ai_pathfinding"])
        self.assertEqual(self.judge({"pathfinding": False}, self.walk(), partial), [])

    def test_a_run_that_stopped_fails(self):
        self.assertEqual(self.judge({"pathfinding": True}, []), ["ai_error"])
        self.assertEqual(self.judge({"pathfinding": True}, self.walk(), error="the enemy was destroyed"), ["ai_error"])

    def test_bad_configs(self):
        for checks in ({}, {"dance": {}}, {"state": {"key": "G:state"}}, {"chase": {"min_progress_m": -1}}, {"attack": {"health": "health"}}):
            with self.assertRaises(ValueError, msg=str(checks)):
                rules.plan_ai({"scene": "Arena", "enemy": "Guard", "checks": checks})


class Evidence(unittest.TestCase):
    """What a check may conclude from observations with holes in them."""
    MISSING = object()

    def play(self, checks, frames=None, seen=None, **columns):
        """COLUMNS: P (health), G (what the guard sees), S (its state), enemy, target: one value per frame."""
        keys = {"P": "P:health", "G": "G:enemy", "S": "G:state"}
        size = max(len(c) for c in columns.values())
        trace = []
        for i in range(size):
            row = {"frame": i, "enemy": [0, 0, 0], "target": [1, 0, 0], "values": {}}
            for name, column in columns.items():
                if name in ("enemy", "target"):
                    row[name] = column[i]
                elif column[i] is not self.MISSING:
                    row["values"][keys[name]] = column[i]
            trace.append(row)
        plan = rules.plan_ai({"scene": "A", "enemy": "G", "frames": frames or size - 1, "checks": checks})
        res = rules.judge_ai(plan, {"runs": [{"trace": trace if seen is None else seen}]})
        return kinds(res), " ".join(f["text"] for f in res["findings"]), res["data"]["assertions"]

    NEVER = {"attack": {"health": "P:health", "expected": False}}
    HIT = {"attack": {"health": "P:health", "min_damage": 10}}
    UNSEEN = {"detection": {"key": "G:enemy", "expected": False}}

    def test_no_damage_needs_a_reading_on_every_frame(self):
        x, nan, inf = self.MISSING, float("nan"), float("inf")
        for health, where in (([100, x, 70], 1), ([100, x, 100], 1), ([x, 100, 100], 0), ([100, 100, x], 2), ([x, x, x], 0),
                              ([100, None, 100], 1), ([100, "full", 100], 1), ([100, True, 100], 1), ([100, nan, 100], 1), ([100, inf, 100], 1)):
            found, text, _ = self.play(self.NEVER, P=health)
            self.assertEqual(found, ["ai_attack"], str(health))
            self.assertIn("P:health", text)
            self.assertIn("at frame %d" % where, text)
            self.assertTrue(text.startswith("A / attack"), text)
        self.assertIn("30.00 more was lost while it couldn't be read", self.play(self.NEVER, P=[100, x, 70])[1])

    def test_no_damage(self):
        for health in ([100, 100, 100], [0, 0, 0], [50, 60, 70]):
            self.assertEqual(self.play(self.NEVER, P=health)[0], [], str(health))
        self.assertEqual(self.play(self.NEVER, P=[100, 100, 70])[0], ["ai_attack"])
        self.assertEqual(self.play(self.NEVER, P=[100, 0, 0])[0], ["ai_attack"], "zero health is a reading")

    def test_damage_in_the_first_frame_counts(self):
        self.assertEqual(self.play(self.NEVER, P=[100, 70, 70])[0], ["ai_attack"])

    def test_damage(self):
        found, _, (attack,) = self.play(self.HIT, P=[100, 85, 85, 70, 0])
        self.assertEqual((found, [h["damage"] for h in attack["hits"]]), ([], [15, 15, 70]))
        self.assertEqual(self.play(self.HIT, P=[100, 95, 95])[0], ["ai_attack"])

    def test_a_drop_across_a_gap_is_nobodys_hit(self):
        x = self.MISSING
        found, text, (attack,) = self.play(self.HIT, P=[100, x, 70])
        self.assertEqual((found, attack["hits"]), (["ai_attack"], []))
        self.assertIn("P:health was missing at frame 1", text)
        self.assertEqual(self.play(self.HIT, P=[100, 80, x, 80])[0], [], "a hit that was seen still counts")

    def test_a_range_limit_needs_every_frame(self):
        near = {"attack": {"health": "P:health", "min_damage": 10, "max_range_m": 2}}
        self.assertEqual(self.play(near, P=[100, 80, 80])[0], [])
        found, text, _ = self.play(near, P=[100, 80, self.MISSING, 80])
        self.assertEqual(found, ["ai_attack"])
        self.assertIn("farther away: P:health was missing at frame 2", text)
        for bad in (None, [1, None, 0], [float("nan"), 0, 0], "here", [1]):
            found, text, _ = self.play(near, P=[100, 80, 80], target=[[1, 0, 0], bad, [1, 0, 0]])
            self.assertEqual(found, ["ai_attack"], str(bad))
            self.assertIn("position at frame 1", text)

    def test_never_detected_needs_an_answer_on_every_frame(self):
        x = self.MISSING
        for seen in ([False] * 4, [None] * 4, ["", 0, None, False]):
            self.assertEqual(self.play(self.UNSEEN, G=seen)[0], [], str(seen))
        for seen, where in (([False, x, False, False], 1), ([False, False, False, x], 3), ([x] * 4, 1), ([False, float("nan"), False, False], 1)):
            found, text, _ = self.play(self.UNSEEN, G=seen)
            self.assertEqual(found, ["ai_detection"], str(seen))
            self.assertIn("G:enemy was", text)
            self.assertIn("at frame %d" % where, text)

    def test_one_sighting_is_enough(self):
        x, seen = self.MISSING, {"detection": {"key": "G:enemy"}}
        self.assertEqual(self.play(seen, G=[False, x, True, False])[0], [])
        self.assertEqual(self.play(self.UNSEEN, G=[False, False, True, False])[0], ["ai_detection"])
        self.assertEqual(self.play(seen, G=[False, x, False, False])[0], ["ai_detection"])
        named = {"detection": {"key": "G:enemy", "value": "Hero"}}
        self.assertEqual(self.play(named, G=[None, "Rat", "Hero"])[0], [])
        self.assertEqual(self.play(named, G=[None, "Rat", "Rat"])[0], ["ai_detection"])

    def test_what_it_knew_before_the_game_ran_is_not_judged(self):
        self.assertEqual(self.play(self.UNSEEN, G=["Hero", None, None])[0], [])

    def test_state(self):
        spec = {"state": {"key": "G:state", "value": "chase", "from_frame": 2}}
        self.assertEqual(self.play(spec, S=["idle", "idle", "chase", "chase"])[0], [])
        for state in (["idle", "idle", self.MISSING, "chase"], ["idle", "idle", None, "chase"], ["idle", "idle", "chase", float("nan")]):
            self.assertEqual(self.play(spec, S=state)[0], ["ai_state"], str(state))
        last = {"state": {"key": "G:state", "value": "chase", "from_frame": 3}}
        self.assertEqual(self.play(last, S=["idle", "idle", "idle", "chase"])[0], [], "from_frame may be the last frame")

    def test_chase_without_positions(self):
        spec, there = {"chase": {"min_progress_m": 1}}, [5, 0, 0]
        self.assertEqual(self.play(spec, enemy=[[0, 0, 0], None, [3, 0, 0]], target=[there] * 3)[0], [], "it got there")
        for enemy in ([None, [1, 0, 0], [3, 0, 0]], [[0, 0, 0], None, [0, 0, 0]], [[0, 0, 0], [float("inf"), 0, 0], [0, 0, 0]]):
            found, text, _ = self.play(spec, enemy=enemy, target=[there] * 3)
            self.assertEqual(found, ["ai_chase"], str(enemy))
            self.assertIn("position at frame", text)

    def test_a_recording_with_frames_missing_proves_nothing(self):
        found, text, _ = self.play(self.NEVER, frames=9, P=[100] * 5)
        self.assertEqual(found, ["ai_error"])
        self.assertIn("stops at frame 4 of 9", text)
        self.assertEqual(self.play(self.NEVER, P=[100] * 5, seen=[])[0], ["ai_error"])
        row = {"frame": 0, "enemy": [0, 0, 0], "target": [1, 0, 0], "values": {"P:health": 100}}
        for seen in ([row, dict(row, frame=2), dict(row, frame=3)], [row, row, dict(row, frame=2)], [row, None, dict(row, frame=2)],
                     [row, dict(row, frame=1, values=None), dict(row, frame=2)], [dict(row, frame=i) for i in range(4)]):
            self.assertEqual(self.play(self.NEVER, P=[100] * 3, seen=seen)[0], ["ai_error"], str(seen))

    def test_a_path_without_an_end_is_no_answer(self):
        plan = rules.plan_ai({"scene": "A", "enemy": "G", "frames": 1, "checks": {"pathfinding": False}})
        rows = [{"frame": i, "enemy": [0, 0], "target": [1, 0], "values": {}} for i in (0, 1)]
        self.assertEqual(kinds(rules.judge_ai(plan, {"runs": [{"trace": rows, "path": {"points": 3, "gap_m": None}}]})), ["ai_pathfinding"])

    def test_numbers_that_are_not_numbers_never_pass(self):
        for bad in (float("nan"), float("inf"), [1, float("nan")], 10 ** 400):
            for want in ({"op": "!=", "value": 1}, {"op": ">", "value": 1}, {"value": 1}, {"op": "has", "value": 1}):
                self.assertFalse(rules.matches(bad, want, 0), "%s %s" % (bad, want))


class Configs(unittest.TestCase):
    """Any wrong value anywhere in a config gives a ValueError that says so: never a traceback, never a run."""
    GOOD = {
        "gameplay": {"scene": "A", "adapter": "X", "timeout_seconds": 5, "seed": 1, "warmup_frames": 1, "steps": [
            {"name": "s", "kind": "damage", "do": "hurt", "args": {"n": 1}, "wait_frames": 1, "expect": [{"key": "hp", "op": "delta", "value": -1, "tolerance": 0}]},
            {"name": "t", "kind": "interaction", "input": "use", "hold_frames": 2, "value": [1, 0], "expect": [{"key": "A:b", "value": True}]}]},
        "travel": {"scene": "A", "player": "P", "change": {"B:gold": 2}, "steps": [
            {"name": "s", "to": "B", "call": "A:go", "preserve": ["B:gold"], "expect": {"C:d": 1}, "frames": 9, "stable_frames": 2, "tolerance": 0.1, "player_type": "P"}]},
        "ai": {"scene": "A", "adapter": "X", "enemy": "E", "target": "T", "frames": 9, "args": {}, "pixels_per_metre": 32, "checks": {
            "state": {"key": "s", "value": 1, "from_frame": 2}, "detection": {"key": "d", "expected": True}, "pathfinding": True,
            "chase": {"within_m": 1}, "attack": {"health": "h", "min_damage": 1}}}}
    BAD = [None, [], {}, "", 0, -1, 1.5, True, float("nan"), float("inf"), "x", [None], {"x": None}, [[]], 10 ** 400]

    def places(self, value, at=()):
        yield at
        for k in list(value) if isinstance(value, dict) else range(len(value)) if isinstance(value, list) else ():
            yield from self.places(value[k], at + (k,))

    def test_every_wrong_value_is_a_config_error(self):
        for check, good in self.GOOD.items():
            plan = rules.CHECKS[check][0]
            plan(copy.deepcopy(good))
            refused = 0
            for at in self.places(good):
                for bad in self.BAD:
                    cfg = copy.deepcopy(good)
                    if at:
                        spot = cfg
                        for k in at[:-1]:
                            spot = spot[k]
                        spot[at[-1]] = bad
                    else:
                        cfg = bad
                    try:
                        plan(copy.deepcopy(cfg))
                    except ValueError as exc:
                        self.assertTrue(str(exc))
                        refused += 1
                    if isinstance(bad, float) and bad != 1.5:
                        with self.assertRaises(ValueError, msg="%s %s %s" % (check, at, bad)):
                            plan(copy.deepcopy(cfg))
            self.assertGreater(refused, 100)

    def test_errors_name_the_setting(self):
        for check, change, word in (("ai", {"frames": "many"}, "frames"), ("ai", {"adapter": 3}, "adapter"), ("gameplay", {"steps": [3]}, "steps[0]"),
                                    ("gameplay", {"steps": {}}, "steps"), ("travel", {"change": {"B:gold": float("inf")}}, "change.B:gold"), ("travel", {"scene": 4}, "scene")):
            with self.assertRaises(ValueError) as caught:
                rules.CHECKS[check][0](dict(copy.deepcopy(self.GOOD[check]), **change))
            self.assertIn(word, str(caught.exception))

    def test_nothing_is_played_and_nothing_passes(self):
        def never(plan):
            raise AssertionError("played")
        for cfg in (None, [], "x", 3, {}, {"scene": "A", "checks": {}}):
            with tempfile.TemporaryDirectory() as folder, contextlib.redirect_stdout(io.StringIO()) as said:
                out = os.path.join(folder, "ai.md")
                self.assertEqual(rules.run("ai", folder, cfg, never, out), 2)
                with open(out[:-3] + ".json", encoding="utf-8") as fh:
                    self.assertEqual([f["check"] for f in json.load(fh)["findings"]], ["ai_config"])
            self.assertIn("NOT RUN", said.getvalue())

    def test_a_missing_file_is_a_config_error_and_a_bug_is_not(self):
        with tempfile.TemporaryDirectory() as folder, contextlib.redirect_stdout(io.StringIO()):
            out = os.path.join(folder, "ai.md")
            self.assertEqual(rules.run("ai", folder, self.GOOD["ai"], None, out, missing=lambda cfg, scenes: "no scene %s" % scenes[0]), 2)

            def broken(plan):
                raise KeyError("a bug")
            with self.assertRaises(KeyError):
                rules.run("ai", folder, self.GOOD["ai"], broken, out)


if __name__ == "__main__":
    unittest.main()
