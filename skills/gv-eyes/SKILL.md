---
name: gv-eyes
description: Look at and drive the running Godot game with game-dev-verify eyes, through the game-dev-verify MCP server (eyes_start, eyes, eyes_screenshot, eyes_stop) or the bridge directly. Read the live scene tree, node positions, velocities, animation and state-machine states; press actions and keys; record and replay input; take screenshots from any camera. Use to confirm a change works in the real game rather than guessing from code, to reproduce a bug a player described, or to show the user what something looks like.
---

1. Start the game: `eyes_start` with the scene to test (default: the main scene). Use `windowed: true` only when you need pictures; headless is lighter on a busy machine. Without the MCP server: `godot --path . res://addons/game_dev_verify/eyes/eyes_host.tscn -- --scene res://...`, then talk JSON lines to 127.0.0.1 on the port and token it writes to `user://gv_eyes.json`.
2. Look before you act: `eyes` `{"cmd": "tree", "params": {"depth": 2}}` for the real node names, then `snapshot` the nodes that matter (position, velocity, playing animation, AnimationTree state, plus any `props`).
3. Drive it like a player: `hold {action, seconds}` for movement, `input {action|key|mouse_button, pressed}` for presses, `wait {seconds}` to let things happen. Then `snapshot` again and compare numbers. Prefer actions from the project's input map (see PROJECT_MAP.md) over raw keys.
4. Reproducing a bug: describe the steps as eyes commands, run them, and report the snapshots before and after. `record_start` / `record_stop` saves the input so `replay` can repeat it exactly, which is good evidence for a fix.
5. Pictures: `eyes_screenshot` (windowed), optionally from a named `Camera3D` or `Camera2D`. Send the image to the user when the question is about looks; numbers alone can't say "it looks wrong".
6. `call` and `set` change the game directly. Use them to set up a situation (teleport to a spot, give an item), never to fake a result you are checking.
7. Always `eyes_stop` when done, so no Godot process is left running.
