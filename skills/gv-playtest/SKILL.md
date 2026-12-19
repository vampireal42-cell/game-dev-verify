---
name: gv-playtest
description: Play a Godot game automatically with game-dev-verify instead of by hand - random button mashing from a seed (gv monkey: script errors, NaN positions, falling out of the world), a bot that walks to each goal with the real controls (gv bot: reached, stuck, timed out), and the same seed and input run twice (gv determinism: where replays, lockstep or rollback netcode, or seeded levels drift apart). Use after changing player controls, movement or level layout, when someone asks to "playtest", "smoke test" or "fuzz" the game, when a bug only shows up after mashing buttons, and when replays or multiplayer desync.
---

Each check needs its config in `verify/` (`tools/gv.sh init PRESET` writes a starting one; `examples/play/` in game-dev-verify has working ones). They step physics as fast as the machine can: a minute of play takes seconds.

1. **Random input** (`tools/gv.sh monkey verify/monkey.json`): presses the game's own input actions at random, from each seed, for `seconds`.
   - By default every project action not starting with `ui_`; actions matching `skip` (quit, pause, menu...) are left out because they end the run. For menus and UI-driven games set `"mouse": true`.
   - `monkey_error`: an engine or script error, with the time and seed. `monkey_nan`: the player's position became NaN. `monkey_out`: the player left `bounds` (3D default: below y -100).
   - A run with a problem saves its inputs as a replay file and says how to add it to `verify/replay.json`: then the bug replays exactly, and stays fixed.
2. **Bot** (`tools/gv.sh bot verify/bot.json`): heads for each goal in order with the real controls; steers by the navigation mesh when there is one, jumps at walls, ledges and gaps (platformer). Add `effects` per goal (`{"Goal_Door": [{"node": "Door", "property": "position:y", "equals": 3}]}`) so reaching it must change something: `bot_no_effect` means the goal did nothing, a bug in the goal's code, not in the level.
   - `bot_stuck` (no closer for `stuck_seconds`) and `bot_timeout` say where it stopped. A stuck bot hasn't proven the goal can't be reached: say so, and check the level with `gv-level-audit` or `gv-2d` (`reach`).
   - Its route is saved under `reports/gv/bot/`: copy it to `verify/replays/` and add it to `verify/replay.json` to catch a later change that breaks the route.
3. **Determinism** (`tools/gv.sh determinism verify/determinism.json`): only for games that need it (ask the user: replays, lockstep or rollback netcode, seeded levels). Runs the scene twice from the same seed with the same input (`input`: random presses, `none`, or a replay file) and reports where the tracked nodes first differ.
   - `determinism_split` names the first node and time. Look there for `randomize()`, a `RandomNumberGenerator` without a fixed seed, `Time`/`OS` clock reads, or state an autoload or static variable keeps from the first run.

Report each check's verdict and what it looked at. Never loosen a limit or edit the config to make a check pass: limits are the user's call. A run that looked at nothing (exit 2) is not a pass.
