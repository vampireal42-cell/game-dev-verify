---
name: gvu-verify
description: Check a Unity project with game-dev-verify after a change, before saying the work is done - compile errors, every scene and prefab opening without missing scripts, references to deleted objects, pink materials whose shader is gone, errors logged while loading, and the project's Unity Test Framework tests. Use after any change to a Unity project (scripts, scenes, prefabs, materials, renames or deletions), and when asked whether a Unity project is broken.
---

game-dev-verify runs Unity in batch mode (no window) through `tools/gv-unity.sh` (PowerShell: `tools\gv-unity.cmd`). `gv-unity install PROJECT`, run from a game-dev-verify checkout, puts it there. Unity can't open a project twice: **ask the user to close the Unity editor on the project** before running a check, and say why.

1. After any change: `tools/gv-unity.sh load` (optional config `verify/load.json`: `"skip"` folders such as third-party assets). It opens every scene and prefab under Assets/ and loads every other asset.
   - `load_compile`: the scripts don't compile, with the file, line and error. Nothing else could be checked: fix these first, then run it again.
   - `load_missing_script`: a GameObject uses a script that was deleted or renamed. Find what the script was (git history, the class name in the scene file) and restore or replace it; don't just remove the component without telling the user.
   - `load_missing_reference`: a field points at an object or asset that was deleted. Assign the right object, or say which one is missing.
   - `load_missing_shader`: a material renders pink. `load_error`: an error logged while the asset loaded (often `OnValidate`), quoted.
2. If the project has tests: `tools/gv-unity.sh test` runs the EditMode tests (`--playmode` for PlayMode). `test_failed` quotes the test and its message. It needs the Unity Test Framework package (`com.unity.test-framework`); without it the run is "not run".
3. Each run takes about 10 to 30 seconds (Unity starts each time). Quote the "Looked at" line and every fail finding.

Exit 0 passed, 1 failed, 2 not run. A run that looked at nothing (exit 2: the editor had the project open, no licence, no tests) is not a pass: say what stopped it. Never loosen a limit or edit the config to make a check pass: limits are the user's call. `--accept-known` and `--new` work as in Godot's `gv` (known findings in `verify/known/`).
