# Engines

Game-Dev-Verify started on Godot and now runs on Godot, Unity and Unreal. Each engine has its own command and
skills; the reports, exit codes, dashboard, known findings, design-brief grader and rules are shared.

## Which checks run where

| Check | Godot `gv` | Unity `gv-unity` | Unreal `gv-unreal` |
|---|:-:|:-:|:-:|
| **Every change** | | | |
| `load` | ✅ | ✅ | ✅ |
| `changed` | ✅ | ✅ | ✅ |
| `test` | ✅ | ✅ | ✅ |
| `scenarios` | ✅ | ✅ | ✅ |
| `flaky` | ✅ | ✅ | ✅ |
| `health` | ✅ | ✅ | ✅ |
| `map` | ✅ | ✅ | ✅ |
| `rpc` | ✅ | ✅ | ✅ |
| **Levels and worlds** | | | |
| `level` | ✅ | ✅ | ✅ |
| `pieces` | ✅ | ✅ | ✅ |
| `level2d` | ✅ | ✅ | — (no Paper2D) |
| `tiles` | ✅ | ✅ | — (no Paper2D) |
| `physics` | ✅ | ✅ | ✅ |
| **Characters and animation** | | | |
| `anim` | ✅ | ✅ | ✅ |
| `fit` | ✅ | ✅ | ✅ |
| `anim2d` | ✅ | ✅ | — (no Paper2D) |
| `sheet` | ✅ | ✅ | ✅ |
| **Look, sound and content** | | | |
| `ui` | ✅ | ✅ | ✅ |
| `handheld` | ✅ | ✅ | ✅ |
| `l10n` | ✅ | ✅ | ✅ |
| `shots` | ✅ | ✅ | ✅ |
| `audio` | ✅ | ✅ | ✅ |
| `assets` | ✅ | ✅ | ✅ |
| `data` | ✅ | ✅ | ✅ |
| `a11y` | ✅ | ✅ | ✅ |
| `input` | ✅ | ✅ | ✅ |
| **Play, multiplayer and performance** | | | |
| `replay` | ✅ | ✅ | ✅ |
| `monkey` | ✅ | ✅ | ✅ |
| `bot` | ✅ | ✅ | ✅ |
| `ai` | ✅ | ✅ | ✅ |
| `blueprint` | — | — | ✅ |
| `gameplay` | ✅ | ✅ | ✅ |
| `determinism` | ✅ | ✅ | ✅ |
| `multiplayer` | ✅ | ✅ | ✅ |
| `dedicated` | ✅ | ✅ | ✅ |
| `gas` | — | — | ✅ |
| `gas_prediction` | — | — | ✅ |
| `gas_batch` | — | — | ✅ |
| `travel` | ✅ | ✅ | ✅ |
| `coop` | ✅ | ✅ | ✅ |
| `save` | ✅ | ✅ | ✅ |
| `export` | ✅ | ✅ | ✅ |
| `build` | ✅ | ✅ | ✅ |
| `startup` | ✅ | ✅ | ✅ |
| `perf` | ✅ | ✅ | ✅ |
| `soak` | ✅ | ✅ | ✅ |
| **Progress and setup** | | | |
| `brief` | ✅ | ✅ | ✅ |
| `dashboard` | ✅ | ✅ | ✅ |
| `measure` | ✅ | ✅ | ✅ |
| `init` | ✅ | ✅ | ✅ |
| `all` | ✅ | ✅ | ✅ |
| `again` | ✅ | ✅ | ✅ |
| `eyes` (live game for an agent, MCP) | ✅ | — | — (Unreal MCP runs the checks in the open editor instead) |

Every row with a tick is covered by that engine's planted-bug suite ([tests/planted/](../tests/planted/)) or its
example tests. Unreal has no 2D checks on purpose: Paper2D gets little development and few Unreal games use it.

## How it is split

| Layer | Where | Engine-specific? |
|---|---|---|
| Skills (what to run, how to read it, the rules) | `skills/` | No: they name `gv.sh` commands and report fields |
| Report format, exit codes, run history | [report-format.md](report-format.md) | No |
| Dashboard | `core/dashboard.py` | No: reads reports only |
| Known findings (`--accept-known`, `--new`), trends | `core/findings.py`, `core/postrun.py` | No: the wrapper runs it on the report a check names in `reports/gv/.last` |
| Accessibility check | `core/a11y.py` | No: colours, PNGs and subtitle files |
| Design-brief tags (`<!-- gv: CHECK ARGS -->`) | `skills/gv-brief` | No: the tag names a `gv.sh` command |
| Skill tests and behaviour evals | `tests/skills`, `evals/` | No |
| MCP server | `mcp/gv_mcp.py` | Partly: runs `gv.sh`; the "eyes" bridge talks to a game-side server |
| The checks themselves | `addons/game_dev_verify/` | Yes: they look inside the running engine |
| The wrapper | `bin/gv.sh` | Partly: it launches the engine |

## One command and one skill set per engine

Engines differ most where an agent needs help: setting a check up, reading a finding, and fixing it (a
held item goes on a BoneAttachment3D in Godot, under the hand bone in Unity, on a socket in Unreal). So
each engine gets its own command and skills: `gv` and the `gv-*` skills for Godot, `gv-unity` with
`gvu-*` skills, `gv-unreal` with `gvx-*` skills. They share the report format, the dashboard, the brief
grader, known findings, trends, the accessibility check and the rules every skill follows (never loosen
a limit; a check that looked at nothing is not a pass).

## What an engine adapter provides

1. **A wrapper** (its own command name) with the same commands where the engines agree (`load`, `test`, `level`, `anim`, `ui`, `shots`, `replay`, ...), the
   same arguments (`CONFIG`, `--only`, `--out`) and the same exit codes, each run time-boxed.
2. **Reports** in [the format](report-format.md), in `reports/gv/`, each named in `reports/gv/.last`, and a
   run of `core/postrun.py` after each check.
3. **Checks** that measure the same things. Each Godot check's config is JSON with the same keys an
   adapter can reuse: bone names, limits in metres and degrees, and node paths become object paths.

## Unity

`bin/gv-unity.py` (with `gv-unity.sh` and `gv-unity.cmd`) finds the editor the project asks for in
`ProjectSettings/ProjectVersion.txt` (or `UNITY`), runs it with `-batchmode -nographics -executeMethod
GameDevVerify.Gv.Run`, prints the check's own lines (`GV| ` in the log) and compile errors, and runs the
same post-run step as `gv`. The checks are C# in an editor-only package,
[unity/Packages/com.gamedevverify.unity](../unity/Packages/com.gamedevverify.unity), which writes reports
in the shared format. [unity/Example](../unity/Example) is a Unity 6 project with planted bugs.

| Command | Status |
|---|---|
| `load` | Compile errors (from the log, when Unity can't start the check), missing scripts, deleted references, missing shaders, errors logged while loading, broken assets |
| `test` | Unity Test Framework EditMode or PlayMode tests, through `-runTests` and its NUnit results |
| `physics` | Physics stepped from a script (no play mode): falls, overlaps at spawn, bodies that never rest, thin box colliders a fast ball passes |
| `ui` | uGUI screens at each size under their CanvasScaler: the Godot ui check's findings, with uGUI navigation (in its own assembly, compiled only with com.unity.ugui) |
| `input` | `.inputactions` assets and the Input Manager's axes against the C# code, and the Active Input Handling setting |
| `level` | A NavMesh baked in memory from the colliders: reach from start markers to goals, door clearance per body, markers inside geometry, budgets (the Godot level config's keys) |
| `anim` | Animator Controllers (unreachable states, conditions on missing parameters), clips against models (curves on renamed bones, events with no receiver, loops that snap), and the code's `SetTrigger`/`Play` names |
| `save` | The game's own save and load methods, called in edit mode with the scene's scripts woken: changed values compared after a fresh reopen and load |
| `shots` | Unity renders each shot (with a GPU, overlay canvases drawn by the camera); `core/shots.py` compares it with the baseline. The comparison is engine-neutral and matches Godot's GVShots |
| `assets` | Models (size per type, centimetres, lying down, pivot, triangles, materials, collision), textures (size, power of two, mipmaps, pixel art), a credits row per asset (the Godot asset audit's config) |
| `audio` | Unity hands each clip's samples to `core/audio.py` (loudness and peaks, shared with any engine); in Unity: 3D rolloff heard everywhere or out of range, mixer groups, unused sounds |
| `monkey`, `determinism`, `replay`, `bot` | Real play mode in batch mode (the run's state survives the script reload in a file); fixed frame time and seed; virtual Input System devices; errors, NaN, falling out, snapshots. A recorder in the editor menu writes replays; the bot steers the move stick along a NavMesh baked in memory |
| `gameplay`, `travel`, `ai` | [Play checks](play-checks.md) in the same play mode: Unity writes down what it saw, `core/play_rules.py` judges it, as on Godot |
| `multiplayer`, `dedicated` | [Networking](play-checks.md#multiplayer) with Netcode for GameObjects: every peer a built player, run and judged by `core/net_run.py`, as on Godot |
| `perf`, `soak` | The same play mode with the monkey's random inputs. perf: main-thread time per frame (batch mode doesn't render, so the GPU isn't measured), the slowest 5% against a budget, hitches; the runner's own time is taken off; garbage per frame is a note only (the editor makes ~11 KB a frame of its own). soak: game time at 60 frames a second, sampled: GameObjects climbing steadily fail; memory and frame time growing late warn; shorter than `min_seconds` is never a pass |
| `a11y`, `l10n` | The shared core's, no editor: colours, and PO translation tables (`Assets/**/*.po` by default) |
| `startup` | Each scene opened after an empty one: load time, memory added, texture memory as imported, the biggest files (scripts left out). The editor's load, not a build's: for comparing scenes |
| setup | `measure` (player bodies, markers, rigs, screens, input, sounds, settings), presets `action-3d` and `topdown-3d` with `init`, the `gvu-setup` skill, and a GitHub Actions template (`ci/github/game-dev-verify-unity.yml`; needs the project's Unity licence as a secret, so it isn't run here) |

The editor can't have the project open while a check runs (batch mode would refuse it); the command says so.

## Unreal

`bin/gv-unreal.py` (`.sh`, `.cmd`) runs `UnrealEditor-Cmd PROJECT -run=pythonscript` headless (`-NullRHI`)
with the checks in a content-only plugin, `unreal/Plugins/GameDevVerify`: editor Python (the engine's
Python Editor Script Plugin). [Runtime tree identity](unreal.md#runtime-tree-identity), [dedicated servers](unreal.md#dedicated-server) and
[GAS](unreal.md#gameplay-ability-system) build optional native helpers under `Saved/`. The engine comes from `UNREAL`, else
the version the `.uproject` names, from the Epic launcher's list. `gv-unreal install` copies the plugin
and enables it with its two engine plugins.

| Command | What it checks |
|---|---|
| `multiplayer` | [Listen server and clients](unreal.md#multiplayer) with replication, server authority, RPC effects, player synchronisation and desync checks |
| `dedicated` | [Dedicated PIE server](unreal.md#dedicated-server) with late joins, disconnects, reconnects and state checks |
| `gas` | [Gameplay Ability System](unreal.md#gameplay-ability-system) activation, costs, cooldowns, tags and effects |
| `gas_prediction` | [GAS prediction](unreal.md#gas-prediction), server commits, corrections and rollback |
| `gas_batch` | [Overlapping GAS predictions](unreal.md#gas-batches), nested activations and packaged network sessions |
| `travel` | [Map travel](unreal.md#map-travel), local possession and persistent state across level changes |
| `ai` | [Enemy AI](unreal.md#enemy-ai) including Behavior Trees, detection, navigation paths, pursuit and damage events |
| `blueprint` | [K2 graphs](unreal.md#blueprint-logic), execution wires, custom event reachability and Blueprint Interface handlers |
| `gameplay` | [Gameplay scenarios](unreal.md#gameplay-scenarios) with measured outcomes in Play In Editor |
| `load` | Every asset under `/Game` loaded, every Blueprint compiled, every map opened. The log's errors and warnings are sorted by the asset being loaded (a marker is logged before each); the asset registry's dependencies catch references Unreal drops quietly (a material instance whose parent is gone). `load_missing_reference`, `load_missing_class`, `load_blueprint_error`, `load_empty_mesh`, `load_broken_asset`, `load_error` |
| `test` | Automation tests (`-ExecCmds "Automation RunTests Project."`), read from the exported `index.json`: `test_failed`, `test_skipped`. `Project.Maps.PIE` comes with the engine and plays each map |
| `input` | Enhanced Input: Input Actions and mapping contexts (unmapped, deleted, shared keys, no gamepad, no keyboard), the player input class, player-mappable keys |
| `assets` | Static meshes and textures against rules per type (the Godot and Unity config, in metres with height up), credits through the shared `core/credits.py` |
| `level` | Runs in the editor rather than a commandlet (`-ExecCmds "py ..."`, stopped by `-TestExit` when the check logs `GV\|done`): navigation builds over editor ticks, set to the config's agent and a cell a quarter of its radius in memory; reach, door clearance, stuck markers (capsule overlaps), budgets |
| `audio` | Loudness and peaks through the shared `core/audio.py` (it reads each SoundWave's source WAV, from its import data), sound classes, unused sounds; placed AudioComponents with no attenuation or a range outside `range_3d` |
| `physics` | Plays each map (Play In Editor, no window) and watches every simulating body; probe balls added in memory are fired at thin walls and floors. Unreal pushes overlapping bodies apart gently, so `max_speed` 1 (sideways and up only) catches them. On fixed 1/60 s frames (`-UseFixedTimeStep -FPS=60`): on the machine's own frame rate, one slow frame let a probe ball pass the thick wall |
| `shots` | Runs with rendering on (`-RenderOffscreen`): a SceneCapture2D at each camera, with auto exposure, motion blur and temporal AA off, captured until two captures match; the comparison is the shared `core/shots.py` |
| `anim` | AnimSequences against the skeletal meshes that play them (same or compatible skeleton), loop seams through AnimPose at the start and the exact end; Anim Blueprint graphs aren't readable from Python, so state machines aren't checked yet |
| `ui` | Each widget is created in a play session (`WidgetLibrary.Create` through `call_method`: Python hides it) so Slate measures text with the real fonts; with no window there's no real geometry, so the layout at each size is worked out from those sizes and the panels' slots (canvas, boxes, overlay, size box, button, border) under the project's DPI rule. The tree is reached from any widget marked Is Variable (the tree itself is protected) |
| `save` | Two play sessions: change values (Blueprint variables through the Set ... Property By Name functions, since they aren't editable on instances), call the save function or custom event, start fresh, call load, compare |
| `measure`, `init` | What setup needs, for the gvx-setup skill: Character Blueprints' capsules and movement numbers from their default objects (the pawn each map's game mode spawns first), labelled markers, cameras and player starts per map, skeletal meshes with the animations on their skeleton, widgets, Input Actions, SaveGame variables and save or load functions and events (Python lists a Blueprint's own on its default object, in snake case: the engine's own are left out). `init` writes `verify/*.json` from `unreal/presets` and never overwrites one. CI: `ci/github/game-dev-verify-unreal.yml`, for a self-hosted runner (GitHub's machines have no Unreal) |
| `monkey`, `determinism`, `replay`, `bot` | Play In Editor with `-UseFixedTimeStep -FPS=60`; Enhanced Input actions injected into the player each frame (the input subsystem is found by iterating objects: Python has no getter for it); errors read back from the log; replays name actions (`/Game/Input/IA_Move`) where Unity's name device controls |
| `perf`, `soak` | The same PIE runs with random inputs. perf: time per frame outside gv's own work, offscreen rendering included. soak: sampled actors (climbing steadily fails), the process's private memory and frame time (growing late warns); shorter than `min_seconds` is never a pass |
| `a11y`, `l10n` | The shared core's, no editor: colours, and the localisation dashboard's PO export (`Content/Localization/**/*.po` by default) |
| `startup` | Each map opened after an empty level: load time, the process's memory added, texture memory estimated from size and compression, the biggest packages (the asset registry's dependencies). The editor's load, not a cooked build's |

`unreal/Example` is Blueprint-only, built by editor Python, with three assets deleted on purpose. A
planted failing test would need a C++ module (and a compiler for everyone running the demo), so the
failing-test path is covered by a unit test on a written report instead. Tested on Unreal 5.9.

### Inside the open editor: the GameDevVerify toolset (Unreal 5.9)

Unreal 5.9 ships a Toolset Registry (editor functions offered to AI agents) and Unreal MCP, an MCP
server in the editor that offers every registered toolset. The plugin's `init_unreal.py` registers
`gv_unreal.toolset.GameDevVerifyToolset` when the editor starts, with three tools:

| Tool | What it does |
|---|---|
| `list_checks` | The checks, what each finds, and the configs in `verify/` |
| `run_check(check, config, options)` | Runs a check in the open editor and returns its verdict and findings as JSON; writes the same reports as gv-unreal |
| `read_report(check)` | The last `reports/gv/CHECK.md` |

The checks are the same code (`gv_unreal/dispatch.py`), run by `gv_unreal/live.py`, which waits for
the check on the editor's asyncio loop. The headless run quits the editor when a check is done; here,
`common.done()` hands the result back to the waiting tool call instead. The differences:
- It refuses while play in editor runs, and, for checks that open maps, while a map has unsaved changes.
  The map that was open is opened again afterwards.
- The play checks and physics can't use `-UseFixedTimeStep`, a start-up flag. Instead, the engine's fixed frame
  rate is set to 60 for the run (every frame exactly 1/60 s, at real speed) and then put back to the
  project's `DefaultEngine.ini` value. Python can't read the value it had, so a fixed frame rate set
  only in this editor session is lost.
- A check that raises inside a tick never says it's done, so the tool watches the log for a Python
  error from `gv_unreal` and returns it rather than waiting out its timeout.

Each check takes 1 to 15 seconds here, against 15 to 60 headless, most of which is the editor
starting. The headless command stays: for CI, for older engines, and when no editor is open.
