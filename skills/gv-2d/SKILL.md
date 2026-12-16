---
name: gv-2d
description: Check a 2D Godot game with game-dev-verify - levels (can the player reach every goal by walking or jumping, fit through every door, spawn clear of walls), TileSets (collision matching what is drawn, invisible walls), and 2D animation (sprite frames that jitter or change size, Skeleton2D clips whose feet sink or float, bones that pop, loops that don't close, held items that drift). Use after building or changing a 2D level, a TileSet, or a 2D character's animations.
---

`tools/gv.sh` is the wrapper. Units are pixels and y points down. Configs live in `verify/` (`tools/gv.sh init platformer-2d` or `topdown-2d` writes starting ones).

1. **Level** (`tools/gv.sh level2d verify/level2d.json`):
   - `mode` is `platformer` (reach = a chain of jumps between platform tops found from static shapes and tiles) or `topdown` (reach = a path on a navmesh baked from the static colliders, sized to the body).
   - Spawns, doors and goals are Marker2D nodes by name prefix, or `points` in the config. A door marker's +X points through the door. A spawn or goal marker is where the feet are.
   - Jump numbers come from the movement code: height = v² / (2·gravity), distance = run speed × air time. Measure them with `/gv-eyes` (jump, read positions) rather than guessing.
   - "can't be reached ... N px too far or too high": either the layout moved a platform or the jump numbers are wrong. Check which before moving anything; a layout fix goes to whoever owns the level.
2. **TileSet** (`tools/gv.sh tiles verify/tiles.json`): per tile, drawn share vs collision share. An invisible wall (collision, nothing drawn) and collision outside the tile are fails. A solid-looking tile with no collision is a warn: decoration on purpose goes in `skip` as atlas coords, which is the user's call.
3. **Animation** (`tools/gv.sh anim2d verify/anim2d.json`, `--sheets` for frame strips):
   - Sprite frames: the lowest drawn row is where the feet are. Frames where it moves make the character bob. Mixed frame sizes make it jump. Look at the strip (send it to the user) before editing art: some bobbing is the animator's intent.
   - Skeleton2D clips are sampled frame by frame from rest. `floor_y` is the feet's y at rest in the scene's space. Clips that leave the ground go in `airborne`.
4. 2D also flows through the shared checks: `ui`, `audio` (`range_2d` for AudioStreamPlayer2D), `assets` (`pixel_art`, `multiple_of`), `perf`, `soak`, `coop`, `rpc`, `health`, `data`, and `eyes` (snapshots of Node2D, screenshots from a Camera2D).

Rules: never relax a limit (jump numbers, slack, baselines) to make a check pass; say which number and why, and let the user decide. A run that looked at nothing (0 platforms, 0 tiles, 0 frames) is NOT RUN, not a pass.
