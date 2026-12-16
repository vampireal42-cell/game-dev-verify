---
name: gv-anim
description: Check a character's animations with godot-verify (held items in the hand and out of the body, feet on the floor and not sliding, footstep events, loops, snaps, AnimationTree states, the rig) and show render sheets of the worst frames. Use after adding or retargeting clips, attaching a held item, changing an AnimationTree, or animation done in code (IK, procedural).
---

1. Find or write the config (usually `verify/anim.json`; `examples/anim/anim.json` in godot-verify is a working one). Measure, don't guess:
   - `feet[].sole`: at rest, the foot bone's height above the bottom of the sole. Read it from the rest pose.
   - `speeds`: for in-place clips, the speed the character moves at while that clip plays, from the movement code. Without it an in-place walk looks like sliding.
   - `held`: each item the character holds, its grip marker, the hand bone, and which arm bones may touch it.
   - `rig.bones`: the bones the game's code and retargeting rely on.
2. Run `tools/gv.sh anim verify/anim.json`. Quote the "Looked at" line and the per-clip lines.
3. For each FAIL, look before changing anything: `GV_WINDOWED=1 tools/gv.sh anim verify/anim.json --sheets` saves a render sheet (front, side, top, with the bones, feet and items marked) of each bad clip at its worst moment. Send the sheet to the user. The number says *what* is wrong, the sheet shows *where*.
4. What the findings usually mean:
   | Finding | Usual cause | Fix where |
   |---|---|---|
   | foot_sink / foot_float | wrong root height after retargeting, a scaled import, a hips offset | the import or the clip's hips track, not the floor |
   | foot_slide | in-place clip played at a different move speed, or a missing `speeds` entry | match code speed to the clip, or the config |
   | footstep_event | events keyed by hand at the wrong time | move the key to the touchdown time reported |
   | held_grip | item placed in code after the pose, or the wrong bone | attach to the hand bone, or place after the final pose |
   | held_through_body | aim or carry pose that folds the arm in | the pose or IK limits, never `ignore_bones` |
   | loop / pop | a clip cut badly, or a key at the wrong time | the clip |
   | tree_* | a state machine edited by hand | the AnimationTree |
   | rig | missing bones from another bone map, wrong scale, facing backwards | the import settings |
5. Animation done in code (IK, procedural): add `"runtime": {"seconds": 5}` so the scene runs on its own and gets sampled too.
6. Never loosen `limits` or add `ignore_bones` to make a clip pass; that's the user's call. Report what was checked, what failed with time stamps, and the sheets.
