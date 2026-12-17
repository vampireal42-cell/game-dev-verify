---
name: gv-systems
description: Check a Godot game's systems with game-dev-verify, the kind of bug players report and a code read misses - a save that forgets coins, items or opened doors after loading; bullets or thrown props through thin walls and crates falling through floors; physics props that explode or jitter forever; an input action the code reads but no key presses, keys that clash, no gamepad or no rebinding; an exported build missing its data files; team colours colour-blind players can't tell apart, subtitles gone before anyone can read them; translations with missing keys, broken placeholders or hard-coded text. Use when a player or tester reports one of these, after changing the save system, physics props or projectiles, input actions, export presets or colours that carry meaning, and before a release build.
---

Run one check per system; each needs its config in `verify/` (`tools/gv.sh init PRESET` writes starting ones; `/gv-setup` fills them in). `tools/gv.sh all` runs every configured check at once.

1. **Save and load** (`tools/gv.sh save verify/save.json`): plays the scene, applies `change`, calls the game's own save, loads a fresh copy, calls its load, compares `track`ed values and every script variable of nodes in the persist group.
   - Read the save code first for the node and methods. Put a non-default value of **each saved kind** in `change` (coins, health, position, an opened chest): a round trip from a fresh state proves nothing (`save_untested`).
   - `save_lost_value` names the value and says when it came back as the fresh scene's: not loaded at all. `save_lost_node` / `save_extra_node`: persist nodes lost or duplicated.
2. **Physics** (`tools/gv.sh physics verify/physics.json`): runs each scene and watches every body.
   - `physics_fell`: out of the world. `physics_explosion`: shapes overlapping at spawn. `physics_jitter`: never settles.
   - `physics_tunnel`: a ball at `tunnel.speed` (the fastest projectile; `tools/gv.sh measure` lists constants like `BULLET_SPEED`) through walls, at `fall_speed` into floors. Fix with a thicker collider or continuous collision detection on the fast body, not by slowing it.
3. **Input map** (`tools/gv.sh input`): `input_missing` (the code reads an action that doesn't exist: it never fires), `input_unbound`, `input_shared` (one key on two live actions; split-screen copies like `jump_p1` are a note), `input_no_gamepad` / `input_no_keys`, `input_no_remap`.
4. **Export** (`tools/gv.sh export`, and `--build PRESET` before a release): no presets or templates, files the main scene needs that a filter drops, data files the code opens (json, csv, cfg) that don't exist or aren't shipped (`export_data_left`: add them to the include filter).
5. **Accessibility** (`tools/gv.sh a11y verify/a11y.json`): colour groups that must stay apart under deuteranopia, protanopia and tritanopia (`a11y_colors`: add a shape, icon or pattern; don't just shift the hue), subtitle reading speed, time on screen, length and overlap, and colour-blind views of screenshots in `reports/gv/a11y/` for the user to look at. Contrast and text size are `gv-ui`; rebinding is the input check.

6. **Translations** (`tools/gv.sh l10n [verify/l10n.json]`): reads the translation files project.godot lists (CSV or PO) and every scene and script. `l10n_missing` (a locale left a key empty), `l10n_unknown_key` (the game uses a key no table has: players see `MENU_CREDITS`), `l10n_placeholders` (`%d` in one language, `%s` in another: wrong or crashing text), `l10n_long` (check the screen with `gv-ui`'s longer-text pass), `l10n_hardcoded` (text that isn't a key stays in one language).

Report each check's verdict and what it looked at. Never loosen a limit or edit the config to make a check pass: limits are the user's call. A run that looked at nothing (exit 2) is not a pass.
