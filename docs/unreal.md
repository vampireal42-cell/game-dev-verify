# Game-Dev-Verify on Unreal

Unreal Engine 5 has its own command and skills. The main plugin runs editor Python.
[Runtime tree identity](#runtime-tree-identity), [dedicated servers](#dedicated-server) and [GAS](#gameplay-ability-system) also build native helpers with Unreal’s C++ toolchain.

```bash
game-dev-verify/bin/gv-unreal.sh install /path/to/unreal/project  # plugin, tools/gv-unreal.sh, gvx-* skills
cd /path/to/unreal/project                                        # close the Unreal editor on it first
tools/gv-unreal.sh load       # every asset, Blueprint and map: deleted references, missing parents, empty meshes
tools/gv-unreal.sh input      # Enhanced Input: unmapped actions, shared keys, no gamepad, no rebinding
tools/gv-unreal.sh assets verify/assets.json    # mesh scale (made in metres?), pivots, textures, pixel art, credits
tools/gv-unreal.sh level verify/level.json      # navigation reach to every goal, doors each body fits through
tools/gv-unreal.sh audio verify/audio.json      # loudness, clipping, sound classes, sounds heard everywhere
tools/gv-unreal.sh physics verify/physics.json  # bodies falling out of the world, overlapping, tunnelling
tools/gv-unreal.sh shots verify/shots.json      # screenshots against baselines (needs a GPU)
tools/gv-unreal.sh anim verify/anim.json        # animations on the wrong skeleton; each character's sequences frame by frame: feet, pops, loops, held items
tools/gv-unreal.sh fit verify/anim.json         # where each held item should sit in the hand over every frame, as a socket transform
tools/gv-unreal.sh coop verify/coop.json        # a listen server and clients in the editor: steps, what each peer sees, desync, lag
tools/gv-unreal.sh multiplayer verify/multiplayer.json # replication, authority, RPCs, player sync and desync
tools/gv-unreal.sh dedicated verify/dedicated.json   # late joins and reconnects
tools/gv-unreal.sh gas verify/gas.json               # Gameplay Ability System
tools/gv-unreal.sh gas_prediction verify/gas_prediction.json  # client prediction and reconciliation
tools/gv-unreal.sh gas_batch verify/gas_batch.json   # simultaneous casts and nested prediction keys
tools/gv-unreal.sh travel verify/travel.json         # level changes and persistent progress
tools/gv-unreal.sh ui verify/ui.json            # UMG at several screen sizes: off screen, cut text, contrast, focus
tools/gv-unreal.sh save verify/save.json        # the game's save and load, round trip: values that don't come back
tools/gv-unreal.sh monkey verify/monkey.json    # random input presses: Blueprint runtime errors, falling out
tools/gv-unreal.sh bot verify/bot.json          # walks to each goal with the real controls
tools/gv-unreal.sh blueprint verify/blueprint.json # execution paths, custom events and interface handlers
tools/gv-unreal.sh ai verify/ai.json           # Behavior Trees, detection, paths, chasing and attacks
tools/gv-unreal.sh gameplay verify/gameplay.json # verify what changes after each action in play
tools/gv-unreal.sh test       # the project's automation tests (Project.Maps.PIE plays each map)
tools/gv-unreal.sh export     # default map, cook list, data files not staged, game modules that need the editor
tools/gv-unreal.sh health     # redirectors left by renames, assets nothing refers to
tools/gv-unreal.sh data verify/data.json        # data tables, data assets and Blueprint defaults against rules
tools/gv-unreal.sh handheld   # every UI check at 1280x800, actions with no gamepad button, text fields
tools/gv-unreal.sh rpc        # Server RPCs without validation or taking object pointers (C++)
tools/gv-unreal.sh pieces verify/pieces.json    # kit meshes: collision vs mesh, z-fighting, who fits through
tools/gv-unreal.sh sheet verify/sheet.json      # front, side and top views with bounds, bones and points
tools/gv-unreal.sh brief verify/brief.md        # each line of the design brief: built, broken, missing or unchecked
tools/gv-unreal.sh changed    # changed assets and dependents, or a fresh editor build and full load for C++
tools/gv-unreal.sh map        # PROJECT_MAP.md: maps, Blueprints, widgets, input, C++ classes for agents
tools/gv-unreal.sh all        # load, then every check with a config in verify/
tools/gv-unreal.sh init action-3d   # starter configs in verify/ (or topdown-3d); then measure fills them in
tools/gv-unreal.sh measure    # the player's size and speeds, markers, cameras, rigs, widgets, input, save events
```

| Skill | When |
|---|---|
| `gvx-verify` | After any change to an Unreal project: load everything, input, assets, level reach and doors, audio, physics, screenshots, animation, UI, save and load, colours, translations, the automation tests. |
| `gvx-perf` | Unreal: frame time and hitches in play, map load time and memory, a long soak for actors that pile up. |
| `gvx-setup` | Installs into an Unreal project and sets up the checks: a preset, then real numbers from `gv-unreal measure` (the player's capsule and speeds, markers, cameras, rigs, widgets, input, save events), then a short interview. |
| `gvx-playtest` | Plays an Unreal game by itself: random input, a bot that walks to each goal, replays, determinism. |

Each run starts the editor headless (about 15 to 60 s); `tools/gv-unreal.sh warm` keeps one open for the checks
that follow (1 to 10 s a check, play checks longer; `stop` closes it, or it quits after 5 idle minutes). Use it for
checks with no edits in between: an editor that's open doesn't see assets changed on disk by another. [unreal/Example](../unreal/Example) is a small
project with a bug of each kind planted. Tested on Unreal 5.9.

## Multiplayer

Run `tools/gv-unreal.sh multiplayer verify/multiplayer.json` or
`tools\gv-unreal.cmd multiplayer verify/multiplayer.json`. This starts a listen server and clients
in separate Play In Editor worlds in one editor process, using Unreal's network driver. The
[example](../unreal/Example/verify/multiplayer.json) includes a client requesting a name change
from the server and the server sending a HUD update to one client.

```json
{
  "scene": "/Game/Maps/L_Coop",
  "adapter": "verify/multiplayer_adapter.py",
  "clients": 2,
  "frames": 90,
  "stable_frames": 5,
  "steps": [
    {"name": "joined", "kind": "player_sync", "tolerance": 0.1},
    {"name": "show box", "kind": "replication", "do": {"host": "show"},
     "key": "CoopBox:hidden", "value": false},
    {"name": "server owns box", "kind": "authority", "actor": "CoopBox",
     "do": {"client1": "guarded_hide"}, "key": "CoopBox:hidden"},
    {"name": "rename", "kind": "rpc", "do": {"client1": "rename"},
     "args": {"name": "RunnerOne"}, "on": "host", "key": "players.client1.name", "value": "RunnerOne"},
    {"name": "box aligned", "kind": "desync", "key": "CoopBox:location", "tolerance": 0.05}
  ]
}
```

Each step records a baseline, runs its action once on the selected peer, then observes the result.
Use `host`, `client1`, `client2` and so on. The default window is 90 frames at 60 Hz. The last
five frames must all pass. Override `frames` or `stable_frames` globally or per step. Authority
checks run immediately after the action and on every frame, so a later server correction cannot
hide a protected write. An `exclusive` RPC watches every other peer the same way. At most 32 clients. Increase the window for slower connections. The optional `network` object
accepts `latency_ms`, `jitter_ms` and `loss` (0 to 1). The default connection and total timeouts
are 20 and 120 wall-clock seconds.

| Kind | What must hold |
|---|---|
| `replication` | A host action must change the specified key to the expected value on the host and every client. A missing baseline or one already at the expected value fails. |
| `authority` | The actor must replicate and have authority only on the host. Use an Outliner label or `players.client1` for that player's PlayerState. With a client action, specify a protected key that must stay unchanged across peers. |
| `rpc` | A client action must produce the expected change on the host, or a host action on the named client. Set `exclusive` to true to require every other peer's value to stay unchanged on every frame, so a wrong recipient that is put right a moment later still fails. Only the value of `key` is seen: an RPC that changes nothing readable goes unnoticed. This tests the observable effect of a game RPC. The separate `rpc` command reviews C++ declarations. |
| `player_sync` | All peers must see the connected player IDs, names, pawn classes and correct local ownership. Pawn positions must match the host within `tolerance` metres (default 0.1). Roster order can differ. |
| `desync` | Each client must agree with the host on a key, including nested lists and dictionaries. Numeric tolerance applies to each component and defaults to zero. Missing values fail. |

Use `ActorLabel:property`, `ActorLabel:location` in metres or `players.client1.name` for built-in
observations. The [adapter](../unreal/Example/verify/multiplayer_adapter.py) supplies game actions
through `step(world, role, index, action, args)` and other keys through `state(world, role, index)`.
The role is `host` (index 0) or `client` (index 1 onwards). Keep each action in its assigned world.
Checks that only observe built-in state can omit the adapter.

See `reports/gv/multiplayer.json` for player IDs, per-peer baselines, observations and the first
failed frame in the checked window. A lost peer, changed player ID or failed action interrupts the
session. Zero completed steps gives exit 2. Use `coop` for existing smoke-test configs.

## Map travel

Run `tools/gv-unreal.sh travel verify/travel.json` to follow a route within one standalone
Play In Editor session. The [example](../unreal/Example/verify/travel.json) changes the gold
balance and opens a chest, visits a second map and returns to check both values.

```json
{
  "scene": "/Game/Maps/Town",
  "change": {"Hero:Gold": 250},
  "steps": [
    {"name": "take portal", "call": "Portal:Enter", "to": "/Game/Maps/Cave",
     "expect": {"Gate:Locked": false}},
    {"name": "return", "to": "/Game/Maps/Town", "preserve": ["Hero:Gold"]}
  ]
}
```

Supply full map package paths. A step can trigger your game’s zero-argument function or custom
event with `call`. Without it the verifier opens the destination directly. Each destination
must differ from the preceding map. The verifier waits for the correct map, the same GameInstance
and a locally possessed pawn. You can also require a full `pawn_class` path and check actor
properties with `expect`, including `Player:position` in metres.

Optional `change` values use the same actor labels and properties as `save`. The verifier
writes them in the starting play world and checks that every value actually changed.
Use `preserve` on a later arrival to compare against those measured values. Each step needs
`stable_frames` consecutive matching frames (default 5) within `frames` (default 300).
`tolerance` applies to numeric observations and defaults to zero. See `reports/gv/travel.json`
for maps, possession, positions, state and elapsed frames. This covers hard level changes.
It does not exercise streaming cells, seamless multiplayer travel or restarting the process.

## Gameplay Ability System

Run `tools/gv-unreal.sh gas verify/gas.json` with Unreal’s C++ toolchain installed. The CLI
builds GameDevVerifyGAS for the editor under `Saved/GVAbilities` and loads GameplayAbilities
for this editor process. The [example](../unreal/Example/verify/gas.json) grants two sample
abilities through an [adapter](../unreal/Example/verify/gas_adapter.py) on fresh PIE pawns.
For an ability already granted by your game, you can skip the adapter.

```json
{
  "scene": "/Game/Maps/Arena",
  "actor": "Player",
  "ability": "/Game/Abilities/GA_Dash.GA_Dash_C",
  "steps": [
    {"name": "dash", "activate": true, "expect": [
      {"key": "activated", "value": true},
      {"key": "attribute:HeroStats.Stamina", "op": "delta", "value": -20},
      {"key": "cooldown", "op": ">", "value": 0}
    ]},
    {"name": "recast blocked", "activate": true, "expect": [
      {"key": "activated", "value": false},
      {"key": "tag:Cooldown.Dash", "value": 1}
    ]}
  ]
}
```

Set `actor` to an actor label or use the default `Player` pawn. The helper also checks a
pawn’s PlayerState for an Ability System Component. Use a full native or Blueprint class path
for `ability`. Each step can try local activation, invoke `do` through the gameplay adapter,
or simply wait. Sampling follows `wait_frames` (default 1 at 60 Hz). For multiple independent
sessions use `runs` as in the example.

| Key | Observation |
| --- | --- |
| `granted`, `active` | Whether the class has a granted spec and whether that spec is active |
| `activated` | Result of this step's activation request. Pair it with a cost or effect assertion to check commitment |
| `attribute:SetClass.Property` | Current numeric value, including modifiers. Use `delta` for resource costs |
| `cooldown` | Seconds remaining according to the ability |
| `tag:Cooldown.Dash` | Owned tag count, including matching children |
| `stacks:/Game/GE_Buff.GE_Buff_C` | Total stacks of active effects of this exact class |

The report in `reports/gv/gas.json` records frames, values and delta baselines. Missing grants
cannot satisfy a blocked cast. Unknown tags and absent attributes cannot satisfy a zero check.
Use the standalone check for local rules and [GAS prediction](#gas-prediction) for networked casts.

## GAS prediction

Run `tools/gv-unreal.sh gas_prediction verify/gas_prediction.json` with Unreal’s C++ toolchain.
The CLI builds the same GAS editor helper as `gas`. It starts a listen server and one remote
client in a single PIE process. The client casts its own granted ability through GAS. The
verifier matches the server's copy of that player's pawn by PlayerState ID and checks that
both Ability System Components have the same replicated ability spec handle.

```json
{
  "scene": "/Game/Maps/Arena",
  "network": {"latency_ms": 50},
  "frames": 180,
  "stable_frames": 5,
  "steps": [
    {"name": "discount", "ability": "/Game/GA_Dash.GA_Dash_C", "outcome": "accept",
     "predict": {"attribute:HeroStats.Stamina": -10},
     "settle": {"attribute:HeroStats.Stamina": -6}},
    {"name": "blocked by server", "ability": "/Game/GA_Locked.GA_Locked_C", "outcome": "reject",
     "predict": {"attribute:HeroStats.Stamina": -10}}
  ]
}
```

Use instanced `LocalPredicted` abilities with replicated grants on the owning pawn or its
PlayerState. If setup is needed, set `adapter` to a Python file with `setup(server_pawn)`.
The verifier runs it once on the server. Your game determines whether the server accepts
or rejects each request. The config describes the expected result.

* `predict` gives the expected **changes** in numeric `attribute:`, `tag:` or `stacks:` keys.
  Both peers must first agree on the baseline. At least one value must change immediately
  on the client while the server is still unchanged. One step tests one cast.
* `accept` requires exactly one server commit with the client's prediction key and a client
  catch-up callback. Both peers must converge on the predicted deltas, or the `settle` deltas
  if supplied. Specify the same keys in both objects. The example predicts a cost of 10 and
  checks an authoritative cost of 6.
* `reject` requires a rejection callback for that key, zero matching server commits and a
  return to both baselines. A local refusal or an unchanged client cannot pass as a rollback.

The check samples the last `stable_frames` (default 5) of each `frames` window (default 90)
at a fixed 60 Hz simulation rate. Adjust the window for latency and the duration of tracked
effects. Per-step `tolerance` defaults to 0.0001. Network emulation accepts `latency_ms`,
`jitter_ms` and fractional `loss`. `connect_timeout` and `total_timeout` default to 20 and 120 seconds.
The report in `reports/gv/gas_prediction.json` includes the player ID, prediction and commit
keys, event frames, baseline, immediate observation and first failing or final sample.
Zero completed casts returns exit 2.

The [sample](../unreal/Example/verify/gas_prediction.json) includes a confirmed cost, a server
discount and a denied cast. It also plants a missing prediction, a double charge and a loose
tag that survives rejection. To test multiple predictions in flight, use [GAS batches](#gas-batches).

## GAS batches

Run `tools/gv-unreal.sh gas_batch verify/gas_batch.json` in a project with Unreal’s C++
toolchain. The default run uses PIE. For two independent Development game processes, supply
`--exe` as shown below. Both modes use a listen server and one owning client on the same machine.

The [sample](../unreal/Example/verify/gas_batch.json) predicts several abilities in one frame,
including repeated ability classes, a server discount, a rejected sibling, a three-level combo
and a rejected combo. It deliberately omits one prediction and one follow-up. Its `sample: true`
setting grants test abilities on the example pawn. Omit that setting for your own game and
grant the abilities through normal game logic.

```json
{
  "scene": "/Game/Maps/Arena",
  "casts": [
    {"name": "strike", "ability": "/Game/GA_Strike.GA_Strike_C",
     "outcome": "accept", "predict": {"attribute:HeroStats.Stamina": -10}},
    {"name": "combo", "parent": "strike", "ability": "/Game/GA_Combo.GA_Combo_C",
     "outcome": "accept", "predict": {"attribute:HeroStats.Stamina": -5}},
    {"name": "dash", "ability": "/Game/GA_Dash.GA_Dash_C",
     "outcome": "reject", "predict": {"attribute:HeroStats.Stamina": -15}}
  ]
}
```

* List casts in activation order. Only root casts are launched by the verifier. Your game
  must activate each child synchronously inside its parent's prediction window. Name the
  immediate parent with `parent` and list descendants before the next sibling.
* Each local activation needs a distinct prediction key. The probe checks the active parent,
  the base key of the chain and the combined client change before the server replies. Each
  ability should commit its own cost before activating children.
* The `predict` and optional `settle` deltas use the same fields as `gas_prediction`.
  Each acceptance needs one server commit for that class and key. Each rejection needs the
  client rejection event and no matching server activation. Both copies must reach the sum
  of accepted costs, including corrections and refunds. The default observation window is
  180 ticks with 5 stable ticks at the end. Use `frames`, `stable_frames`, `tolerance` and
  `total_timeout` (seconds, default 120) to tune the check.
* See `reports/gv/gas_batch.json` for the process IDs, player ID, per-key observations, immediate
  client state and final samples. A missing game, disconnected peer or incomplete session
  cannot produce a pass. PIE and packaged checks write to the same report path.

### Packaged Development sessions

For your own packaged project, copy `unreal/GAS/GameDevVerifyGAS` from the checkout (or
`tools/unreal-gas/GameDevVerifyGAS` after installation) into the project's `Plugins` folder.
Enable GameDevVerifyGAS and GameplayAbilities, then rebuild and cook a Development game
including the test map and ability assets. The runtime probe is opt-in. The module excludes
Shipping and Test targets. Standard `gv-unreal install` alone leaves it outside the game.

```powershell
tools\gv-unreal.cmd gas_batch verify/gas_batch.json --exe "D:\Build\Windows\Arena\Binaries\Win64\Arena.exe"
```

The command starts the actual game binary twice with `-nullrhi` on loopback. It checks for
two separate cooked processes, a shared player ID and the expected map. Game logs go to
`Saved/Logs/gas-batch-host.log` and `Saved/Logs/gas-batch-client.log`. Use a test map that
can start a listen session directly and give the client a pawn. This does not exercise a
standalone dedicated server binary, remote machines, matchmaking or asynchronous ability tasks.

To reproduce the packaged regression test from this checkout on Win64, use an empty output
directory outside the sample project. The helper builds both native targets and stages a
cooked game. The integration test checks the planted defects and then runs the clean batch.

```powershell
python tests/unreal/package_gas.py "C:\Program Files\Epic Games\UE_5.9\Engine" tmp/GVNet
$env:GV_GAS_EXE = (Resolve-Path "tmp/GVNet/Saved/StagedBuilds/Windows/GVNet/Binaries/Win64/GVNet.exe").Path
python tests/unreal/test_example.py UnrealExample.test_packaged_gas_batch
```

## Dedicated server

Run `tools/gv-unreal.sh dedicated verify/dedicated.json` with Unreal’s C++ toolchain installed.
The CLI builds GameDevVerifyNetwork under `Saved/GVNetwork` and starts a fresh editor.
Play In Editor runs an Unreal dedicated server with no local player and real loopback clients
in one process. This covers game networking within PIE. Packaged server startup, remote machines,
online account identity and persistent account recovery need separate testing.

Start with the [config](../unreal/Example/verify/dedicated.json) and
[adapter](../unreal/Example/verify/dedicated_adapter.py). Set `clients` to the initial count (default 1).
Each step needs a unique `name`, a server action `do`, optional `args` and a nonempty `expect`
object mapping adapter state keys to new values. The adapter receives the same arguments as
`coop`. The dedicated server has role `host`, index 0. Clients are numbered from 1.

* `late_join` runs the action and confirms each value changed on the server before asking Unreal
  to add the next client.
* `reconnect` takes an existing `client` such as `client2` offline by opening the map locally.
  The server and remaining clients must drop that player from their rosters before the action.
  The same PIE slot reconnects to the running server's port. A new PlayerState ID is allowed.

Each peer must agree on IDs, names, pawn classes, ownership and positions within 10 cm.
Expected state must agree for `stable_frames` (default 5) within `frames` (default 90)
after the rosters synchronise. Set a step's numeric `tolerance` if needed. The connection
deadline is `connect_timeout` (20 seconds) per phase and `total_timeout` (120 seconds)
for the session. See `reports/gv/dedicated.json` for before and after values, IDs and slots.
The example deliberately leaves its round tag on the server while visibility and movement
replicate. A run with zero completed transitions returns exit 2.

## Blueprint logic

Run `tools/gv-unreal.sh blueprint` or `tools\gv-unreal.cmd blueprint` to inspect authored graphs in
Blueprints, Widget Blueprints and Animation Blueprints under `/Game`. Unreal 5.9 reads the nodes and
pins without starting play or saving assets. Pass a config to narrow the scan or declare external
callers. For example, `tools/gv-unreal.sh blueprint verify/blueprint.json` uses settings like these.

```json
{
  "files": ["/Game/Play/BP_*"],
  "external_events": ["/Game/Play/BP_Game.SaveGame", "/Game/Play/BP_Game.LoadGame"],
  "strict_events": true,
  "strict_interfaces": true
}
```

| Finding | What to check |
|---|---|
| `blueprint_unconnected` | Look for a missing incoming execution wire, a loop with no entry, an empty custom or input event, or a Branch or Sequence that leads nowhere. A gap before a Sequence output that is used is a warning. A one-sided branch and a Sequence's spare last outputs are only notes, because they are usually intentional. The last call in a chain can end normally. |
| `blueprint_unreachable_event` | Nothing calls the custom event: no reachable call or linked output delegate in its own Blueprint, no call in another, and no map or animation that names it. A cycle of calls still needs an entry. This warns by default and fails with `strict_events`. |
| `blueprint_interface` | A directly implemented Blueprint Interface has a disconnected handler entry, or a function that cannot reach any of its return nodes. A function left out is a note, since Unreal allows it, and fails with `strict_interfaces`. |
| `blueprint_inspection` | A Blueprint could not be inspected. Run `load` to check its parent class and compiler diagnostics. |

The check follows execution pins and local calls from entry nodes, including function entries. It finds
callers among the assets that refer to the Blueprint. Calls from C++, timers set by name or reflection can be
invisible. Add those custom events to
`external_events` as `/Game/Folder/Asset.Event` or use a bare event name for every selected asset.
Empty native event placeholders, native interfaces and inherited implementations are outside the check.
Use `gameplay` to verify what a reachable handler actually does in play.

The [sample config](../unreal/Example/verify/blueprint.json) includes `BP_Broken`, which leaves
`Print String` disconnected, never calls `Forgotten` and omits `BPI_Use.Interact`. In `BP_Working`,
`Interact` calls `UseItem`, which reaches `Print String`. See `reports/gv/blueprint.md` or
`reports/gv/blueprint.json` for the asset, graph and node paths. A scan that inspects zero graphs exits 2.

## Enemy AI

Run `tools/gv-unreal.sh ai verify/ai.json` or `tools\gv-unreal.cmd ai verify/ai.json`. The command
can inspect Behavior Tree assets, run encounters in Play In Editor, or do both. Use a map with a
player start, an AI-controlled pawn and navigation data. This example watches a guard that uses
AI Perception's sight sense.

```json
{
  "trees": [
    {"asset": "/Game/AI/BT_Guard", "tasks": ["BTTask_MoveTo"], "object_keys": ["Enemy"]}
  ],
  "scene": "/Game/Maps/Arena",
  "enemy": "Guard",
  "target": "Player",
  "frames": 180,
  "checks": {
    "behavior_tree": {"asset": "/Game/AI/BT_Guard", "from_frame": 5},
    "detection": {},
    "pathfinding": true,
    "chase": {"min_progress_m": 3, "within_m": 1.5},
    "attack": {"min_damage": 10, "max_range_m": 1.5}
  }
}
```

Use the enemy's Outliner label. The target defaults to the player pawn. Each encounter runs for
`frames` game frames at 60 Hz. For multiple encounters, put a `runs` array in the config. Each
entry inherits the top-level settings and overrides entire fields, including `checks`. Each run
starts in a fresh play session. Use `"rebuild_navigation": true` to rebuild the editor map's
navigation in memory before play. The check waits for Unreal to release the map's navigation lock.

| Finding | Evidence |
|---|---|
| `ai_behavior_tree` | `trees` checks connected tasks, empty children and blackboard keys on disk. In play, `checks.behavior_tree` can verify the exact root asset running on the enemy's controller. |
| `ai_detection` | The target appears in the controller's current sight results at least once. To observe a game's selected target instead, use `{"blackboard": "/Game/AI/BB_Guard", "blackboard_key": "Enemy"}`. Point to the controller's blackboard asset. Add `"expected": false` to require no detection throughout the run. |
| `ai_pathfinding` | At the start of play the enemy needs a valid, complete navigation path ending within 0.5 m of the target's feet. A partial route to a wall fails. |
| `ai_chase` | The enemy must close at least `min_progress_m` (default 0.1 m) and reach `within_m` if specified, on the same frame. A player approaching a motionless guard cannot satisfy the check. |
| `ai_attack` | The target's `OnTakeAnyDamage` event must record positive damage from this pawn or its controller. `min_damage` sets the total and `max_range_m` limits every hit's distance. Use `false` to forbid hits. Games using custom damage events can check health changes with `gameplay`. |

The [sample config](../unreal/Example/verify/ai.json) uses an optional [adapter](../unreal/Example/verify/ai_adapter.py)
to spawn a guard on `L_Play`. Its `setup(world, args)` runs once before observation. Its optional
`tick(world, frame)` uses line of sight to set the guard's blackboard target and applies melee
damage. The tree's Move To task drives the guard. The verifier observes the resulting movement
and damage. Projects with an existing enemy can omit the adapter.

Read `reports/gv/ai.md` for the findings and `reports/gv/ai.json` for each assertion, including
first sighting, pursuit distances and individual damage events. Missing actors, unavailable
sensors and interrupted runs produce errors. Zero completed assertions gives exit 2.

### Runtime tree identity

Set `"behavior_tree": {"asset": "/Game/AI/BT_Guard"}` in the encounter's `checks` to verify the
running root tree on the final frame. Add `"from_frame": 5` inside that object to check every frame
from frame 5 through the end. Use 0 to include setup. The first mismatch stays in the report even
if the expected tree resumes. The JSON assertion includes `expected.asset`, `actual_asset` and
`frame`. A missing, stopped or paused tree fails and reports a null asset.

The editor module calls `UBehaviorTreeComponent::GetRootTree()` on the live component. A legitimate
subtree can run under that root. In the example, the guard switches to `/Game/AI/Alternate/BT_Guard`.
It has the same short name, tasks and blackboard as the expected tree. The full package path
distinguishes them. The original `"behavior_tree": true` still checks only that a tree is running
and unpaused at the end, and needs no native module.

The CLI uses UnrealBuildTool to build the optional editor module under `Saved/GVTree` and launches
a separate editor for exact checks. This also applies to the Unreal demo. Install the C++ toolchain
for your engine version first. On Windows this includes Visual Studio C++ tools and the Windows SDK.
The game's project file and build targets stay unchanged. See `Saved/GVTree/build.log` if compilation
fails. An unavailable module gives exit 2, without falling back to the running-state check.

For Unreal MCP, first run the exact check from the CLI with the editor closed. Then start the
editor with `-plugin="/absolute/path/to/project/Saved/GVTree/Plugins/GameDevVerifyAI/GameDevVerifyAI.uplugin"`
and `-EnablePlugins=GameDevVerifyAI` to load the same helper.

## Gameplay scenarios

Use `gameplay` to check a rule such as “one shot costs one round and takes 25 health from the guard”.
Write the actions and expected results in `verify/gameplay.json`. Use the map, Input Actions and actor
labels from your own game. For example, a test map can place the player facing a guard with a weapon equipped.

```json
{
  "scene": "/Game/Maps/L_CombatTest",
  "steps": [
    {"name": "fire once", "kind": "combat", "input": "/Game/Input/IA_Fire", "wait_frames": 12,
     "expect": [{"key": "Player:Ammo", "op": "delta", "value": -1},
                {"key": "Guard:Health", "op": "delta", "value": -25}]},
    {"name": "open the gate", "kind": "interaction", "call": "Gate:Interact", "wait_frames": 60,
     "expect": [{"key": "Gate:Opened", "value": true}]}
  ]
}
```

Run `tools/gv-unreal.sh gameplay verify/gameplay.json` or `tools\gv-unreal.cmd gameplay verify/gameplay.json`.
The command also runs through `all` when this file exists and through the editor's MCP `run_check`.
For several fresh Play In Editor sessions, put a list of objects with `name`, `scene` and `steps`
under `runs`. Each run inherits top-level settings and can override them.

Each step needs a name, a `kind` (`combat`, `damage`, `inventory`, `interaction` or `objective`),
at least one expectation, and one action.

| Action | How it runs |
|---|---|
| `input` | Inject an Enhanced Input action with a scalar or vector `value` (default 1). Hold for `hold_frames` (default 1) and release. |
| `call` | Call a no-argument function or custom event on an actor using `ActorLabel:Function`. |
| `do` | Pass the action name and optional `args` object to the project's Python adapter. |

Each frame is 1/60 s. The check samples values after `wait_frames` (default 1) following the call
or the last held input frame. Choose a delay that allows a projectile to hit or an animation to finish.
The run has a `timeout_seconds` budget (default 60). A timeout or engine error leaves a finding.

- Use `ActorLabel:Property`, `ActorLabel:Component.Property` or `Player:location.z` (metres) for direct
  observations. The `Player` label refers to the possessed pawn. Use distinct labels on test maps.
- Each expectation compares a `key` with a `value` using `op`. Supported operators are `==` (default),
  `!=`, `>`, `>=`, `<`, `<=`, `has` for membership, and `delta` for the numeric change since immediately
  before the action. Numeric equality and delta accept an absolute `tolerance` (default 0).
  An unreadable value fails the assertion.
- For inventory collections or game-specific actions, set `"adapter": "verify/gameplay_adapter.py"`.
  The adapter runs inside the editor. Its `step(world, action, args)` calls your game and its
  `state(world)` returns a JSON-compatible dictionary. Read nested values with a key like
  `inventory.potions`. Keep the expected answers in the config. Measure what the game actually did.

The [sample config](../unreal/Example/verify/gameplay.json) and [sample adapter](../unreal/Example/verify/gameplay_adapter.py)
use the existing save map and a small set of example rules. One sequence clears the room and earns a
reward. Two more expose five planted bugs in burst ammo, armour, the interaction button, duplicate
pickups and repeat rewards. The [controls test](../tests/unreal/gameplay_controls.json) uses no adapter.

`reports/gv/gameplay.md` lists failures by run, step and frame. The JSON report stores every assertion
with its measured value and, for deltas, the initial value. The step kind determines its finding code,
such as `gameplay_damage`. Exit 0 requires completed assertions and no failing findings. Exit 1 means a
failure, and exit 2 means no assertions ran. Check the report for invalid configuration or setup errors.

## What counts as a completed check

- `bot` requires each entry in `goals` to match at least one actor. A name ending in `_` selects a
  prefix. Overlapping entries visit each actor once. A missing entry gives `bot_missing`.
  The run's `timeout_seconds` includes the wait for each goal's `effects`. A `bot_timeout` names any
  effect that was still pending and any goals left to visit.
- `level` requires matching markers for each configured reach, door clearance and stuck check.
  `level_missing_marker` identifies the missing group and its prefix. A door check also needs dimensions
  for every body in `must_fit`. Omit checks that do not apply to a map.
- `test` and `scenarios` count only completed automation tests. If none completed, they exit 2.
  Skipped tests stay visible and do not enter the scenario history.
- `changed [REF]` checks tracked and new files. When C++ sources, headers or build rules under a
  `Source/` directory change, it asks UnrealBuildTool to build the editor target before loading all
  assets in a fresh editor. This requires Windows and a project editor target. If the build is
  unavailable or fails, the check exits 2. Run `test` separately to exercise gameplay code.
- `--accept-known` saves findings in `verify/known/` and keeps the original verdict. A later `--new`
  run treats those findings as notes. The dashboard history records the final verdict.

**In the open editor, through Unreal MCP (Unreal 5.9).** Unreal 5.9 has an MCP server built in.
The plugin registers its checks with it as a toolset (`run_check`, `list_checks`, `read_report`), so
Claude can run them in the editor you have open: no closing it, about 1 to 15 s a check. Start the
server in the editor (Edit > Project Settings > Plugins > Unreal MCP > Auto Start Server, or the
console command `ModelContextProtocol.StartServer`), then connect Claude Code to it:

```bash
claude mcp add --transport http unreal-editor http://127.0.0.1:8000/mcp
```

The toolset refuses while you're playing in the editor, and, for checks that open other maps, while a
map has unsaved changes.
