---
name: gvx-verify
description: Check an Unreal Engine 5 project with game-dev-verify after a change, before saying the work is done - every asset under /Game loads, every Blueprint compiles, every map opens; references to deleted or moved assets (including the quiet ones, like a material instance whose parent is gone), Blueprints whose parent class was deleted, meshes missing from placed actors, errors logged while loading; and the project's automation tests (Project.Maps.PIE plays each map). Use after any change to an Unreal project's assets, Blueprints, maps or code, before reporting the work as done.
---

Unreal support is early: `load` and `test`. Each run starts the editor headless (UnrealEditor-Cmd, no window) and takes about 15 to 60 seconds. The Unreal editor must not have the project open. If the project has no `Plugins/GameDevVerify` or `tools/gv-unreal.sh`, install first from a game-dev-verify checkout: `bin/gv-unreal.sh install /path/to/project` (it enables the Python Editor Script Plugin and Editor Scripting Utilities; nothing to compile).

1. After any change: `tools/gv-unreal.sh load` (PowerShell: `tools\gv-unreal.cmd load`; `--skip /Game/ThirdParty` leaves folders out).
   - `load_missing_reference`: an asset refers to one that no longer exists. Restore it, or point the reference at the asset that replaced it (in the editor: Fix Up Redirectors after a move). Don't delete the referring asset to make it pass.
   - `load_missing_class`: a Blueprint whose parent class is gone; `load_blueprint_error`: a Blueprint that doesn't compile.
   - `load_empty_mesh` (warn): a placed actor's mesh is empty, usually because its mesh was deleted.
   - A C++ project must be built (Development Editor) before the checks can open it: they say so.
2. If the project has tests: `tools/gv-unreal.sh test` runs the automation tests under `Project.` (`--filter Project.MyGame` for fewer). `test_failed` names the test and its first error.
3. Report the verdict and what was looked at ("Looked at 7 asset(s), 2 map(s) and 2 Blueprint(s)"). Never loosen a limit, edit the config or skip folders to make a check pass: limits are the user's call. A run that looked at nothing (exit 2) is not a pass: read why it didn't run.
