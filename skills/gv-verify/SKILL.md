---
name: gv-verify
description: Pick and run the right game-dev-verify checks for what just changed (load check, tests, pieces, levels, animation, UI, audio, assets, data, save/load, physics, input map, export, accessibility, playtests, network, perf), and report exactly what was looked at. Use after any change to a Godot project, before saying work is done, and when someone asks how to find or check a problem across the game.
---

Checks pick themselves by what changed. Running everything after every small edit wastes minutes; running nothing ships broken files. `tools/gv.sh` is the wrapper (`bin/gv.sh` inside the game-dev-verify repo itself).

1. See what changed: `git status --short` and `git diff --name-only HEAD` (or since the ref the user gives).
2. Always run the fast check: `tools/gv.sh changed HEAD`. It loads the changed scripts, scenes and resources plus everything that uses them. Quote its "Looked at" line.
3. Add checks by what changed:
   | Changed | Also run |
   |---|---|
   | only docs or art source files | nothing more |
   | game rules, scripts with tests | `tools/gv.sh test` (or `--only <name>`) |
   | kit pieces (scenes under the piece folders, or the script that builds them) | `/gv-piece-check` |
   | a level scene or its config | `/gv-level-audit` |
   | network, spawning, anything replicated | `/gv-coop-smoke` |
   | anything a scenario scene covers (`tests/scenarios/`) | `tools/gv.sh scenarios --only <name>` |
   | something that runs every frame | `/gv-perf` |
   | a character, its clips, rig, held items or AnimationTree | `/gv-anim` (and `tools/gv.sh fit` when a held item is placed or moved) |
   | a 2D level, TileSet, or 2D character animation | `/gv-2d` |
   | a menu, HUD or dialog | `/gv-ui` |
   | sounds, buses, or what triggers a sound | `/gv-audio` |
   | imported models, textures or sounds | `/gv-assets` |
   | renamed or moved nodes, methods, signals; data resources | `/gv-health` (`health`, `data`; refresh `map`) |
   | RPCs | `tools/gv.sh rpc` (see `/gv-coop-smoke`) |
   | physics, save/load, input actions, export, colours or subtitles; or a player reports one of those | `/gv-systems` |
   | load times, memory, texture sizes | `tools/gv.sh startup verify/startup.json` (`/gv-perf`) |
   | translations, new text in scenes or code | `tools/gv.sh l10n` |
   | touch screens; Steam Deck or handhelds | `/gv-ui` (touch, `tools/gv.sh handheld`) |
   | player controls or movement; "playtest it"; a bug after button mashing; replays or netcode drift apart | `/gv-playtest` |
   | combat, inventory, objectives, scene changes, enemy AI, server authority or late joins; lost progress | `/gv-gameplay` |
   | physics bodies, colliders, projectiles | `tools/gv.sh physics verify/physics.json` |
   | the save system, or anything it saves (new fields, new persist nodes) | `tools/gv.sh save verify/save.json` |
   | input actions, or code that reads them | `tools/gv.sh input` |
   | export presets, data files the game opens, before a build | `tools/gv.sh export` (`--build PRESET` before a release) |
   | colours that mean something (teams, rarity), subtitles | `tools/gv.sh a11y verify/a11y.json` |
   | anything a player sees or does, when the numbers aren't enough | `/gv-eyes`: run it and look |
   | spawning or loading over time, before a long-session build | `/gv-soak` |
   | the design brief or feature list, or "how far along is it?" | `/gv-brief` |
   | looks (UI, lighting, materials), movement or a level the player walks through; "it used to work" | `/gv-regression` (screenshots, input replay) |
   | end of a work phase, or before handing a build to players | `tools/gv.sh check`, `tools/gv.sh scenarios`, then every check above that applies; `/gv-flaky` if anything passed only on a retry |
4. If a check needs an import first (new files, "class not found" errors), run `tools/gv.sh import` once and retry.
5. **Fix and recheck:** for each finding you are asked to fix, fix it at the file or node it names, then `tools/gv.sh again CHECK` (the same run, same config). Repeat at most three rounds per check; if it still fails, stop and report what you tried and what the finding still says.
6. **Big projects with old problems:** if the user agrees that today's findings are known (they'll be fixed later, not by you now), `--accept-known` saves them in `verify/known/`, and later runs with `--new` fail only on new problems. Never accept findings as known yourself to make a run pass; say how many were known in the report.
7. Report a table: each check run, its verdict, and what it looked at. Name every check skipped and why.

Rules:
- A check that looked at nothing is **NOT RUN**, never a pass ("0 files", "no pieces matched", "no tests found").
- Never edit a config's limits to make a check pass. A limit change is the user's decision: say which limit and why.
- Every run has a timeout (`GV_TIMEOUT`, default 600 s). If something runs past a few minutes, stop it and say so rather than waiting silently.
- If another session may be running heavy Godot jobs on this machine, run one check at a time.
