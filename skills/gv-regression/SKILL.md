---
name: gv-regression
description: Catch what a change broke that the game's code doesn't say: screenshot regression (scenes compared with accepted baselines, with a red diff of what changed) and input replay (a recorded play-through fed back frame by frame, failing when the player leaves the route or gets stuck). Use after visual, UI, level, movement or physics changes, before a playtest or release, and when the user says "it used to work". Also builds the results dashboard.
---

`tools/gv.sh` is the wrapper.

**Screenshots** (`verify/shots.json`; `examples/shots/shots.json` is a working one):
1. List the scenes that matter (menus, HUD, each level's opening view) with a size and, for 3D, a camera.
2. `tools/gv.sh shots verify/shots.json` (it opens a window: rendering needs one). The first run writes
   baselines as warnings: show them to the user once, since everything after is compared with them.
3. A `shot_changed` failure names the changed area and a compare sheet (baseline | new | diff in red).
   Look at it. If the change was intended, say so and run `--accept NAME`; if not, it's a bug.

**Input replay** (`verify/replay.json`; `examples/replay/replay.json` is a working one):
1. Ask the user to record a route: `tools/gv.sh replay verify/replay.json --record NAME` opens the game;
   they play, then press F12. Track the player (and anything that must end in a place: a door, a lift).
2. After changes, `tools/gv.sh replay verify/replay.json` replays every route headless.
   `replay_diverged` says when and where the route changed, and `replay_stuck` where the player stopped
   while the recording kept moving. Read the change that touched movement, collision or the level there.
3. If the game changed on purpose (a level moved), `--update` keeps the new route: only after the user agrees.

**Dashboard:** `tools/gv.sh dashboard` writes `reports/gv/index.html` (every check's last result, the runs
over time, the graded brief, every finding and the images). Give the user its path.

Rules:
- Never accept a baseline or update a route to make a check pass without the user agreeing that the
  change is wanted. Never loosen `max_changed`, `pixel_tolerance` or `tolerance` to make it pass: limits are the user's call.
- A run that looked at nothing (exit 2) is not a pass.
