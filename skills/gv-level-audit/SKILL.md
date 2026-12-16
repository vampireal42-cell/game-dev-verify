---
name: gv-level-audit
description: Audit a level with game-dev-verify area by area (navmesh reach, door clearance per body, cover gaps, one way out, floating/doubled/off-grid pieces, z-fighting, invisible walls and ghost meshes, cost budgets, sightlines), read the A/B/C grades, and route each finding to who fixes it. Use after building or changing a level.
---

1. Find the level config (usually `verify/<level>.json`; the full key list is at the top of `gv_level_audit.gd` and `gv_level_checks.gd`, and `examples/level/level.json` in the game-dev-verify repo is a working example). Check its `areas` cover the level and its markers' name prefixes match the scene.
2. Run `tools/gv.sh level verify/<level>.json --out reports/<level>.md`. Quote, per area: the grade, the navmesh polygon count and the "looked at" counts.
   - 0 navmesh polygons, or 0 markers where you expected some, means the audit couldn't see the level properly. Report that as **NOT ASSESSED** for those checks, not as a pass.
3. Group the findings by fixer (the report already does). For each, say what to change, with the place and numbers from the finding. Typical routes:
   - `layout` (reach, one_way_out, sightlines): the plan of the level needs another route, a wider opening or a different shape;
   - `placer` / generator (floating, doubled, grid): fix the rule that placed it and regenerate, don't nudge one copy;
   - `art` (z_fight, collision_vs_looks, budget): fix the piece or mesh;
   - `dressing` (cover_gap): add cover along the reported stretch.
4. Fix what this session owns, rerun, and give the before/after grades. Leave the rest as a list for its fixer.

Grades: A = no fails; B = only soft fails (the config's `grading.soft`), at most `b_max_fails`; C = any other fail. Every `warns_per_fail` warnings count as one soft fail.

Rules:
- Never change a limit, a grade rule or an area's `kind` to improve a grade without the user's OK. Say which limit you think is wrong and why.
- `collision_vs_looks` needs `min_hits` ray hits per piece; a single stray hit is not reported. If a finding names a piece that is invisible on purpose (a blocker, a trigger), add its name to `invisible_ok` only with the user's OK.
- The audit can't judge the look or the fun of a level. After a passing audit, show the user images from player height.
