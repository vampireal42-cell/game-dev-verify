---
name: gv-setup
description: Install godot-verify into a Godot 4 project and write its first configs (pieces, level, co-op smoke) from the project's real sizes and names. Use when a project has no godot-verify yet, or a new kind of check is being set up.
---

1. Install from the godot-verify repo: `bin/gv.sh install /path/to/project`. It copies the addon to `addons/godot_verify/`, the wrapper to `tools/gv.sh`, and these skills to `.claude/skills/`. It never overwrites an existing `tools/gv.sh` without saying so.
2. Run `tools/gv.sh import`, then `tools/gv.sh load --skip res://addons`. Fix load errors first: every other check assumes the project loads.
3. Write configs in `verify/`, starting from the examples in the godot-verify repo. Ask the user, in one multiple-choice batch, for what you can't measure:
   - bodies: the player's collision capsule (radius, full height) and any other sizes that must fit (read them from the player scene, don't guess);
   - which pieces are doors, walls, floors, stairs (by folder or name pattern);
   - the level's areas, and which are meant to feel open or tight;
   - limits: longest stretch without cover, budgets. Propose numbers; the user decides.
4. Run each new check once and show the results, so the user can tell if a limit is wrong before relying on it.
5. Note in the project's CLAUDE.md (or tell the user to) that `/gv-verify` runs after changes.
