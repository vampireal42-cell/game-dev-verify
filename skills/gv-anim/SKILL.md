---
name: gv-anim
description: Check a character's animations with godot-verify (held items in the hand, out of the body, aimed, upright, second hand on the foregrip; limbs passing through the body; feet on the floor and not sliding; footstep events, loops, snaps, AnimationTree states, the rig), place a held item with the grip-fit solver, and show render sheets of the worst frames. Use after adding or retargeting clips (Mixamo or any other source), attaching or changing a held item, changing an AnimationTree, or animation done in code (IK, procedural).
---

1. Find or write the config (usually `verify/anim.json`; `examples/anim/anim.json` in godot-verify is a working one). Measure, don't guess:
   - `feet[].sole`: at rest, the foot bone's height above the bottom of the sole. Read it from the rest pose.
   - `speeds`: for in-place clips, the speed the character moves at while that clip plays, from the movement code. Without it an in-place walk looks like sliding.
   - `held`: each item the character holds, its grip marker, the hand bone, and which arm bones may touch it. Two-handed: `support` (the other hand bone and a Foregrip marker on the item), `support_clips`. Aimed: `barrel` and `up` (the item's own axes), `aim_clips`.
   - `radii`: capsule radius per bone (chest, hips, upper arm, forearm), measured from the mesh. They decide what "through the body" means.
   - `limb_clip`: turns on limbs-through-the-body. Overlap a pair already has at rest (shoulder into chest) is allowed; only more counts.
   - Third-party clips (Mixamo and others): import them with Godot's retargeting (a BoneMap to the project's skeleton) so the bone names match, or put the rig's own names in the config (for example `mixamorig_LeftFoot`, as Godot imports them). Check `rig` first: a cm rig imported at 100x shows there.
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
   | held_through_body / held_aim / held_roll / held_support | the item sits wrong in the hand | run the grip fit (below) before touching the clip |
   | held_support after a fit | the other hand can't reach the foregrip from where the clip puts it | the clip's arm pose (or IK), not the attachment |
   | limb_clip | a retargeted clip from a body with different proportions, or a pose that crosses limbs | the clip (or IK limits); `skip_pairs` only for contact that is meant (hand on chest) and only with the user's OK |
   | loop / pop | a clip cut badly, or a key at the wrong time | the clip |
   | tree_* | a state machine edited by hand | the AnimationTree |
   | rig | missing bones from another bone map, wrong scale, facing backwards | the import settings |
5. **Placing a held item (grip fit):** `tools/gv.sh fit verify/anim.json [--item Rifle]`. It samples the fit clips once, searches the item's position and rotation in the hand (grip in the hand, out of the body and floor, foregrip at the other hand, barrel forward, upright), then re-runs the held checks on the result. It prints before → after numbers and the transform to set. `--write` puts it into the item's node in the `.tscn` (show the user the diff), and `GV_WINDOWED=1 ... --sheets` renders the worst frame before and after: send both. Exit 1 after a fit means the clip, not the attachment, is what's wrong; say which clip and which hand. The item must sit under a BoneAttachment3D on the hand bone for the value to hold in every pose.
6. Animation done in code (IK, procedural): add `"runtime": {"seconds": 5}` so the scene runs on its own and gets sampled too.
7. Never loosen `limits` or add `ignore_bones` to make a clip pass; that's the user's call. Report what was checked, what failed with time stamps, and the sheets.
