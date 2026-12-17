---
name: gv-ui
description: Check Godot UI screens with game-dev-verify at several window sizes (16:9, 16:10, ultrawide, handheld) for controls off-screen, text cut off, overlapping content, fonts too small, low contrast, gamepad and keyboard focus that can't reach a control or gets stuck, and the same layout with every string 40% longer; touch targets too small or too close on phones and tablets, and Steam Deck / handheld readiness (1280x800, UI scaling, every action on a gamepad, the on-screen keyboard). Use after building or changing any menu, HUD or dialog, and before a mobile or handheld release.
---

1. Config: usually `verify/ui.json` (`examples/ui/ui.json` in game-dev-verify is a working one). List every screen scene; sizes should include the smallest the game supports (a handheld like 1280x800) and an ultrawide (2560x1080). Get the minimum font size and contrast from the user once (16 px and 4.5:1 are common defaults).
2. Run `tools/gv.sh ui verify/ui.json`. Each screen is laid out headless at every size under the project's stretch settings; quote the "Looked at" line and the per-size lines.
3. Findings:
   - `offscreen`: a control positioned in pixels instead of anchored. Fix with anchors or containers, not by moving it for one size.
   - `text_cut` / `pseudo_text_cut`: a fixed-width label or button with clipping. Let it grow (containers, autowrap) rather than shrinking the font. The pseudo version is what a longer language will do.
   - `overlap`: two pieces of content on top of each other at that size.
   - `font_size`, `contrast`: measured at the size given; ask the user before changing a style.
   - `focus_unreachable`, `focus_dead_end`, `focus_start`: gamepad players get stuck. Fix focus neighbours, or `grab_focus()` on open.
4. Screens whose content appears in code at runtime (lists filled from data) need that data. Run the screen from a small scenario that fills it, or say the check couldn't see those controls.
5. Touch screens (phones, tablets): add `"touch": {"dpi": 400, "min_dp": 48, "gap_dp": 8}` and phone sizes like `[1080, 2340]` (`examples/ui/touch.json`); `"gamepad": false` when there's no gamepad. `touch_small` (smaller than a finger: give it padding or a bigger hit area, not a bigger icon) and `touch_crowded` (fingers hit the neighbour).
6. Handhelds (Steam Deck and others): `tools/gv.sh handheld verify/handheld.json` runs these checks at 1280x800 and adds `handheld_stretch` (the UI isn't scaled), `handheld_bars` (black bars on 16:10), `handheld_no_gamepad` (an action only keys or the mouse can do) and `handheld_text_input` (a text field needs the on-screen keyboard). Ask the user for the smallest font they accept there.
7. Over a 3D view the contrast can't be judged headless. Take a screenshot with eyes (`gv-eyes`) and let the user judge.
8. Report findings per screen and size; never raise `overlap_share` or lower the minimums to pass.

Never loosen a limit or edit the config to make a check pass: limits are the user's call. A run that looked at nothing (exit 2) is not a pass.
