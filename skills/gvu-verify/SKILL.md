---
name: gvu-verify
description: Check a Unity project with game-dev-verify after a change, before saying the work is done - compile errors, every scene and prefab opening without missing scripts, references to deleted objects, pink materials whose shader is gone, errors logged while loading; physics props falling through floors, exploding apart or bullets through thin walls; uGUI menus broken at other screen sizes, cut text, unreachable with a gamepad; input actions the code asks for that don't exist or are switched off; and the project's Unity Test Framework tests. Use after any change to a Unity project (scripts, scenes, prefabs, materials, renames or deletions), and when asked whether a Unity project is broken.
---

game-dev-verify runs Unity in batch mode (no window) through `tools/gv-unity.sh` (PowerShell: `tools\gv-unity.cmd`). `gv-unity install PROJECT`, run from a game-dev-verify checkout, puts it there. Unity can't open a project twice: **ask the user to close the Unity editor on the project** before running a check, and say why.

Running several checks in a row: `tools/gv-unity.sh warm` first opens one editor that runs them (1 to 2 s each instead
of 7 to 30), and picks up your edits before each one. `tools/gv-unity.sh stop` when you're done, so the user can open
the project again (it also quits by itself after 5 idle minutes).

1. After any change: `tools/gv-unity.sh load` (optional config `verify/load.json`: `"skip"` folders such as third-party assets). It opens every scene and prefab under Assets/ and loads every other asset.
   - `load_compile`: the scripts don't compile, with the file, line and error. Nothing else could be checked: fix these first, then run it again.
   - `load_missing_script`: a GameObject uses a script that was deleted or renamed. Find what the script was (git history, the class name in the scene file) and restore or replace it; don't just remove the component without telling the user.
   - `load_missing_reference`: a field points at an object or asset that was deleted. Assign the right object, or say which one is missing.
   - `load_missing_shader`: a material renders pink. `load_error`: an error logged while the asset loaded (often `OnValidate`), quoted.
   If the project has no `verify/` configs yet, set them up first: `/gvu-setup`.
2. By what changed (each needs its config in `verify/`; `unity/Example/verify` in game-dev-verify has working ones):

   | Changed | Run |
   |---|---|
   | Level layout, doors, spawn and goal markers | `tools/gv-unity.sh level verify/level.json`: a NavMesh baked in memory (nothing saved). `reach` (no path from a start to a goal; says how close it gets), `door_clearance` (a body in `must_fit` doesn't fit: widen the door, don't shrink the body), `stuck` (a marker inside geometry), `budget`. Same keys as Godot's level config |
   | Rigidbodies, colliders, projectiles, level geometry | `tools/gv-unity.sh physics verify/physics.json`: `physics_fell`, `physics_explosion` (overlapping at spawn), `physics_jitter`, `physics_tunnel` (a ball at `tunnel.speed` through a thin box collider: thicker collider or continuous collision detection, not a slower bullet) |
   | Menus, HUD, dialogs (uGUI) | `tools/gv-unity.sh ui verify/ui.json`: each screen at each size under its CanvasScaler, as Godot's ui check (off-screen, cut text, overlap, font size, contrast, gamepad navigation, touch, longer text). Fix with anchors and layout groups, not by moving things for one size |
   | Animator Controllers, clips, models, code that drives animation | `tools/gv-unity.sh anim`: `anim_unreachable_state`, `anim_param_missing` (a transition waits on a parameter that was renamed away), `anim_param_unknown` (`SetTrigger("Attack")` with no such parameter: Unity only warns), `anim_broken_binding` (a clip's curves point at a bone the model doesn't have: rename the curve paths or the bone back, don't delete the curves), `anim_no_receiver`, `anim_loop_snap` |
   | Save and load code, anything a save should keep | `tools/gv-unity.sh save verify/save.json`: changes the listed values, calls the game's own save, reopens the scene, calls load, compares. `save_lost_value` says when a value came back as the fresh scene's (never saved, or never loaded): add it to the save data, don't take it out of the check |
   | Anything you can see: art, lighting, materials, UI layout | `tools/gv-unity.sh shots verify/shots.json`: renders each shot (needs a GPU) and compares it with `verify/baselines`, forgiving GPU noise and one-pixel shifts. On `shot_changed`, open the compare sheet it names (baseline, new, changes in red). If the change was wanted, ask the person to look, then `--accept NAME`; never accept to make the check pass |
   | Imported models and textures, CREDITS.md | `tools/gv-unity.sh assets verify/assets.json`: size per type (a model 100 times too big was made in centimetres: fix the Scale Factor, not the prefab's scale), lying down, pivot, triangles, materials, collision; texture size, mipmaps, pixel art imported blurred; a credits row for every asset |
   | Sounds, AudioSources, mixer groups | `tools/gv-unity.sh audio verify/audio.json`: loudness and peaks per category, `audio_heard_everywhere` (Logarithmic rolloff still loud at max distance: Unity stops lowering it there), range, mixer group, unused sounds |
   | Colours that must be told apart (player, enemies, keys, team colours) | `tools/gv-unity.sh a11y verify/a11y.json`: each listed group under three kinds of colour blindness; `a11y_colors` names the pair that looks alike. Change a colour or add a shape or icon, don't drop the pair |
   | Translations (PO files) | `tools/gv-unity.sh l10n [CONFIG]` (default: `Assets/**/*.po`): missing translations, unknown keys, placeholders like `{0}` dropped, text too long to fit |
   | Anything that runs every frame or spawns things | `/gvu-perf`: perf (frame time, hitches), startup (load time, memory), soak (objects piling up over minutes) |
   | Input actions, controls code, Player settings | `tools/gv-unity.sh input`: `input_missing` (an action or Input Manager axis the code asks for doesn't exist), `input_legacy_disabled` / `input_system_disabled` (the Active Input Handling setting turns off what the code uses), unbound, shared, no gamepad, no rebinding |

   | Scenes in the build, scene loads by name, Resources, StreamingAssets, editor code | `tools/gv-unity.sh export` (no editor start): `export_scene_not_in_build` (`LoadScene("Credits")` with Credits not in Build Profiles: add it, don't change the name in code unless it's a typo), `export_resource_missing`, `export_data_missing`, `export_editor_code` (UnityEditor outside an Editor folder or `#if UNITY_EDITOR`: compiles here, breaks the build) |
   | Buttons and other UnityEvents, renamed methods, objects found by name | `tools/gv-unity.sh health` (no editor start): `connection` (an event calls a method its script no longer has: point it at the new name), `node_path` (`Find("...")` of an object no scene has), unused files (notes: ask before deleting) |
   | ScriptableObject data (items, enemies, levels) | `tools/gv-unity.sh data verify/data.json` (no editor start): ranges, required fields, allowed values, unique ids, references that exist, and a table of every value side by side |
   | Anything a Steam Deck player sees or presses | `tools/gv-unity.sh handheld`: every ui check at 1280x800, `handheld_no_gamepad`, `handheld_stretch` (no Canvas Scaler, or Constant Pixel Size), text fields that need the on-screen keyboard |
   | Netcode for GameObjects or Mirror RPCs, network code | `tools/gv-unity.sh rpc` (no editor start): `rpc_sender` (an RPC any client may call that never checks `SenderClientId`: check it, or set `InvokePermission = RpcInvokePermission.Owner`), `rpc_param` (an object a client picks: send an id), `rpc_objects` (BinaryFormatter or Json.NET type names: the sender picks the types) |
   | Modular kit prefabs (walls, doorways, floors, stairs) | `tools/gv-unity.sh pieces verify/pieces.json`: `piece_collision_box` (the collider stops short of the mesh or reaches far past it), `piece_zfight` (faces that flicker), `piece_passes` (a `must_fit` body can't get through: widen the opening), `piece_blocks`, `piece_top`, `piece_climb`. Same keys as Godot's piece config |
   | A model's size, pivot, rig or held points to look at | `tools/gv-unity.sh sheet verify/sheet.json` (needs a GPU): front, side and top views with bounds, size, bones and named points in `reports/gv/sheet_*.png`; open the picture and look before saying it's right |

   A quick look at only what changed: `tools/gv-unity.sh changed` loads what changed since HEAD (or `changed main`) and everything that depends on it. Before guessing a class, field, action or scene name, read `PROJECT_MAP.md` (`tools/gv-unity.sh map` writes it).

3. After changes to controls, movement, physics or levels, play it: `/gvu-playtest` (random input, recorded replays, determinism, in real play mode).
4. If the project has tests: `tools/gv-unity.sh test` runs the EditMode tests (`--playmode` for PlayMode). `test_failed` quotes the test and its message. It needs the Unity Test Framework package (`com.unity.test-framework`); without it the run is "not run".
5. Each run takes about 10 to 30 seconds (Unity starts each time). Quote the "Looked at" line and every fail finding.

Exit 0 passed, 1 failed, 2 not run. A run that looked at nothing (exit 2: the editor had the project open, no licence, no tests) is not a pass: say what stopped it. Never loosen a limit or edit the config to make a check pass: limits are the user's call. `--accept-known` and `--new` work as in Godot's `gv` (known findings in `verify/known/`).
