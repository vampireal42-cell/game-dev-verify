---
name: gvx-setup
description: Install game-dev-verify into an Unreal Engine 5 project and set up its checks from a preset for the kind of game, then real measurements (the player character's capsule size and speeds, Spawn_/Door_/Goal_ markers and cameras per map, skeletal meshes and their animations, widgets, Enhanced Input actions, save games and save/load events, sound and art folders) and a short interview. Use when an Unreal project has no game-dev-verify yet (no Plugins/GameDevVerify or tools/gv-unreal.sh), or a new kind of check is being set up.
---

The person closes the Unreal editor on the project first: headless runs can't open a project the editor has open. Each run takes 15 to 60 seconds. (Once set up, on Unreal 5.9 the checks also run inside the open editor through Unreal MCP: see the gvx-verify skill.)

1. Run `bin/gv-unreal.sh install /path/to/project` from a game-dev-verify checkout (PowerShell `bin\gv-unreal.cmd install ...`). This enables `Plugins/GameDevVerify`, Python Editor Script Plugin and Editor Scripting Utilities. It copies the CLI, shared core, presets and optional AI editor module to `tools/`, plus the `gvx-*` skills to `.claude/skills/`. Exact runtime Behavior Tree checks require an Unreal C++ toolchain. Add `reports/` to `.gitignore`.
2. Run `tools/gv-unreal.sh load`. Fix missing references and Blueprints that don't compile first: every other check assumes the project loads. A C++ project must be built (Development Editor) before any check can open it.
3. Pick a preset with the person (multiple choice): `action-3d` (single player, third or first person) or `topdown-3d` (seen from above, many units). Run `tools/gv-unreal.sh init <preset>`: it writes `verify/*.json` and never overwrites one that exists.
4. Fill in every `_todo` and `REPLACE`. **Measure first, ask second:** run `tools/gv-unreal.sh measure` and read `reports/gv/measure.json`:
   - `bodies`: Character Blueprints, the one each map's game mode spawns first (`pawn_in`). Its capsule radius and height go to `level.json` (`agent`, `bodies`); its walk and jump speeds tell you how far it gets;
   - `markers`: per map, the actors labelled `Spawn_`, `Door_`, `Goal_`, its cameras, player starts, and whether it has a Nav Mesh Bounds Volume. If a level has no markers, ask the person to place empty actors (or Target Points) with those labels, a door's X axis pointing through it, or place them yourself and show them. `shots.json` needs a camera's label;
   - `maps`: the default map first; `widgets`: the menus and HUD for `ui.json`; `rigs`: each skeletal mesh with its skeleton and the animations on it, for `anim.json`;
   - `input`: the Input Actions; `bot.json` takes the Axis2D one as `move` and the jump action. The play checks need the Enhanced Input classes (`input.classes`);
   - `saves`: SaveGame Blueprints with their variables, and Blueprints with save or load functions or events: `save.json` calls them as `ActorLabel:FunctionName` on an actor placed in the map. Ask which values the save must keep;
   - `audio`, `art`: the folders for `audio.json` and `assets.json`; `settings`: engine version, gravity, default maps.
   Show the person what you took from where, and ask only what measure couldn't find: what the save should keep, sizes per asset type, loudness targets if they have their own.
5. Run each check once. The first `shots` run keeps its pictures as baselines (look at them once with the person). `monkey` saves each run as a replay; copy one into `verify/replays/` for `replay`, and a replay with no end keeps its first end.
6. Findings in the first run are the project's real state, not setup mistakes: report them. Never loosen a limit or edit a config to make a check pass: limits are the person's call. A run that looked at nothing (exit 2) is not a pass: fix the config until it looks at something.
7. CI (optional): `ci/github/game-dev-verify-unreal.yml` in game-dev-verify is a GitHub Actions starting point for a self-hosted runner, a machine of the person's with Unreal installed (GitHub's own machines have no Unreal). Setting up a runner is the person's call; only they can register it with their repository.
