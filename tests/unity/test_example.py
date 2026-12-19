"""Runs every gv-unity check on unity/Example and checks that each planted bug is still found.
Needs Unity (skipped without one): python tests/unity/test_example.py. About a minute."""
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..", "..")
EXAMPLE = os.path.join(ROOT, "unity", "Example")
sys.path.insert(0, os.path.join(ROOT, "bin"))
import importlib  # noqa: E402

gvu = importlib.import_module("gv-unity")
UNITY, _ = gvu.find_unity(EXAMPLE)

# check -> the findings its example must produce: (check id, text that must appear in one of them)
EXPECTED = {
    "load": [("load_missing_script", "OldSwitch"), ("load_missing_script", "Relic.prefab"), ("load_missing_reference", "Signpost"),
             ("load_missing_shader", "Lost.mat"), ("load_error", "speed must be positive")],
    "physics verify/physics.json": [("physics_fell", "LostCrate"), ("physics_explosion", "StuckCrate"), ("physics_tunnel", "ThinFence")],
    "ui verify/ui.json": [("offscreen", "Credits"), ("text_cut", "Tip"), ("overlap", "Score"), ("font_size", "FinePrint"),
                          ("contrast", "FinePrint"), ("focus_unreachable", "Secret"), ("pseudo_text_cut", "Tip")],
    "input": [("input_unbound", "Dash"), ("input_no_gamepad", "Interact"), ("input_shared", "space"), ("input_missing", "Crouch"),
              ("input_missing", "Player/Sprint"), ("input_no_remap", "")],
    "level verify/level.json": [("reach", "Goal_Vault"), ("door_clearance", "medium"), ("stuck", "Goal_Buried"), ("budget", "shadow lights")],
    "anim": [("anim_unreachable_state", "Wave"), ("anim_param_missing", "'Jump'"), ("anim_loop_snap", "Walk"), ("anim_no_receiver", "Land()"),
             ("anim_broken_binding", "ArmR"), ("anim_param_unknown", "Play(\"Run\")"), ("anim_param_unknown", "SetTrigger(\"Attack\")")],
    "save verify/save.json": [("save_lost_value", "GameState.gold")],
    "shots verify/shots.json": [("shot_changed", "courtyard")],
    "assets verify/assets.json": [("model_pivot", "barrel.obj"), ("model_size", "centimetres"), ("model_upright", "fence_pole"),
                                  ("texture_pixel_art", "hero.png"), ("texture_grid", "hero.png"), ("texture_size", "ground.png"),
                                  ("credits_missing", "barrel.obj"), ("credits_ai_blank", "crate.obj"), ("model_collision", "barrel.obj")],
    "audio verify/audio.json": [("audio_unused", "old_jingle"), ("audio_heard_everywhere", "Generator"), ("audio_range", "Tick"),
                                ("audio_bus", "MenuClick"), ("loudness", "click.wav"), ("peak", "click.wav"), ("loudness", "hum.wav")],
    "monkey verify/monkey.json": [("monkey_error", "Runner.cs:37")],
    "determinism verify/determinism.json": [("determinism_split", "Leaf")],
    "replay verify/replay.json": [("replay_diverged", "Player ends")],
    "bot verify/bot.json": [("bot_stuck", "Goal_B_Pen"), ("bot_no_effect", "GoalLamp.visits")],
    "physics verify/physics2d.json": [("physics_fell", "Ball_NoFloor"), ("physics_explosion", "Crate_InGround"), ("physics_tunnel", "Floor_Thin")],
    "bot verify/bot2d.json": [("bot_stuck", "Goal_2")],
    "test": [("test_failed", "NoisyStartsWithAPositiveSpeed")],
}
# Clean things that must stay clean.
NOT_EXPECTED = {
    "load": ["Clean.unity", "Crate.prefab", "Fine.mat"],
    "physics verify/physics.json": ["RestingCrate", "StoneWall"],
    "physics verify/physics2d.json": ["Crate_Resting", "Ground"],
    "bot verify/bot2d.json": ["Goal_1"],
    "ui verify/ui.json": ["Title", "Box/Play"],
    "level verify/level.json": ["Goal_Field: can't", "small ("],
    "anim": ["Idle loops", "Footstep", "\"Speed\""],
    "shots verify/shots.json": ["menu:"],
    "assets verify/assets.json": ["crate.obj has", "crate.obj is", "bark.png"],
    "audio verify/audio.json": ["door_open.wav", "Door"],
    "determinism verify/determinism.json": ["Crate is"],
    "save verify/save.json": ["GameState.health", "Player:position", "Chest_1", "Chest_2"],
}


@unittest.skipUnless(UNITY, "no Unity editor found")
class UnityExample(unittest.TestCase):
    def test_each_planted_bug_is_found(self):
        for spec, wanted in EXPECTED.items():
            parts = spec.split()
            rc = gvu.main(["--project", EXAMPLE] + parts)
            self.assertEqual(rc, 1, "%s should fail on its example (exit %d)" % (spec, rc))
            data = json.load(open(os.path.join(EXAMPLE, "reports", "gv", parts[0] + ".json"), encoding="utf-8"))
            found = data["findings"]
            for check, text in wanted:
                self.assertTrue(any(f["check"] == check and text in f["text"] for f in found),
                                "%s: no %s finding mentioning '%s' in %s" % (spec, check, text, [f["text"] for f in found]))
            for clean in NOT_EXPECTED.get(spec, []):
                # The finding's own node or asset, not a mention ("reached from Menu/Box/Play").
                bad = [f["text"] for f in found if f["level"] != "note" and (clean in f.get("node", "") or f["text"].startswith("Assets/" + clean)
                       or ("/" + clean) in f["text"].split(":")[0])]
                self.assertEqual(bad, [], "%s: %s should be clean" % (spec, clean))


if __name__ == "__main__":
    unittest.main()
