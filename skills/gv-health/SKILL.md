---
name: gv-health
description: Keep a Godot project's map and wiring honest with game-dev-verify. Regenerate PROJECT_MAP.md (classes, signals, functions, scenes, autoloads, input actions, groups) before guessing a name, find broken scene connections and $node paths, unused files and edits outside an owner's folders, and check game data resources against rules. Use at the start of work in an unfamiliar area, after renaming nodes, methods or signals, and after editing data files.
---

1. **Before guessing a name**, read `PROJECT_MAP.md`. If it is missing or older than the code, run `tools/gv.sh map` (it writes `PROJECT_MAP.md` at the project root). Use the exact names it lists for classes, signals, functions, input actions and groups. Never invent one that isn't there; ask, or add it on purpose.
2. **After renaming or moving** nodes, methods or signals, run `tools/gv.sh health verify/health.json`:
   - `connection` FAIL: a scene connects a signal to a method or signal that is gone. Fix the scene or restore the method. These only fail when the signal fires, so tests often miss them.
   - `node_path` WARN: a script's `$Path`, `%Name` or `get_node("...")` points at a node the scene doesn't have. Renamed nodes are the usual cause; nodes created at runtime are the exception (then use `get_node_or_null`).
   - `dead_file` NOTE: nothing refers to the file. Check it isn't loaded by a built-up path before suggesting deletion, and never delete without the user's yes.
3. **Ownership** (projects split into owners or lanes): `tools/gv.sh health verify/health.json --changed main --owner <name>` fails on files changed outside that owner's folders. Run it before handing work back.
4. **Data:** `tools/gv.sh data verify/data.json` checks required fields, ranges, allowed values, existing paths and unique ids. It also prints every value side by side, so read the balance table for outliers: a value ten times its neighbours is worth asking about even when it's in range. Compare the values with the design doc yourself; the tool can't read intent.
5. Report what was looked at (the "Looked at" lines) and each finding with its file. Don't widen ranges or add `entry` globs just to silence findings; that's the user's call.

Never loosen a limit or edit the config to make a check pass: limits are the user's call. A run that looked at nothing (exit 2) is not a pass.
