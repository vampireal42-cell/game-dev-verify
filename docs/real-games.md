# Tried on real games

game-dev-verify was built and tested on small games made for it. This is the record of running it on
real open-source games made by other people, what it found, and what was wrong in game-dev-verify itself.
Run on 2026-12-18 with Godot 4.7.2, Unity 6000.7.0f1 and Unreal 5.9.

## The games

| Engine | Game | Source and licence | What ran |
|---|---|---|---|
| Godot | 3D platformer, truck town, 2D platformer, Dodge the Creeps | godotengine/godot-demo-projects, MIT | load, health, input, startup, export, l10n, measure; the 3D platformer also level, physics, monkey, bot, perf |
| Godot | Starter Kit 3D Platformer | KenneyNL, MIT | the same, and level, physics, monkey, bot, perf |
| Godot | 3D third-person controller | gdquest-demos, MIT code, CC-BY art | load, health, input, startup, export, l10n, measure |
| Unity | Bagel Game | Unity-Technologies, Unity Companion License | load, input, anim, startup, measure, monkey, perf |
| Unreal | Warehouse Wreckage (Blueprint only) | denyskryvytskyi, no licence file | load, input, anim, startup, measure |
| Unreal | Stack'O'Bot (C++) | Epic's sample, mirrored by johnlogostini | nothing: its C++ needs the Windows SDK, which this machine doesn't have (see below) |

## True findings (the games' own problems)

- Every Godot demo: no export presets, so none of them can be exported as it is (`export_no_presets`).
- GDQuest's controller: the camera keys Q, E, R and F are never bound. The code adds them only to actions
  that don't exist yet, but the project already defines those actions with gamepad buttons only
  (`input_no_keys`). The mouse still turns the camera.
- Kenney's platformer: the platforms use trimesh colliders, which have no inside, so a fast object passes
  through them (`physics_tunnel`).
- Truck town: `back` and `toggle_controls` share gamepad button 6. Dodge the Creeps: `start_game` has no
  gamepad button. The 2D platformer has an action (`splitscreen`) nothing uses.
- Bagel Game: `UI/Submit` and `UI/SubmitDelayed` share a key (probably meant).

## What was wrong in game-dev-verify, and fixed

| Engine | Problem | Fix |
|---|---|---|
| Godot | bot crashed when its goal was picked up (a coin frees itself) | a goal that disappears when touched counts as reached |
| Godot | load failed GDQuest's game on errors from the headless renderer's stand-in | those errors are skipped: they aren't the game's |
| Godot | level: 24 (Kenney) and 33 (demo) floating fails on coins and platforms | pickups are skipped; `allow_platforms` for platformers; a hint when many float |
| Godot | level: reach failed every coin in a platformer (a navmesh can't jump) | `"jump": {"height", "distance"}` links floors where a jump reaches, and goals over gaps count when a jump gets there |
| Godot | level: a coin 12 m above the floor passed reach (height was never checked) | reach checks the body's height plus its jump |
| Godot | level: the navmesh used the preset's agent size, not the measured player's | the size comes from the first `must_fit` body |
| Godot | level: a container node ("Coins") counted as a goal; reach with no start marker was a quiet note | groups are skipped; no start anywhere is a warning |
| Godot | physics said NOT RUN after probing 18 colliders | the probes count |
| Godot, Unity | fullscreen, mouse-only and XR pointer actions warned for having no gamepad binding | notes |
| Unity | `m_Sidewalk`-style names were listed as markers | only capitalised prefixes (`Spawn_`) count |
| Unreal | load failed maps whose baked lighting (`_BuiltData`) isn't in git | skipped: Build Lighting makes it |
| Unreal | a C++ project stopped with no reason given | gv-unreal builds the editor modules first, and gives the editor's own message or the missing SDK as the reason |
| Unreal | input on a game with no Input Actions said only "nothing checked" | it says the game reads keys directly |

Before the fixes, about 180 of the roughly 200 failures and warnings on these games were wrong. After
them, none that we know of are.

## Still open

- Godot's 3D platformer demo: reach can't get to four coins (53 to 56) 6 to 8 m from any floor, and the
  bot couldn't get there either (it fell into a pit 46 m away). Not yet known whether they are reachable.
- Warehouse Wreckage: two showcase maps have a sky sphere with no mesh (`load_empty_mesh`), not checked by hand.
- Stack'O'Bot: needs Visual Studio's "Game development with C++" workload (the Windows SDK) to build.
- The Unity and Unreal games were only checked without configs, plus the monkey and perf on Bagel's menu.
  Their play checks (bot, level, physics) still need each game's setup.
