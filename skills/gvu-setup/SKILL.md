---
name: gvu-setup
description: Install game-dev-verify into a Unity 6 project and set up its checks from a preset for the kind of game, then real measurements (player size and speeds, markers, rigs, UI screens, input actions, sound folders) and a short interview. Use when a Unity project has no game-dev-verify yet (no Packages/com.gamedevverify.unity or tools/gv-unity.sh), or a new kind of check is being set up.
---

The person closes the Unity editor on the project first: batch runs can't open a project the editor has open. Each run takes 10 to 30 seconds.

1. Install from a game-dev-verify checkout: `bin/gv-unity.sh install /path/to/project` (PowerShell: `bin\gv-unity.cmd install ...`). It copies the package to `Packages/com.gamedevverify.unity` (Unity picks it up by itself), `tools/gv-unity.*` with the shared `tools/core` and presets, and the `gvu-*` skills to `.claude/skills/`. Add `reports/` to `.gitignore`.
2. Run `tools/gv-unity.sh load`. Fix compile errors and missing scripts first: every other check assumes the project loads.
3. Pick a preset with the person (multiple choice): `action-3d` (single player, third or first person) or `topdown-3d` (seen from above, many units). Run `tools/gv-unity.sh init <preset>`: it writes `verify/*.json` and never overwrites one that exists.
4. Fill in every `_todo` and `REPLACE`. **Measure first, ask second:** run `tools/gv-unity.sh measure` and read `reports/gv/measure.json`:
   - `bodies`: the player's radius and height go to `level.json` (`agent`, `bodies.player`) and `bot.json` (`agent`); its speed and jump numbers tell you how far it gets;
   - `markers`: which scenes already have `Spawn_`, `Door_`, `Goal_` objects. If none, ask the person to add empty GameObjects with those names (a door's blue axis pointing through it), or mark them yourself and show them;
   - `screens`: the scenes for `ui.json` and `shots.json`, and the reference resolution;
   - `rigs`, `input`, `audio`, `art`: the folders for `assets.json` and `audio.json`, the controls for `bot.json` (`move`, `jump`), and whether the Input System is on (`settings.input_handling`). The play checks (monkey, bot, replay, determinism) need it on.
   Show the person what you took from where, and ask only what measure couldn't find: the save and load methods for `save.json`, sizes per asset type, loudness targets if they have their own.
5. Run each check once. The first `shots` run keeps its pictures as baselines (look at them once with the person). A replay with no end keeps its first end.
6. Findings in the first run are the project's real state, not setup mistakes: report them. Never loosen a limit or edit a config to make a check pass: limits are the person's call. A run that looked at nothing (exit 2) is not a pass: fix the config until it looks at something.
7. CI (optional): `ci/github/game-dev-verify-unity.yml` in game-dev-verify is a GitHub Actions starting point. It needs the person's Unity licence as repository secrets, which only they can add.
