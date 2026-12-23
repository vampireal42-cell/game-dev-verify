"""Runs the gv-unreal checks on unreal/Example and checks that each planted bug is still found.
Needs Unreal (skipped without it): python tests/unreal/test_example.py. About a minute."""
import importlib
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..", "..")
EXAMPLE = os.path.join(ROOT, "unreal", "Example")
sys.path.insert(0, os.path.join(ROOT, "bin"))
gvx = importlib.import_module("gv-unreal")
UNREAL, _ = gvx.find_unreal(EXAMPLE)


@unittest.skipUnless(UNREAL, "no Unreal editor found")
class UnrealExample(unittest.TestCase):
    def run_check(self, *args):
        rc = gvx.main(["--project", EXAMPLE] + list(args))
        data = json.load(open(os.path.join(EXAMPLE, "reports", "gv", args[0] + ".json"), encoding="utf-8"))
        return rc, data["findings"]

    def test_load_finds_each_planted_bug(self):
        rc, found = self.run_check("load")
        self.assertEqual(rc, 1)
        for check, text in [("load_missing_reference", "BP_Base"), ("load_missing_class", "BP_Door"),
                            ("load_missing_reference", "M_Base"), ("load_missing_reference", "SM_Rock"), ("load_empty_mesh", "L_Yard")]:
            self.assertTrue(any(f["check"] == check and text in f["text"] for f in found), "no %s about %s in %s" % (check, text, [f["text"] for f in found]))
        for clean in ("BP_Lamp", "L_Clean", "M_Fine", "SM_Crate"):
            self.assertEqual([f["text"] for f in found if clean in f["node"]], [], "%s should be clean" % clean)

    def expect(self, args, wanted, clean=()):
        rc, found = self.run_check(*args)
        self.assertEqual(rc, 1, "%s should fail on its example" % args[0])
        for check, text in wanted:
            self.assertTrue(any(f["check"] == check and text in f["text"] for f in found), "%s: no %s about %s in %s" % (args[0], check, text, [f["text"] for f in found]))
        for name in clean:
            self.assertEqual([f["text"] for f in found if f["level"] != "note" and name in f.get("node", "")], [], "%s should be clean" % name)

    def test_input(self):
        self.expect(["input"], [("input_unbound", "IA_Dash"), ("input_shared", "SpaceBar"), ("input_no_gamepad", "IA_Interact"), ("input_no_remap", "")],
                    clean=["IA_Move"])

    def test_assets(self):
        self.expect(["assets", "verify/assets.json"], [("model_pivot", "barrel"), ("model_size", "made in metres"), ("model_upright", "fence_pole"),
                                                       ("texture_pixel_art", "hero"), ("texture_grid", "hero"), ("texture_size", "ground"),
                                                       ("credits_missing", "barrel"), ("credits_ai_blank", "crate")],
                    clean=["/bark"])

    def test_level(self):
        self.expect(["level", "verify/level.json"], [("reach", "Goal_Vault"), ("door_clearance", "medium"), ("stuck", "Goal_Buried"), ("budget", "shadow lights")],
                    clean=["Goal_Field"])
        rc, found = self.run_check("level", "verify/level.json")
        self.assertFalse(any(f["check"] == "door_clearance" and "small (" in f["text"] for f in found), "the small body fits through the gate")

    def test_budget_cannot_hide_missing_level_markers(self):
        self.expect(["level", "../../tests/unreal/level_coverage.json"],
                    [("level_missing_marker", "MissingGoal_"), ("level_missing_marker", "MissingDoor_")])

    def test_audio(self):
        self.expect(["audio", "verify/audio.json"], [("peak", "click"), ("loudness", "hum"), ("audio_bus", "click"), ("audio_unused", "old_jingle"),
                                                     ("audio_heard_everywhere", "Hum_Generator"), ("audio_range", "Door_Creak")],
                    clean=["Fountain", "door_open"])

    def test_anim(self):
        self.expect(["anim", "verify/anim.json"], [("anim_loop_snap", "heroWave"), ("anim_wrong_skeleton", "heroJump")])
        rc, found = self.run_check("anim", "verify/anim.json")
        self.assertEqual([f["text"] for f in found if f["level"] != "note" and ("heroIdle" in f["text"] or "heroWalk" in f["text"])], [], "Idle and Walk loop cleanly")

    def test_ui(self):
        self.expect(["ui", "verify/ui.json"], [("text_cut", "Options and accessibility"), ("font_size", "Press A"), ("contrast", "v0.1"),
                                               ("offscreen", "Btn_Credits"), ("focus_unreachable", "Btn_Secret"), ("focus_start", "")],
                    clean=["Btn_Play", "Btn_Quit", "Title"])

    def test_save(self):
        self.expect(["save", "verify/save.json"], [("save_lost_value", "Game:Health"), ("save_lost_value", "Chest_1:Opened")])
        rc, found = self.run_check("save", "verify/save.json")
        self.assertFalse(any("Gold" in f["text"] or "Chest_2" in f["text"] for f in found), "Gold and Chest_2 round-trip")

    def test_monkey(self):
        self.expect(["monkey", "verify/monkey.json"], [("monkey_error", "Accessed None")])
        self.assertTrue(os.path.isfile(os.path.join(EXAMPLE, "reports", "gv", "monkey", "L_Play_seed1.json")), "each run is saved as a replay")

    def test_determinism(self):
        self.expect(["determinism", "verify/determinism.json"], [("determinism_split", "Leaf")])

    def test_replay(self):
        self.expect(["replay", "verify/replay.json"], [("replay_diverged", "walk.json")])

    def test_bot(self):
        self.expect(["bot", "verify/bot.json"], [("bot_stuck", "Goal_B_Pen")], clean=["Goal_A_Corner"])

    def test_healthy_network_abilities_and_travel(self):
        # Keep the working portions of the same scenarios and verify a clean exit for each.
        saved = os.path.join(EXAMPLE, "Saved")
        os.makedirs(saved, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=saved) as folder:
            for command in ("travel", "gas", "dedicated"):
                with self.subTest(command=command):
                    with open(os.path.join(EXAMPLE, "verify", command + ".json"), encoding="utf-8") as fh:
                        cfg = json.load(fh)
                    if command == "travel":
                        cfg.pop("change")
                        cfg["steps"][1].pop("preserve")
                    elif command == "gas":
                        cfg["runs"] = cfg["runs"][:1]
                    else:
                        for step in cfg["steps"]:
                            step["expect"].pop("round")
                        cfg["steps"][1]["client"] = "client1"
                    path = os.path.join(folder, command + ".json")
                    with open(path, "w", encoding="utf-8") as fh:
                        json.dump(cfg, fh)
                    rc, found = self.run_check(command, os.path.relpath(path, EXAMPLE))
                    self.assertEqual((rc, found), (0, []))

    def check_batch(self, config, packaged, planted):
        args = ["gas_batch", config]
        if packaged:
            args += ["--exe", os.environ["GV_GAS_EXE"]]
        rc, found = self.run_check(*args)
        self.assertEqual(rc, int(planted), found)
        wanted = [("gas_batch_prediction", "late sibling"), ("gas_batch_chain", "missing follow up")]
        self.assertCountEqual([(f["check"], f["node"]) for f in found], wanted if planted else [])
        with open(os.path.join(EXAMPLE, "reports", "gv", "gas_batch.json"), encoding="utf-8") as fh:
            data = json.load(fh)
        self.assertEqual(data["mode"], "packaged" if packaged else "PIE")
        host, client = (data["evidence"][peer] for peer in ("host", "client"))
        self.assertEqual(host["pid"] != client["pid"], packaged)
        self.assertEqual(host["player"], client["player"])
        self.assertEqual((host["cooked"], client["cooked"]), (packaged, packaged))
        events = client["events"]
        self.assertEqual(len(events), 10 if planted else 8)
        self.assertEqual(len({e["key"] for e in events}), len(events))
        root, link, end = events[3:6]
        self.assertEqual(link["base"], root["key"])
        self.assertEqual(end["base"], root["key"])
        self.assertEqual(end["parent"], link["key"])
        self.assertEqual(events[7]["base"], events[6]["key"])
        self.assertEqual([i for i, e in enumerate(events) if "rejected" in e], [2, 6, 7])
        self.assertCountEqual([e["key"] for e in host["events"]],
                              [e["key"] for e in events if "rejected" not in e])
        mana = "attribute:GVSampleStats.Mana"
        self.assertEqual(client["immediate"][mana], 10 if planted else 20)
        for peer in (host, client):
            self.assertEqual(peer["before"][mana], 100)
            self.assertEqual([s[mana] for s in peer["history"]], [34 if planted else 54] * 5)

    def exercise_batches(self, packaged):
        self.check_batch("verify/gas_batch.json", packaged, True)
        with open(os.path.join(EXAMPLE, "verify", "gas_batch.json"), encoding="utf-8") as fh:
            cfg = json.load(fh)
        cfg["casts"] = cfg["casts"][:8]
        with tempfile.TemporaryDirectory(dir=os.path.join(EXAMPLE, "Saved")) as folder:
            path = os.path.join(folder, "clean.json")
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(cfg, fh)
            self.check_batch(os.path.relpath(path, EXAMPLE), packaged, False)

    def test_gas_batch(self):
        self.exercise_batches(False)

    @unittest.skipUnless(os.environ.get("GV_GAS_EXE"), "set GV_GAS_EXE to the packaged Development binary")
    def test_packaged_gas_batch(self):
        self.exercise_batches(True)

    def test_gas_prediction(self):
        rc, found = self.run_check("gas_prediction", "verify/gas_prediction.json")
        self.assertEqual(rc, 1)
        self.assertCountEqual([(f["check"], f["node"]) for f in found],
                              [("gas_prediction", "missing local cost"), ("gas_reconciliation", "charged twice"),
                               ("gas_rollback", "stale pending tag")])
        with open(os.path.join(EXAMPLE, "reports", "gv", "gas_prediction.json"), encoding="utf-8") as fh:
            data = json.load(fh)
        self.assertEqual(data["count"], 6)
        steps = data["steps"]
        self.assertEqual([s["passed"] for s in steps], [True, True, True, False, False, False])
        self.assertEqual(len({s["events"]["client_key"] for s in steps}), 6)
        self.assertEqual(len({s["player_id"] for s in steps}), 1)
        for s in steps:
            initial, final = s["initial_events"], s["events"]
            self.assertGreater(initial["client_key"], 0)
            self.assertEqual(initial["client_key"], final["client_key"])
            self.assertEqual(s["before"]["host"], s["immediate"]["host"])
            self.assertFalse(initial["server_commits"] or initial["caught_up"] or initial["rejected"])
            if s["step"]["outcome"] == "accept":
                self.assertEqual(final["client_key"], final["server_key"])
                self.assertEqual(final["server_commits"], 1)
                self.assertTrue(final["caught_up"] and not final["rejected"])
                self.assertGreater(s["event_frames"]["server_commits"], 0)
            else:
                self.assertTrue(final["rejected"])
                self.assertEqual(final["server_commits"], 0)
                self.assertGreater(s["event_frames"]["rejected"], 0)
        mana = "attribute:GVSampleStats.Mana"
        for step, expected in zip(steps[:3], [(100, 90, 90), (90, 80, 84), (84, 74, 84)]):
            actual = tuple(step[phase]["client"][mana] for phase in ("before", "immediate", "observed"))
            self.assertEqual(actual, expected)
            self.assertEqual(step["observed"]["host"], step["observed"]["client"])
        self.assertEqual(steps[3]["immediate"]["client"], steps[3]["before"]["client"])
        self.assertEqual(steps[4]["observed"]["host"][mana], steps[4]["before"]["host"][mana] - 20)
        tag = "tag:GameDevVerify.Prediction.Pending"
        self.assertEqual(steps[5]["observed"]["client"][tag], 1)
        self.assertEqual(steps[5]["observed"]["host"][tag], 0)

    def test_healthy_gas_prediction(self):
        with open(os.path.join(EXAMPLE, "verify", "gas_prediction.json"), encoding="utf-8") as fh:
            cfg = json.load(fh)
        cfg["steps"] = cfg["steps"][:3]
        cfg["network"] = {"latency_ms": 25, "jitter_ms": 5}
        saved = os.path.join(EXAMPLE, "Saved")
        os.makedirs(saved, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=saved) as folder:
            path = os.path.join(folder, "prediction.json")
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(cfg, fh)
            rc, found = self.run_check("gas_prediction", os.path.relpath(path, EXAMPLE))
            self.assertEqual((rc, found), (0, []))

    def test_travel(self):
        rc, found = self.run_check("travel", "verify/travel.json")
        self.assertEqual(rc, 1)
        self.assertCountEqual([(f["check"], f["node"]) for f in found],
                              [("travel_persistence", "Game:Gold"), ("travel_persistence", "Chest_1:Opened")])
        with open(os.path.join(EXAMPLE, "reports", "gv", "travel.json"), encoding="utf-8") as fh:
            data = json.load(fh)
        there, back = data["steps"]
        self.assertTrue(there["passed"])
        self.assertEqual(there["actual_map"], "/Game/Maps/L_Coop")
        self.assertEqual(back["actual_map"], "/Game/Maps/L_Save")
        self.assertTrue(there["possessed"] and back["possessed"])
        self.assertEqual(data["initial"], {"Game:Gold": 100, "Chest_1:Opened": False})
        self.assertEqual(data["changed"], {"Game:Gold": 250, "Chest_1:Opened": True})
        self.assertEqual(back["observed"], dict(data["initial"], **{"Chest_2:Opened": False}))

    def test_gas(self):
        rc, found = self.run_check("gas", "verify/gas.json")
        self.assertEqual(rc, 1)
        self.assertCountEqual([f["check"] for f in found],
                              ["gas_activation", "gas_attribute", "gas_cooldown", "gas_tag", "gas_stacks"])
        with open(os.path.join(EXAMPLE, "reports", "gv", "gas.json"), encoding="utf-8") as fh:
            data = json.load(fh)
        self.assertEqual(data["count"], 25)
        good = [row for row in data["assertions"] if row["run"] == "blast"]
        self.assertEqual(len(good), 18)
        self.assertTrue(all(row["passed"] for row in good))
        self.assertEqual([row["actual"] for row in good if row["key"] == "activated"], [True, False, True, False])
        mana = [row["actual"] for row in good if row["kind"] == "attribute"]
        self.assertEqual(mana, [20, 10, 10, 0, 0])
        self.assertTrue(all(row["run"] == "broken blast" for row in data["assertions"] if not row["passed"]))

    def test_dedicated(self):
        rc, found = self.run_check("dedicated", "verify/dedicated.json")
        self.assertEqual(rc, 1)
        self.assertCountEqual([f["check"] for f in found], ["dedicated_late_join", "dedicated_reconnect"])
        with open(os.path.join(EXAMPLE, "reports", "gv", "dedicated.json"), encoding="utf-8") as fh:
            join, back = json.load(fh)["steps"]
        self.assertEqual(set(join["previous_ids"]), {"client1"})
        self.assertEqual(join["player_ids"], back["previous_ids"])
        self.assertEqual(join["slots"], back["slots"])
        self.assertEqual(back["absent_ids"], {"client1": join["player_ids"]["client1"]})
        for step, key, value in [(join, "visible", True), (back, "x_metres", 5)]:
            self.assertEqual(set(step["errors"]), {"round"})
            self.assertNotEqual(step["before"][key], value)
            self.assertEqual(step["before_join"][key], value)
            self.assertEqual(set(step["observed"]), {"host", "client1", "client2"})
            for peer, state in step["observed"].items():
                self.assertEqual(state[key], value)
                self.assertEqual(set(step["rosters"][peer]), set(step["player_ids"].values()))
            self.assertTrue(all(not p["local"] for p in step["rosters"]["host"].values()))

    def test_multiplayer(self):
        rc, found = self.run_check("multiplayer", "verify/multiplayer.json")
        self.assertEqual(rc, 1)
        expected = {"multiplayer_replication": "paint never replicated", "multiplayer_rpc": "wrong RPC payload",
                    "multiplayer_authority": "client writes protected flag", "multiplayer_player_sync": "remote pawn drift",
                    "multiplayer_desync": "stale box transform"}
        self.assertCountEqual([(f["check"], f["node"]) for f in found],
                              list(expected.items()) + [("multiplayer_authority", "server accepts rename after roster lock"),
                                                         ("multiplayer_rpc", "wrong player loses the HUD for a moment")])
        with open(os.path.join(EXAMPLE, "reports", "gv", "multiplayer.json"), encoding="utf-8") as fh:
            data = json.load(fh)
        self.assertEqual(data["count"], 15)
        self.assertEqual(len(set(data["player_ids"].values())), 3)
        steps = {s["step"]["name"]: s for s in data["steps"]}
        for name in ("joined", "show box", "server owns box", "rename on server", "its own player gets the HUD back", "only owner loses HUD",
                     "roster after rename", "box aligned"):
            self.assertTrue(steps[name]["passed"], steps[name])
        self.assertEqual(steps["rename on server"]["observed"]["host"], "RunnerOne")
        self.assertEqual(steps["only owner loses HUD"]["observed"], {"host": True, "client1": False, "client2": True})
        leak = steps["wrong player loses the HUD for a moment"]
        self.assertIn("client1 also changed has_hud", leak["reason"])
        self.assertLess(leak["frame"], 20, "caught while it lasted, not in the last frames")
        self.assertEqual(steps["client writes protected flag"]["frame"], 0)
        self.assertEqual(steps["server accepts rename after roster lock"]["observed"]["host"]["value"], "AfterLock")
        self.assertIn("client2", steps["remote pawn drift"]["reason"])
        self.assertIn("client2", steps["stale box transform"]["reason"])

    def test_ai(self):
        rc, found = self.run_check("ai", "verify/ai.json")
        self.assertEqual(rc, 1)
        expected = {"ai_behavior_tree": "stopped tree", "ai_detection": "short sight",
                    "ai_pathfinding": "sealed pen", "ai_chase": "frozen guard",
                    "ai_attack": "melee from across the room"}
        self.assertCountEqual([(f["check"], f["node"]) for f in found],
                              list(expected.items()) + [("ai_behavior_tree", "wrong running tree")])
        for f in found:
            self.assertEqual(f["level"], "fail")
        with open(os.path.join(EXAMPLE, "reports", "gv", "ai.json"), encoding="utf-8") as fh:
            data = json.load(fh)
        self.assertEqual(data["count"], 15)
        results = {(r["run"], r["kind"]): r for r in data["assertions"]}
        self.assertTrue(results["/Game/AI/BT_Guard", "behavior_tree"]["passed"])
        self.assertEqual(results["working guard", "behavior_tree"]["actual_asset"], "/Game/AI/BT_Guard")
        switched = results["wrong running tree", "behavior_tree"]
        self.assertFalse(switched["passed"])
        self.assertEqual(switched["expected"]["asset"], "/Game/AI/BT_Guard")
        self.assertEqual(switched["actual_asset"], "/Game/AI/Alternate/BT_Guard")
        self.assertEqual(switched["frame"], 30)
        for check in expected:
            self.assertTrue(results["working guard", check[3:]]["passed"])
        hit = results["working guard", "attack"]["hits"][0]
        self.assertEqual(hit["damage"], 15)
        self.assertLessEqual(hit["range_m"], 1.5)
        self.assertIn("partial", results["sealed pen", "pathfinding"]["detail"])
        self.assertTrue(results["sealed pen", "detection"]["passed"])
        self.assertEqual(results["sealed pen", "attack"]["hits"], [])
        self.assertIsNone(results["sealed pen", "detection"]["first_seen_frame"])
        self.assertGreaterEqual(results["working guard", "chase"]["best_progress_m"], 5)

    def test_blueprint(self):
        rc, found = self.run_check("blueprint", "verify/blueprint.json")
        self.assertEqual(rc, 1)
        expected = {"blueprint_unconnected": "PrintString", "blueprint_unreachable_event": "Forgotten",
                    "blueprint_interface": "BPI_Use.Interact"}
        self.assertCountEqual([f["check"] for f in found], expected)
        for f in found:
            self.assertIn("BP_Broken", f["node"])
            self.assertEqual(f["level"], "fail")
            self.assertIn(expected[f["check"]], f["text"])
        with open(os.path.join(EXAMPLE, "reports", "gv", "blueprint.json"), encoding="utf-8") as fh:
            report = json.load(fh)
        self.assertEqual(report["count"], 8)
        self.assertIn("BP_Game", str(report["lines"]))
        self.assertIn("BP_Working", str(report["lines"]))
        self.assertIn("BP_Hero", str(report["lines"]))

    def test_gameplay_controls_without_an_adapter(self):
        rc, found = self.run_check("gameplay", "../../tests/unreal/gameplay_controls.json")
        self.assertEqual(rc, 0, found)
        self.assertEqual(found, [])

    def test_gameplay(self):
        rc, found = self.run_check("gameplay", "verify/gameplay.json")
        self.assertEqual(rc, 1)
        expected = {"combat": "burst fire", "damage": "armoured hit", "inventory": "repeat pickup",
                    "interaction": "interact button", "objective": "repeat reward"}
        self.assertEqual(len(found), len(expected), found)
        for kind, step in expected.items():
            self.assertTrue(any(f["check"] == "gameplay_" + kind and step in f["text"] for f in found), found)
        with open(os.path.join(EXAMPLE, "reports", "gv", "gameplay.json"), encoding="utf-8") as fh:
            data = json.load(fh)
        self.assertEqual(data["count"], len(data["assertions"]))
        clean = [a for a in data["assertions"] if a["run"] == "clear the room"]
        self.assertEqual({a["kind"] for a in clean}, set(expected))
        self.assertTrue(all(a["passed"] for a in clean), clean)
        self.assertEqual({a["step"] for a in data["assertions"] if not a["passed"]}, set(expected.values()))

    def test_bot_checks_every_selector_and_pending_effect(self):
        self.expect(["bot", "../../tests/unreal/bot_coverage.json"],
                    [("bot_missing", "Goal_DoesNotExist"), ("bot_missing", "MissingPrefix_"),
                     ("bot_timeout", "Lamp_A.PointLightComponent.intensity")])

    def test_physics(self):
        self.expect(["physics", "verify/physics.json"], [("physics_fell", "Crate_OnLid"), ("physics_explosion", "Crate_Stack"), ("physics_tunnel", "Wall_Thin")],
                    clean=["Crate_Resting", "Wall_Thick"])

    def test_shots(self):
        self.expect(["shots", "verify/shots.json"], [("shot_changed", "yard")])
        self.assertTrue(os.path.isfile(os.path.join(EXAMPLE, "reports", "gv", "shots", "yard_compare.png")), "a compare sheet for the changed shot")

    def test_measure(self):
        rc, _ = self.run_check("measure")
        self.assertEqual(rc, 0)
        data = json.load(open(os.path.join(EXAMPLE, "reports", "gv", "measure.json"), encoding="utf-8"))
        hero = [b for b in data["bodies"] if b["blueprint"] == "/Game/Play/BP_Hero"][0]
        self.assertEqual((hero["radius"], hero["height"], hero["numbers"]["walk_speed"]), (0.34, 1.76, 4.5))
        self.assertIn("/Game/Maps/L_Play", hero["pawn_in"])
        self.assertEqual(data["markers"]["/Game/Maps/L_Level"]["prefixes"]["Goal_"][:1], ["Goal_Buried"])
        self.assertIn("Cam_Yard", data["markers"]["/Game/Maps/L_Shots"]["cameras"])
        self.assertIn({"blueprint": "/Game/Play/BP_Game", "functions": ["LoadGame", "SaveGame"]}, data["saves"]["functions"])
        self.assertEqual(data["saves"]["save_games"][0]["variables"], ["Gold", "Health"])
        self.assertIn({"action": "/Game/Input/IA_Move", "value": "AXIS2D"}, data["input"]["actions"])

    def test_project_tests_run(self):
        rc, found = self.run_check("test")
        self.assertEqual(rc, 0, found)


TOOLSET = "gv_unreal.toolset.GameDevVerifyToolset"


def has_toolsets():
    """Unreal 5.9's Toolset Registry and MCP server (the GameDevVerify toolset needs both)."""
    engine = os.path.dirname(os.path.dirname(os.path.dirname(UNREAL))) if UNREAL else ""  # Engine/Binaries/Win64/UnrealEditor-Cmd.exe
    return all(os.path.isdir(os.path.join(engine, "Plugins", "Experimental", p)) for p in ("ToolsetRegistry", "ModelContextProtocol"))


class Mcp:
    """The least of an MCP client over streamable HTTP: what Claude Code does with Unreal MCP."""

    def __init__(self, url):
        self.url, self.sid, self.n = url, None, 0
        self.post({"method": "initialize", "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "gv-test", "version": "1"}}})
        self.post({"method": "notifications/initialized"}, notify=True)

    def post(self, body, notify=False):
        body = dict(body, jsonrpc="2.0")
        if not notify:
            self.n += 1
            body["id"] = self.n
        headers = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
        if self.sid:
            headers["Mcp-Session-Id"] = self.sid
        with urllib.request.urlopen(urllib.request.Request(self.url, json.dumps(body).encode(), headers), timeout=900) as r:
            self.sid = r.headers.get("Mcp-Session-Id") or self.sid
            text = r.read().decode("utf-8", "replace")
        if text.strip() and not text.lstrip().startswith("{"):
            text = [l[5:].strip() for l in text.splitlines() if l.startswith("data:")][-1]
        return json.loads(text) if text.strip() else None

    def tool(self, name, **arguments):
        res = self.post({"method": "tools/call", "params": {"name": "call_tool", "arguments": {"toolset_name": TOOLSET, "tool_name": name, "arguments": arguments}}})["result"]
        if res.get("isError"):
            raise AssertionError(res["content"][0]["text"])
        return json.loads(res["structuredContent"]["returnValue"]) if name != "read_report" else res["structuredContent"]["returnValue"]


@unittest.skipUnless(UNREAL and has_toolsets(), "no Unreal 5.9 editor (Toolset Registry, Unreal MCP)")
class UnrealToolset(unittest.TestCase):
    """The GameDevVerify toolset in an open editor, called through Unreal's own MCP server. About two minutes."""

    @classmethod
    def setUpClass(cls):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        editor = os.path.join(os.path.dirname(UNREAL), "UnrealEditor" + (".exe" if UNREAL.endswith(".exe") else ""))
        log = os.path.join(EXAMPLE, "Saved", "Logs", "gv-toolset-test.log")
        cls.proc = subprocess.Popen([editor, os.path.abspath(os.path.join(EXAMPLE, "Example.uproject")), "-RenderOffscreen", "-nosplash", "-nosound",
                                     "-NoLiveCoding", "-ExecCmds=ModelContextProtocol.StartServer %d" % port, "-abslog=" + log],
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        cls.mcp, deadline = None, time.time() + 600
        while time.time() < deadline and cls.proc.poll() is None:
            time.sleep(3)
            try:
                mcp = Mcp("http://127.0.0.1:%d/mcp" % port)
                listed = mcp.post({"method": "tools/call", "params": {"name": "list_toolsets", "arguments": {}}})
                if TOOLSET in json.dumps(listed):
                    cls.mcp = mcp
                    break
            except OSError:
                pass

    @classmethod
    def tearDownClass(cls):
        gvx.gv.stop_tree(cls.proc)

    def setUp(self):
        self.assertIsNotNone(self.mcp, "the editor's MCP server never offered the GameDevVerify toolset")

    def test_list_checks(self):
        listed = self.mcp.tool("list_checks")
        self.assertIn("ui", [c["check"] for c in listed["checks"]])
        self.assertIn("gameplay", [c["check"] for c in listed["checks"]])
        self.assertIn("blueprint", [c["check"] for c in listed["checks"]])
        self.assertIn("ai", [c["check"] for c in listed["checks"]])
        self.assertIn("multiplayer", [c["check"] for c in listed["checks"]])
        self.assertIn("dedicated", [c["check"] for c in listed["checks"]])
        self.assertIn("gas", [c["check"] for c in listed["checks"]])
        self.assertIn("travel", [c["check"] for c in listed["checks"]])
        self.assertIn("gas_prediction", [c["check"] for c in listed["checks"]])
        self.assertIn("gas_batch", [c["check"] for c in listed["checks"]])
        self.assertIn("verify/ui.json", listed["configs"])

    def test_run_check_in_the_open_editor(self):
        res = self.mcp.tool("run_check", check="ui", config="verify/ui.json")
        self.assertEqual(res["exit"], 1, res)
        self.assertTrue(any(f["check"] == "focus_unreachable" and "Btn_Secret" in f["text"] for f in res["findings"]), res)
        self.assertIn("focus_unreachable", self.mcp.tool("read_report", check="ui"))
        res = self.mcp.tool("run_check", check="replay", config="verify/replay.json")  # a play check: fixed 1/60 s frames
        self.assertTrue(any(f["check"] == "replay_diverged" and "Player" in f["text"] for f in res["findings"]), res)

    def test_unknown_check_is_not_run(self):
        self.assertEqual(self.mcp.tool("run_check", check="nope")["exit"], 2)


if __name__ == "__main__":
    unittest.main()
