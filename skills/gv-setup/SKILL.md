---
name: gv-setup
description: Install game-dev-verify into a Godot 4 project and set up its checks from a preset for the kind of game, then an interview and real measurements (player capsule, rig, asset sizes, UI sizes, sound targets). Use when a project has no game-dev-verify yet, or a new kind of check is being set up.
---

1. Install (pick one):
   - as a Claude Code plugin from the game-dev-verify repo (skills, the after-edit hook, the MCP server and `gv.sh` on the PATH), then `gv.sh install .` in the project to copy the addon and `tools/gv.sh`;
   - or without the plugin: `bin/gv.sh install /path/to/project` copies the addon to `addons/game_dev_verify/`, the wrapper to `tools/gv.sh`, and the skills to `.claude/skills/`.
   It never overwrites an existing `tools/gv.sh` without saying so.
2. Run `tools/gv.sh import`, then `tools/gv.sh load --skip res://addons`. Fix load errors first: every other check assumes the project loads.
3. Pick a preset with the user (multiple choice): `action-3d` (single player, third or first person), `coop-3d` (online together: adds the co-op smoke, a bad network, a bandwidth budget), `topdown-3d` (seen from above, many units), `platformer-2d` (side-on, jumps), `topdown-2d` (2D seen from above). Run `tools/gv.sh init <preset>`. It writes `verify/*.json` and never overwrites one that exists.
4. Fill in every `_todo`. **Measure first, ask second:** start with `tools/gv.sh measure`: it lists player-like bodies with their collision size and speed/jump values, rigs with their feet, hands, height and clips, levels, UI screens, gravity and input actions (`reports/gv/measure.json`). Use those numbers; show the user what you took from where, and ask only what it couldn't find.
   - read the player scene for its collision capsule (radius, full height) and the movement code for walk/run speeds;
   - read the rig for bone names and the rest pose for the feet's sole heights; list held items and their grip markers;
   - list the UI screens, the sound folders and buses, and the asset folders;
   - `tools/gv.sh map` writes PROJECT_MAP.md: use its names, don't guess.
   - `save.json`: read the game's save code for the node and the save/load methods; put a non-default value of each saved kind in `change` and `track` it (a round trip from a fresh state proves nothing);
   - `input.json` and `export.json` mostly work as written; `physics.json` needs the levels with physics props and the fastest legitimate speed;
   - `a11y.json`: colours that carry meaning (teams, rarity, good/bad, map markers) and any subtitle files.
   - `level.json`: `bodies.player` is the capsule [radius, full height]; the navmesh is baked for the first `must_fit` body, so the size lives there only (`agent` keeps climb and slope). Markers: `reach` walks from a `from` marker to every `to` marker, found by name prefix (`"markers": {"start": "Player", "goal": "coin"}` when the level's own nodes are the markers). If the player must jump to get around (a platformer), add `"jump": {"height": H, "distance": D}` from the jump speed and gravity (H = v² / 2g; D = run speed × the time in the air; a double jump about doubles H): floors that don't join by walking are then linked where a jump reaches. If floating platforms are the design, set `"floating": {"allow_platforms": true}` (pickups like coins always may float).
   - `bot.json`: goals in the order a player meets them; a goal that disappears when touched (a coin, a key) counts as reached.
   Then ask the user, in one multiple-choice batch, only what can't be measured: smallest supported screen size, minimum text size, loudness targets, gamepad support and key rebinding, triangle and bandwidth budgets, which areas should feel open or tight. Propose numbers; the user decides.
5. Run each check once (`gv-verify` says which skill explains each) and show the results, so the user can tell if a limit is wrong before relying on it. The first numbers are findings, not baselines.
6. Automatic checks (ask first, each is optional): the plugin's after-edit hook runs the fast changed-only check after an agent edits a script or scene (`GV_HOOK=off` or a `.gv-no-hook` file turns it off); `tools/gv.sh install-hook` adds a git pre-commit check; `ci/github/game-dev-verify.yml` in the game-dev-verify repo is a GitHub Actions template for push and pull requests. Deep audits (level, perf, soak, co-op) stay on demand: they load the machine.
7. Note in the project's CLAUDE.md (or tell the user to) that `/gv-verify` runs after changes and PROJECT_MAP.md is read before guessing names.
