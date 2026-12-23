# Changelog

## Unreleased

- Godot and Unity have the deeper play checks that only Unreal had: `gameplay`, `travel`, `ai`, `multiplayer` and
  `dedicated`. The rules are written once (core/play_rules.py, core/net_rules.py) and every engine is held to them; each
  engine's example has the same planted bugs. On Godot and Unity every network peer is its own process, and
  `"network"` puts lag, jitter and packet loss between them. See docs/play-checks.md.

- ai: missing data no longer passes. A "never hit" or "never seen" needs a reading on every frame, and a missing, empty,
  NaN or infinite one fails with the key and the frame. Damage is measured from the moment before the game runs.

- multiplayer: an `exclusive` RPC that reaches the wrong player for even one frame fails, on all three engines. Only the
  last few frames were judged before. The one it's meant for may still get it late.

- gv-unity builds the players for `multiplayer`, `dedicated` and `coop` again exactly when their contents changed. Before,
  a deleted, renamed or reverted file, or a copy with an old date, left a stale player in use; `coop` never noticed at all.

- Configs of the play checks are read before anything starts, on every engine: a mistake gives a report that names the
  setting, exit code 2. At most 32 clients, late joiners included.

- gv-unreal doctor names what would stop the checks, with the fix for each: engine, plugins, Visual Studio, Windows SDK,
  the project's build settings and disk space. It starts no editor.

- load (Unreal) checks all of an open-world map. Unreal opens a World Partition map with only some of its actors; the
  rest are now brought in 500 at a time. A deleted mesh is reported once, with the actor's name. The example has such a
  map with a planted bug in it (L_Town).

- blueprint (Unreal) finds an event's callers in other Blueprints, maps and animations. Interface functions left out,
  one-sided branches and a Sequence's spare last pins are notes. `strict_interfaces` makes the first of those fail.
  On Stack'O'Bot this took 14 failures and 29 warnings down to one failure.

- anim (Unreal), without "loops" in its config, tells loops from the name and from how Animation Blueprints play a
  clip, so IdleJump and LandRun aren't taken for loops.

- measure (Unreal) no longer lists placed meshes and asset prefixes (SM_, BP_) as markers.

- level (Unreal) waits until Unreal unlocks navigation, which it keeps locked while an open-world map's meshes load.
  Before, every goal on Stack'O'Bot counted as unreachable. A map with no navigation at all is one finding, goals
  mounted on a wall are found, and a failure says how far below or above the goal the path ends.

- The Unreal checks render sound offline (-DeterministicAudio, 5.9 and later) instead of switching it off. With sound off,
  Spawn Sound returns nothing, so a game that keeps its music component got script errors no player sees.

- ui (Unreal) counts transparency in contrast. Text on a see-through panel is a note when it depends on the scene behind.

- audio (Unreal) reports a sound with no attenuation once per kind of actor, and only warns when it waits to be played.

- nightly.py says what changed since the last report, and on Windows runs Godot's steps in Git's bash, not WSL's.

- load, health and map (Unreal) understand maps that save each placed actor in a file of its own (One File Per Actor,
  World Partition). load reported every such file as a broken asset: 1632 false failures on Epic's Stack'O'Bot. It now
  checks them with their map, and warns (`load_partial_map`) when only part of a map's saved actors loaded.

- health (Unreal) reads each file once: 4 seconds on Stack'O'Bot, where it hadn't finished in two minutes.

- coop (Unreal) starts its steps once every client's own list of players is complete, not only the host's. On a network
  that loses packets, the first step could fail a game that was fine.

- When a project's C++ doesn't build, gv-unreal gives Unreal's own reason, and says which setting to change when the
  project asks for a Visual Studio version that isn't installed.

- A new README: short, with drawn examples of what the checks catch. It leads with Unreal, the main focus, and
  shows what Unity and Godot don't have yet.

- level and bot (Unity) no longer add a "New Agent" to the project's NavMeshAreas.asset on every run. Agent types
  that earlier runs added are still there: remove them in Window > AI > Navigation > Agents.

- The MCP server starts when this repository itself is open in Claude Code, not only as a plugin, and reports the
  release's version.

- Unreal’s `gas_batch` check verifies simultaneous predictions and nested GAS activations in PIE and in two cooked Development game processes.

- Unreal’s `gas_prediction` check traces an owning client’s prediction key through server commitment, correction or rejection and checks both peers for stale effects and incorrect costs.

- Unreal’s `travel` check follows routes in one play session and detects lost progress across level changes.

- Unreal’s `gas` check measures ability grants, activation, attributes, cooldowns, tags and effect stacks in PIE.

- Unreal’s `dedicated` check verifies late joins and reconnects on a dedicated PIE server.
  The sample catches two stale round counters and verifies replicated movement and visibility.

- Unreal's `multiplayer` check measures replication, server authority, RPC effects, player
  synchronisation and desync across a listen server and clients. The example adds seven healthy
  steps and six planted defects, bringing the Unreal suite to 32 runs and 83 planted failures.

- Unreal's `ai` check inspects Behavior Tree tasks and blackboard keys and observes detection,
  pathfinding, pursuit and damage in Play In Editor. Set `checks.behavior_tree.asset` to verify
  the live root tree and `from_frame` to catch switches during a run. Exact checks build an
  optional editor module with UnrealBuildTool.

- Unreal's `blueprint` check follows execution wires and local custom event calls, and checks
  Blueprint Interface handlers. Its sample includes three planted defects.

- Unreal's `gameplay` check runs ordered actions in Play In Editor and measures combat, damage,
  inventory, interactions and objectives. It accepts Enhanced Input, actor functions and project
  adapters. The example adds five planted failures and a clean sequence.

- Unreal verification now reports missing bot goals, effects still pending at timeout and missing level
  markers. Automation checks return 2 if no test completed. C++ changes trigger an editor build and
  full load on Windows. Shared checks such as a11y now apply known findings before recording history.

- bot (Godot): "hazards" (node paths or group:NAME: spikes, lava, enemies) are jumped like gaps, seen up to three
  reaches ahead, so a spiked pit with a floor no longer looks like ground; "movers" (moving platforms that close
  gaps): at a gap with one nearby the bot waits until it closes the gap, walks on, rides it and walks off at the
  far side. A new example course (examples/play/hazards.tscn) has a spiked pit and a moving platform the bot must
  finish. Unity and Unreal follow with the platformer starter's port.
- bot (Unity): the same platformer abilities as Godot's: "hazards" (objects whose colliders hurt) are jumped like
  gaps, "movers" are waited for and ridden, "jump_hold" holds jump long enough for the game's full jump, and the
  floor ahead is looked for from the player's middle (as Godot's bot does). "runs" plays several scenes in one
  config (every level of a game), and goals are played in the order the config lists them.
- bot (Unreal): the same platformer abilities: "runs" (every level in one config, goals in the order listed),
  "hazards" (labels, prefixes ending in _, or Outliner folders: their colliding bounds are jumped like gaps),
  "movers" (waited for, ridden, walked off), "jump_hold". Two more that the Unreal port of the platformer
  starter needed: while it waits, an enemy coming up from either side at its own height is hopped; and with
  "jump_length" (metres a jump carries), a moving enemy ahead with a drop past it is waited for rather than
  jumped into the drop. A mover counts as near within 16 reaches (it was 12): far enough to still see one at the
  far end of its run.
- ui (Unreal): a button's or border's colour is what's drawn: its colour times its brush's tint (a dark panel
  made with a tinted rounded box read as white, so its text failed contrast); controls and text inside a
  collapsed or hidden panel (a level list opened by a button) aren't on screen yet, so they're no longer laid
  out on top of the visible ones.
- ui (Unity): a menu kept as a prefab has no EventSystem of its own, so the check no longer warns that nothing
  is selected when it opens (the game's scene and the menu's own script choose that); every control is still
  checked to be reachable.
- physics (Godot): "moving" bodies (a patrolling enemy, a lift) are watched for falling through floors and
  flying apart, but not for settling: they never settle, and that's not jitter.
- level2d (Godot and Unity) knows the jump arc: a ledge that is higher *and* far away is reached only if the arc
  is still that high when it gets there (distance/2 x (1 + sqrt(1 - rise/height))), where before a jump just
  under the height limit and just under the distance limit passed together. A pickup in the air (a coin over a
  gap) is reachable when a jump from a reachable platform passes through it, where before it failed as "not
  above any platform"; one inside solid ground still fails. Planted on both engines: a ledge across a rising
  gap, a coin out of reach, and a coin in reach that must not be flagged (Godot 63 planted bugs, Unity 96).
- level2d takes "scenes": every level of a game with the same rules, each graded on its own (Godot and Unity).
- A shorter README: what it is, the engines, why, pictures, quick start, the checks and skills in brief, install.
  The full reference moved to docs/: every check (checks.md), every skill (skills.md), Unity (unity.md), Unreal
  (unreal.md) and this repo's tests (testing.md). The release files are in docs/release/; the original build
  plan (PLAN.md) and the pointer to Game-Dev-Forge (STUDIO.md) are gone (git history has them); the README
  links Game-Dev-Forge instead.
- The workflows and the CI templates use actions/checkout@v5 and actions/upload-artifact@v6, which run on
  Node.js 24: no more deprecation warnings on the Actions page. (The Unity template's actions/cache stays v4.)
- Every run says how long it took (`load took 2.8 s`, on stderr) and keeps it in reports/gv/history.jsonl
  (`"seconds"`), on all three engines; in a batched Godot run, each check's own time. The dashboard's recent runs
  show each check's last time and say when it's well over its usual ("41.2 s, 2.6x its usual 15.8 s").
- CI was red on every run: Linux runners have no Godot export templates, so the export example warned
  `export_no_templates` there and nowhere else; and Godot 4.8 ships its macOS build per chip, so the
  `macos.universal` download was a 404. The export check takes `"templates": false` (a machine that checks the
  export but never builds it), which the example uses; the workflow downloads the runner's chip, falling back
  to universal for older Godot.
- Unreal's bot has `"mode": "platformer"`: a side-on game along X (Z up, the hero plane-constrained), played
  as Godot's and Unity's platformer bots play theirs; distance counts height. New planted case:
  `verify/bot_side.json` on L_Platformer (BP_SideHero, BP_Hero locked to the X-Z plane; a pillar too tall:
  `bot_stuck`).
- Unreal's bot: after a goal with effects, the next goal starts afresh (it was measured against the last goal's
  closest distance and given up on after stuck_seconds).
- Unity, 2D at Godot's level:
  - The bot has `"mode": "platformer"`: a side-on 2D game played with the real controls (no NavMesh): left or
    right toward each goal, jumping when blocked, when the goal is above and near, or at a gap. New planted case:
    `verify/bot2d.json` (a coin on a pillar too tall to jump: `bot_stuck`).
  - The physics check watches Rigidbody2Ds and probes BoxCollider2Ds too (`physics_fell`, `physics_explosion`,
    `physics_jitter`, `physics_tunnel`); Unity pushes overlapping 2D bodies apart by moving them, so a body at rest
    that goes up by itself counts. New planted case: `verify/physics2d.json`.
  - Play checks (monkey, determinism, replay) track moving Rigidbody2Ds; the play checks' assembly now gets
    GV_PHYSICS2D (it didn't, so 2D code there was compiled out).
  - level2d: triggers and moving bodies aren't solid when testing where a body fits (a coin, the player), and only
    touching platform tops join (a step and a ledge at nearly the same height far apart stayed one platform).
- Unity replays take `"watch"`: values sampled with each snapshot of the route (`{"object", "property"}`, as the
  bot's effects: position, active, or Component.member), saved as `"watched"` beside the route. Game-Dev-Forge's
  playtests read a session's goals and falls from it.
- Unreal replays take `"watch"` too (saved as `"watched"`), and a watched value can name `"Player"` or
  `"GameMode"` (made at play, so with no label), or count actors: `{"count": CLASS, "where": {"Collected": false}}`
  is the goals not yet collected. The bot's effects accept the same.
- Godot's `level2d` tested its body against everything, the player included, so a spawn point where the player
  already stands read as "inside solid geometry". The level's moving bodies (CharacterBody2D, RigidBody2D) are
  left out now: only the level can trap a body.
- Godot's `audio` check measured short compressed sounds too quiet: it records them by playing them, and the
  recording's silence before and after counted (a 40 ms click read 3.5 dB low). The silence is trimmed now.
- The planted slow scene in `examples/startup` took 47 to 50 ms against its 50 ms budget, so the suite caught
  it only some of the time; it now builds 100,000 nodes (about 120 ms).

## 1.0.0 (2026-12-19)

**Unity and Unreal reach Godot's level.** Every Godot check now runs on Unity 6 and on Unreal 5.9 (but Unreal's 2D
checks, on purpose, and the live "eyes" bridge), each with its own command (`gv-unity`, `gv-unreal`), skills,
example project and planted-bug suite: 213 planted bugs across the three engines, found exactly, with no false
alarms. Highlights since 0.6.0:

- Unity and Unreal: frame-by-frame animation (feet, pops, loops, held items), grip fit, co-op smoke runs with
  lag and desync, the graded design brief, goal effects in the bot, 2D levels, tiles and 2D animation on Unity,
  a packaged-build measure, and Unreal's checks live in the open editor through Unreal MCP.
- Nightly runs: Godot on GitHub every night; `bin/nightly.py` for the engines on your own machine.
- Tried on real games in all three engines ([docs/real-games.md](docs/real-games.md)).

Everything in detail:

- `coop` on Unity: a host and N clients, each a built player started headless, over Netcode for GameObjects and
  Unity Transport. The peer (Runtime/Netcode/CoopPeer.cs, compiled only when Netcode is in the project) runs each
  step's action through any MonoBehaviour with SmokeStep and SmokeState; steps and reports pass through files in a
  run folder (core/coop_run.py), and lag, jitter and loss come from a UDP relay between each client and the host
  (core/udp_relay.py). The player is built from the config's "scenes" with the define GV_COOP_BUILD, which a
  project can use to leave scripts out (the example's main scripts carry a planted build-breaking bug). The Unity
  example now has Netcode for GameObjects 3.3.1, a Coop scene and a box that replicates its movement but not its
  paint, caught as a desync.

- Nightly runs: Godot's GitHub check also runs every night; `bin/nightly.py` runs every engine's tests and
  planted-bug suite with time limits and writes reports/nightly/<date>.md; `.github/workflows/engines.yml` runs it
  on a self-hosted runner with the editors, skipped until the repository variable GV_ENGINES_RUNNER is true.

- `bot` checks what a goal does, not only that it can be reached, on all three engines: a run's `effects` names
  per goal what should change (Godot: a node property; Unity: position, active or Component.member; Unreal:
  location, hidden or Component.property), read when the bot sets off and `effect_seconds` after it arrives.
  Unchanged, or not the `equals` value, is `bot_no_effect` (FAIL). Each example plants one: a coin counter the
  flag never raises (Godot), a lamp that lights but never counts the visit (Unity), a lamp that never changes
  beside a crate that does get pushed (Unreal, the L_Effects map).

- `coop` on Unreal: the co-op smoke test, with Godot's config (steps, expectations, "same" keys compared with the
  host's, lag, jitter and loss). The map plays in the editor as a listen server and N clients in one process over the
  real net driver; a Python adapter in the project (verify/coop_adapter.py) does each step's action and reports
  what each peer sees. The step judge is core/coop_steps.py, ready for Unity. The example plays L_Coop: a box that
  replicates with its movement, and a host-only tag the smoke catches as a desync. Bandwidth budgets stay Godot's:
  Unreal's Python can't read a connection's traffic. 

- `fit` on Unity and Unreal (Godot's grip fit; the search is core/grip_fit.py, numpy): where each held item should
  sit in the hand so that over every sampled frame its grip stays in the hand, it stays out of the body and the
  floor, its support point stays at the other hand and aimed items point where the character faces. The placement
  is measured before it's reported. Unity's `--write` puts it on the item in the prefab; Unreal reports it as a
  socket transform (centimetres and a quaternion). Godot's support-hand IK and skin-mesh refinement are not ported.

- `anim` on Unity and Unreal measures every frame, as on Godot: each character in the config's `characters` has its
  clips sampled (Unity: SampleAnimation on the prefab; Unreal: the sequence's pose at each time) and judged by
  core/anim_frames.py with Godot's rules and limits: `foot_sink`, `foot_float`, `foot_slide`, `foot_no_stance`,
  `footstep_event`, `pop`, `loop`, `held_grip`, `held_through_body`, `held_in_floor`, `held_support`, `held_aim`,
  `held_roll`. Held items through the body are measured against capsules along the bones (Godot also measures the
  skinned mesh). Both examples gain a walker with a clean stride and five broken clips (tools_dev/gen_walker_gltf.py
  for Unreal).

- `brief` on Unity and Unreal (core/brief.py, Godot's tags and grades): each line of a design brief graded built,
  broken (the finding quoted), missing or unchecked from the check its tag names, each check run once in one warm
  editor; `exists` finds files, GameObjects in scenes and prefabs (Unity) and names inside assets (Unreal). The
  dashboard shows the graded brief as it does Godot's.

- Unity gains Godot's 2D checks: `level2d` (platformer jump chains to every goal, top-down paths on a grid walked
  with the body's circle, door clearance, spawns inside walls, budgets; solid from Collider2Ds and colliding tile
  cells), `tiles` (each Tile's collision against its sprite's pixels, read by core/tiles.py) and `anim2d` (bone
  clips sampled with SampleAnimation: feet sinking or floating, pops, loops, held items; sprite-swap frames read
  by core/anim2d.py: frame sizes, baselines, empty frames). They need the Physics 2D and Tilemap built-in packages
  and say so when they're off. Unreal has no 2D checks, on purpose: Paper2D gets little development and few
  Unreal games use it; 2.5D games made of 3D meshes are covered by level, physics and anim. Unity's planted suite
  now holds 26 runs.

- Unity and Unreal catch up with Godot, third part: `rpc` (core/rpc_audit.py: Netcode for GameObjects and Mirror
  RPCs any client may call that never ask who sent them, object parameters, BinaryFormatter and Json.NET type
  names; Unreal C++ Server RPCs without WithValidation or taking object pointers), `pieces` (kit prefabs and
  meshes before you build with them: the engine runs the structure and physics probes, core/pieces.py the
  z-fighting search, Godot's rules for both) and `sheet` (front, side and top views rendered by the engine,
  the bounds, bones, points and sizes drawn by core/sheet.py). Unreal's empty levels for a check get a name of
  their own: new_level to a name an earlier run saved failed, and `startup`, `ui` and now `pieces` would have
  measured the map that was open instead. The planted suites now hold 22 runs on each engine.

- Unity and Unreal catch up with Godot, second part: `export` (Unity: the build list, scenes loaded by name that
  aren't in it, Resources paths, StreamingAssets files, UnityEditor code outside an Editor folder; Unreal: the
  default map, the cook list, data files that aren't staged, game modules that depend on editor modules),
  `health` (UnityEvents calling methods that are gone, Find of objects no scene has, redirectors, unused files,
  files changed outside an owner's folders), `data` (Godot's rules in core/data_check.py: ScriptableObjects;
  data tables, data assets and Blueprint defaults), `handheld` (ui at 1280x800, input for a gamepad, UI that
  doesn't scale, text fields) and `changed` (the load check on what changed since a git ref and what depends
  on it). The examples plant a bug for each; the planted suites now hold 19 runs on each engine. Unreal's
  example has no redirector (5.9 fixes references on rename): a unit test covers it.

- Unity and Unreal catch up with Godot, first part: `map` (PROJECT_MAP.md for agents, read from the project's
  files: classes with their fields, events and methods, input actions, scenes or maps and what's in them,
  tags and layers, Blueprints, widgets, data assets, C++ classes), `again`, `all` (load, then every check
  with a config, in one warm editor), `scenarios` (the project's tests N times, each failure retried once,
  every outcome to a history) and `flaky` (Godot's rules, ported to core/flaky.py), and `import` (Unity: open
  the project once to import what a pull brought; Unreal: nothing to do, and it says why).

- `build` on all three engines: the exported game started as a player would and measured from outside and
  inside: seconds to its first frames, time per frame with rendering and vsync off, hitches, memory (the
  process's private memory, sampled) and its growth, crashes, hangs, error lines; `--seconds 600` is a soak of
  the build. Godot: an autoload probe (GVBuildProbe, added by `gv install`) that removes itself unless the game
  is started with `-- --gv-probe`. Unity: Runtime/BuildProbe.cs, created only with `-gv-probe`. Both press the
  game's controls at random while measuring. Unreal: its own CSV profiler on a Development package of the same
  cooked content (Shipping has no profiler), with the game/render/GPU split. A new build's first launch (slow
  while Windows checks it) runs once first and isn't counted.

- Planted-bug suites for all three engines: each demo now compares every run with tests/planted/ENGINE.json
  (exit code, failures and warnings by code, exactly) and fails on a planted bug missed or a finding nobody
  planted (`demo --record` rewrites the list). Godot's runs in CI. The Unity example gained traps from real
  games (a mouse-only action, a fullscreen key) that must stay notes. Found on the way: Godot's planted slow
  level sometimes passed its 150 ms budget; it's 50 ms now.
- The post-run step leaves the report path in reports/gv/.last-done.

- Speed on Unity and Unreal: `gv-unity warm` and `gv-unreal warm` keep one headless editor open for the
  checks that follow, instead of one editor start per check (Unity 1 to 2 s a check instead of 7 to 30;
  Unreal 1 to 10 s instead of 12 to 60). `stop` closes it, and it quits by itself after 5 idle minutes.
  Unity's picks up edits before each check (a compile error is reported as such); Unreal's is for checks
  with no edits in between. Screenshots and tests, which need an editor of their own, step it aside and
  open it again after. The demos use it (Unity's: 107 s to 49 s).
- Unity play checks: each run was slower than the last (1400, 70, 22 frames a second over three runs: the
  runner reread its growing state file every frame). Three monkey runs: 63 s to 11 s.

- The Godot addon's folder is now `addons/game_dev_verify` (was `addons/godot_verify`), so nothing
  says "godot verify" any more: `gv` is short for Game-Dev-Verify. `gv install` removes the old
  folder and points `project.godot` at the new one.

- Unity, first part: `gv-unity` (`bin/gv-unity.py`, `.sh`, `.cmd`) with `load` (compile errors, missing
  scripts, deleted references, missing shaders, load errors) and `test` (Unity Test Framework), an
  editor package that writes the shared report format, `gv-unity install`, the `gvu-verify` skill, and
  `unity/Example`, a Unity 6 project with a bug of each kind planted. Tested on Unity 6000.7.0f1.
- Unity checks, each with an example in `unity/Example` that has its bugs planted:
  - `level`: a NavMesh baked in memory; reach, door clearance per body, stuck markers, budgets.
  - `physics`: falls, overlaps at spawn, bodies that never rest, tunneling through thin box colliders.
  - `ui`: uGUI at several sizes, as the Godot ui check.
  - `input`: Input System assets and Input Manager axes against the code, Active Input Handling.
  - `anim`: unreachable states, missing and unknown parameters and states, curves on renamed bones,
    events with no receiver, loops that snap.
  - `save`: the game's own save and load, round trip, value by value.
  - `shots`: Unity renders, `core/shots.py` compares; the screenshot comparison is now in the shared core.
  - `assets`: models, textures, credits. `audio`: loudness and peaks measured by the new `core/audio.py`;
    3D rolloff, mixer groups, unused sounds.
  - Play mode: `monkey`, `determinism`, `replay` and `bot` (virtual Input System devices, fixed frame time,
    a replay recorder in the editor menu; the `gvu-playtest` skill).
- Unity setup: `gv-unity measure`, presets `action-3d` and `topdown-3d` with `gv-unity init`, the
  `gvu-setup` skill, and a GitHub Actions template (`ci/github/game-dev-verify-unity.yml`, which needs
  the project's Unity licence as a secret and is not run here).
- Unreal, first part: `gv-unreal` (`bin/gv-unreal.py`, `.sh`, `.cmd`) with `load` (every asset, Blueprint
  and map; deleted references from the log and the asset registry, missing parent classes, Blueprint
  compile errors, empty meshes) and `test` (automation tests), a content-only editor-Python plugin,
  `gv-unreal install`, the `gvx-verify` skill, and `unreal/Example` with assets deleted on purpose.
  Tested on Unreal 5.9.
- Unreal checks: `input` (Enhanced Input), `assets` (meshes, textures; credits through the new shared
  `core/credits.py`), `level` (navigation built in the running editor for the config's agent: reach,
  door clearance, stuck markers, budgets), `audio` (loudness through `core/audio.py`, which now
  reads WAV files itself; sound classes; placed sounds heard everywhere or too far), each with planted
  bugs in `unreal/Example`.
- Unreal `physics` (Play In Editor: falling out of the world, overlaps, jitter, tunnelling probes) and
  `shots` (rendered offscreen, compared by the shared `core/shots.py`), and `anim` (wrong or missing
  skeleton, loops that jump). `gv check` now shows a suite's failing tests, not only its last lines.
- Unreal play checks: `monkey`, `determinism`, `replay` and `bot`, played in the editor with Enhanced
  Input actions injected one fixed frame at a time, and the `gvx-playtest` skill. `unreal/Example` gets
  L_Play with a hero, a leaf that drifts at random and a sealed pen, made in Blueprints.
- docs/with-ccgs.md: using game-dev-verify in a Claude-Code-Game-Studios project.
- `gv-flaky` and `gv-soak` rewritten in our own words.
- docs/STUDIO.md: the design for the studio built on game-dev-verify (draft).
- Unreal setup: `gv-unreal measure` (the player's capsule and speeds, markers and cameras per map, rigs,
  widgets, input, save games and save/load events, sound and art folders), presets `action-3d` and
  `topdown-3d` with `gv-unreal init`, the `gvx-setup` skill, and a GitHub Actions template for a
  self-hosted runner with Unreal installed.
- The GameDevVerify toolset: on Unreal 5.9 the plugin registers the checks with the editor's Toolset
  Registry, so Unreal MCP (the engine's own MCP server) offers them to Claude: `run_check`,
  `list_checks`, `read_report`, run in the editor that's open, 1 to 15 s a check.
- Unreal `ui` (UMG widgets laid out at several screen sizes from Slate's own measurements) and `save`
  (the game's save and load functions, round trip in two play sessions), with WBP_Menu and L_Save in
  `unreal/Example`.
- `gv-unity demo`, and a test that runs every Unity check on the example when Unity is installed (part
  of `gv check`).

## 0.6.0 (2026-12-17)

- `gv` is Python now (`bin/gv.py`); `gv.sh` (bash, zsh) and `gv.cmd` (PowerShell, cmd) run it, so Windows
  needs no Git Bash. A run whose own tool script fails to load stops in seconds instead of at the timeout;
  a stopped run takes the Godot it started with it; Godot output in any language can't stall a run.
- Known findings, trends and the accessibility check run in the engine-neutral core (`core/`).
- Unknown config keys that look like a typo of a real one warn (`config_typo`).
- New checks that play the game: `monkey` (random input from a seed: errors, NaN, leaving the world; each
  problem saved as a replay), `bot` (heads for each goal with the real controls: reached, stuck, timed
  out; its route saved as a replay) and `determinism` (the same seed and input twice: where they split).
  Skill: `gv-playtest`. Play checks and replays step physics as fast as the machine can.
- New checks for shipping: `l10n` (translations: untranslated and unknown keys, placeholders, long and
  hard-coded text; in the engine-neutral core), `startup` (each scene loaded cold: load and ready time,
  memory, texture memory, the biggest files), `handheld` (1280x800: UI scaling, black bars, gamepad for
  every action, the on-screen keyboard, every screen at that size), and touch targets in `ui`
  (`"touch"`: too small or too close at the screen's dpi; `"gamepad": false` for touch-only screens).
- `gv all`: every check with a config in `verify/`, most of them in one Godot launch, then a table.
- `gv-systems` skill for save, physics, input, export and accessibility; routing evals for them.
- `tools_dev/mutate.py`: plants 14 bugs in the examples and counts what the checks catch (14 of 14).
- From a trial on Godot's official demos: fewer false alarms in health (`$Node.method()`), input
  (split-screen copies of actions, per-device pads), physics tunnel probes (GridMap levels, fall speed
  into floors); clearer TileSet and measure output. The screenshot check no longer excuses changed text.

## 0.5.0

- New checks: `physics` (falls, explosions, jitter, tunneling), `save` (save/load round trip), `input`
  (input map against the code), `export` (presets, templates, dropped files, `--build`), `a11y`
  (colour-blind colour pairs and views, subtitle timing); co-op smoke `same` keys catch desync.
- Every check: `--accept-known` and `--new` (only new findings fail); `gv.sh again` re-runs a check as it last ran.
- `gv.sh measure` reads bodies, rigs, levels and settings for setup; the dashboard draws trend lines.
- Screenshots: one-pixel shift tolerance, ignore rectangles and nodes, a fixed random seed (replays too).
- Animation: limb clipping measured on the skin; the IK target aimed at the palm; a verdict when no clip
  suits the rig; the grip fit for items placed by code.
- Three integrity evals.

## 0.4.0: Game-Dev-Verify

- Renamed from godot-verify; Godot first, with an engine-neutral core: the report format, the dashboard,
  the brief grader, the skills and their tests ([docs/engines.md](docs/engines.md)).
- `replay`: recorded input fed back by physics frame; fails when the route changes or the player gets stuck.
- `shots`: screenshot regression against accepted baselines, with a red diff.
- `dashboard`: one HTML page of every check's last result, the run history and the graded brief.
- `brief`: grades a design brief's lines as built, broken, missing or unchecked.
- Skill tests (`tests/skills`) and behaviour evals (`evals/`) for the agent skills.
- Animation: held items measured against the skinned mesh; support-hand IK in the grip fit; poses read
  with skeleton modifiers applied; the arm's reach along a held item.
- Reports go to `reports/gv/` by default.

## 0.3.0

- 2D: level audit (platformer jumps, top-down paths), TileSet check, 2D animation.
- Animation: limb clipping, two-handed holds, aim and roll; the grip fit.

## 0.2.0 and earlier

- Load and changed-file gates, tests, kit pieces, level audit, co-op smoke, perf, soak, scenarios and
  flakiness, UI, audio, assets, data, code health, project map, RPC audit, eyes on the running game (MCP),
  the editor dock, hooks, presets.
