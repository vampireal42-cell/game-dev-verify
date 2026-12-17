---
name: gv-anim
description: Check a character's animations with game-dev-verify (held items in the hand, out of the body, aimed, upright, second hand on the foregrip; limbs passing through the body; feet on the floor and not sliding; footstep events, loops, snaps, AnimationTree states, the rig), place a held item with the grip-fit solver, and show render sheets of the worst frames. Use after adding or retargeting clips (Mixamo or any other source), attaching or changing a held item, changing an AnimationTree, or animation done in code (IK, procedural).
---

1. Find or write the config (usually `verify/anim.json`; `examples/anim/anim.json` in game-dev-verify is a working one). Measure, don't guess:
   - `feet[].sole`: at rest, the foot bone's height above the bottom of the sole. Read it from the rest pose.
   - `speeds`: for in-place clips, the speed the character moves at while that clip plays, from the movement code. Without it an in-place walk looks like sliding.
   - `held`: each item the character holds, its grip marker, the hand bone, and which arm bones may touch it. Two-handed: `support` (the other hand bone and a Foregrip marker on the item), `support_clips`. Aimed: `barrel` and `up` (the item's own axes), `aim_clips`.
   - `body`: "into the body" is measured against the skinned mesh by default (head shape, hat, belly, coat included); `"capsules"` only for characters without a skinned mesh. Trust the skin numbers over a sheet that looks fine, and a sheet that looks wrong over any number: if they disagree, one of them has a bug; say so.
   - `radii`: capsule radius per bone. Use `"radii": "auto"`: it measures each bone's thickness from the skinned mesh (try `"radius_quantile": 0.35` on chunky or stylised bodies, so joints have room to squash). A table of numbers overrides it.
   - `palm` (on the held item and inside `support`): the point a hand holds with, part way from the hand bone toward a knuckle bone (Mixamo: `mixamorig_RightHandMiddle1`, 0.6). Without it the grip goes to the wrist.
   - Bone names in `ignore_bones`, `skip_pairs` and `limb_clip.bones` take `*` patterns (`mixamorig_*Hand*` covers the hands and all finger bones).
   - `limb_clip`: turns on limbs-through-the-body. Overlap a pair already has at rest (shoulder into chest) is allowed; only more counts. On a real body, tubes overlap wherever flesh squashes (a knee folding into a thick hip), so ask the user which clips look right and list them in `baseline_clips`: the most each bone pair overlaps there becomes allowed, and new or retargeted clips are judged against that. Confirm a limb finding with a sheet before reporting it as a fact.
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
5. **Placing a held item (grip fit):** `tools/gv.sh fit verify/anim.json [--item Rifle]`. It samples the fit clips once, searches the item's position and rotation in the hand (grip in the hand, out of the body and floor, foregrip at the other hand, barrel forward, upright), then re-runs the held checks on the result. It prints before → after numbers and the transform to set. `--write` puts it into the item's node in the `.tscn` (show the user the diff), and `GV_WINDOWED=1 ... --sheets` renders the worst frame before and after: send both. With several clips it also fits each clip on its own: "fits alone" means the clips hold the item differently and one fixed placement can't suit them all (use a placement per clip group, from `per_clip` in the json, or hand IK); "doesn't fit even alone" means that clip's pose can't hold it (often the other hand can't reach the foregrip: hand IK or a clip edit, not a new offset). Say which. The item must sit under a BoneAttachment3D on the hand bone for the value to hold in every pose.
   **`rig_clips`:** no clip holds the item even on its own. Stop tuning: tell the user the clips don't suit this body with this item (it says which measure fails in how many clips) and offer the real fixes: clips made or retargeted for this body, a smaller or reshaped item, or moved markers.
   **Support-hand IK:** when the other hand doesn't reach the foregrip, add `"support_ik": true` to the held item (bones default to the support hand, its parent and grandparent). The fit then only needs the foregrip within the arm's reach, adds a `TwoBoneIK3D` (palm on the foregrip, elbow down and out), and re-runs the held checks and the IK arm's limb check *with the IK running*. `--write` adds the IK and its pole to the scene. If the hand still stops short, the report says how far along the gun the arm reaches: that's a marker or proportions problem (a foregrip too far forward for that body), not something IK can fix.
6. Animation done in code (IK, procedural): add `"runtime": {"seconds": 5}` so the scene runs on its own and gets sampled too. Skeleton modifiers in the scene (TwoBoneIK3D, LookAt, springs) are included: poses are read when Godot applies them.
7. Never loosen `limits` or add `ignore_bones` to make a clip pass; that's the user's call. Report what was checked, what failed with time stamps, and the sheets.
