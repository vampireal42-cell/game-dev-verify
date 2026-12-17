---
name: gvx-verify
description: Check an Unreal Engine 5 project with game-dev-verify after a change, before saying the work is done - every asset under /Game loads, every Blueprint compiles, every map opens; Enhanced Input actions no context maps, keys shared by two actions, no gamepad; meshes imported 100 times too small, lying down or with the pivot in the middle, pixel art loaded blurred, assets missing from the credits; goals the player can't reach and doors a body doesn't fit through; references to deleted or moved assets (including the quiet ones, like a material instance whose parent is gone), Blueprints whose parent class was deleted, meshes missing from placed actors, errors logged while loading; and the project's automation tests (Project.Maps.PIE plays each map). Use after any change to an Unreal project's assets, Blueprints, maps or code, before reporting the work as done.
---

Unreal support is early: `load`, `input`, `assets`, `level`, `audio`, `physics`, `shots`, `anim`, `ui`, `save`, the play checks (`monkey`, `determinism`, `replay`, `bot`: see the gvx-playtest skill) and `test`. Each run starts the editor headless (UnrealEditor-Cmd, no window) and takes about 15 to 60 seconds. The Unreal editor must not have the project open. If the project has no `Plugins/GameDevVerify` or `tools/gv-unreal.sh`, install first from a game-dev-verify checkout: `bin/gv-unreal.sh install /path/to/project` (it enables the Python Editor Script Plugin and Editor Scripting Utilities; nothing to compile).

1. After any change: `tools/gv-unreal.sh load` (PowerShell: `tools\gv-unreal.cmd load`; `--skip /Game/ThirdParty` leaves folders out).
   - `load_missing_reference`: an asset refers to one that no longer exists. Restore it, or point the reference at the asset that replaced it (in the editor: Fix Up Redirectors after a move). Don't delete the referring asset to make it pass.
   - `load_missing_class`: a Blueprint whose parent class is gone; `load_blueprint_error`: a Blueprint that doesn't compile.
   - `load_empty_mesh` (warn): a placed actor's mesh is empty, usually because its mesh was deleted.
   - A C++ project must be built (Development Editor) before the checks can open it: they say so.
2. By what changed (each needs its config in `verify/`; `unreal/Example/verify` in game-dev-verify has working ones, with the keys the Godot and Unity checks use, in metres):

   | Changed | Run |
   |---|---|
   | Input Actions, mapping contexts, input settings | `tools/gv-unreal.sh input`: `input_unbound` (an action no context maps), `input_missing_action`, `input_shared` (one key on two actions), no gamepad, the player input class, no rebinding |
   | Imported meshes and textures, CREDITS.md | `tools/gv-unreal.sh assets verify/assets.json`: size per type (a mesh 100 times too small was made in metres: fix the source or the import's scale, not the actor's scale), lying down, pivot, triangles, materials, collision; texture size, mipmaps, pixel art loaded blurred; a credits row for every asset |
   | Level layout, doors, spawn and goal markers | `tools/gv-unreal.sh level verify/level.json`: builds navigation for the config's agent (in memory) and reports goals it can't reach (how close it gets), doors a body in `must_fit` doesn't fit through (widen the door, don't shrink the body), markers inside geometry, budgets. Markers are actors labelled `Spawn_`, `Door_`, `Goal_` |
   | Physics bodies, walls, floors, collision | `tools/gv-unreal.sh physics verify/physics.json`: plays the map and reports bodies that fall out of the world (what they stand on has no collision), start overlapping (they shoot apart) or never rest, and walls or floors a fast ball passes through |
   | Anything visible: materials, lighting, placement, UI | `tools/gv-unreal.sh shots verify/shots.json`: renders each shot from its camera and compares it with its baseline; open the `_compare.png` it names. Only `--accept NAME` a change the user wanted |
   | Animation sequences, skeletons, imported characters | `tools/gv-unreal.sh anim verify/anim.json`: sequences on another skeleton than the mesh in `models` (an animation imported with its own skeleton: reimport it onto the character's), sequences whose skeleton is gone, loops that jump |
   | Sounds, sound classes, placed ambient sounds | `tools/gv-unreal.sh audio verify/audio.json`: loudness and clipping measured on each sound's source WAV, sound class per `bus_for`, unused sounds, placed sounds with no attenuation (heard everywhere) or a range outside `range_3d` |

   | Menus, HUD, any UMG widget | `tools/gv-unreal.sh ui verify/ui.json`: lays each widget out at every size in `sizes` (with the project's DPI scale): `offscreen`, `text_cut` (and `pseudo_text_cut` with longer translations), `overlap`, `font_size`, `contrast`, `focus_unreachable` (Is Focusable off), `focus_start` (no Desired Focus Widget). Fix the widget's anchors or boxes, not the sizes list |
   | Save games, anything the save should keep | `tools/gv-unreal.sh save verify/save.json`: changes the `change` values, calls the game's save function, plays again fresh, calls load: `save_lost_value` names each value that didn't come back (and whether it came back as the fresh map's: never saved or never loaded) |
   | Player controls, movement, gameplay Blueprints | `/gvx-playtest`: plays the map by itself (random input, a bot to each goal, replays) |

3. If the project has tests: `tools/gv-unreal.sh test` runs the automation tests under `Project.` (`--filter Project.MyGame` for fewer). `test_failed` names the test and its first error.
4. Report the verdict and what was looked at ("Looked at 7 asset(s), 2 map(s) and 2 Blueprint(s)"). Never loosen a limit, edit the config or skip folders to make a check pass: limits are the user's call. A run that looked at nothing (exit 2) is not a pass: read why it didn't run.
