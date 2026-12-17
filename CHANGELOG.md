# Changelog

## 0.5.0

- New checks: `physics` (falls, explosions, jitter, tunneling), `save` (save/load round trip), `input`
  (input map against the code), `export` (presets, templates, dropped files, `--build`), `a11y`
  (colour-blind colour pairs and views, subtitle timing); co-op smoke `same` keys catch desync.
- Every check: `--accept-known` and `--new` (only new findings fail); `gv.sh again` re-runs a check as it last ran.
- `gv.sh measure` reads bodies, rigs, levels and settings for setup; the dashboard draws trend lines.
- Screenshots: one-pixel shift tolerance, ignore rectangles and nodes, a fixed random seed (replays too).
- Animation: limb clipping measured on the skin; the IK target aimed at the palm; a verdict when no clip
  suits the rig; the grip fit for items placed by code.
- Three integrity evals.

## 0.4.0: Game-Dev-Verify

- Renamed from godot-verify; Godot first, with an engine-neutral core: the report format, the dashboard,
  the brief grader, the skills and their tests ([docs/engines.md](docs/engines.md)).
- `replay`: recorded input fed back by physics frame; fails when the route changes or the player gets stuck.
- `shots`: screenshot regression against accepted baselines, with a red diff.
- `dashboard`: one HTML page of every check's last result, the run history and the graded brief.
- `brief`: grades a design brief's lines as built, broken, missing or unchecked.
- Skill tests (`tests/skills`) and behaviour evals (`evals/`) for the agent skills.
- Animation: held items measured against the skinned mesh; support-hand IK in the grip fit; poses read
  with skeleton modifiers applied; the arm's reach along a held item.
- Reports go to `reports/gv/` by default.

## 0.3.0

- 2D: level audit (platformer jumps, top-down paths), TileSet check, 2D animation.
- Animation: limb clipping, two-handed holds, aim and roll; the grip fit.

## 0.2.0 and earlier

- Load and changed-file gates, tests, kit pieces, level audit, co-op smoke, perf, soak, scenarios and
  flakiness, UI, audio, assets, data, code health, project map, RPC audit, eyes on the running game (MCP),
  the editor dock, hooks, presets.
