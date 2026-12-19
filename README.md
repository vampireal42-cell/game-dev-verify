<p align="center"><img src="docs/images/icon.png" width="112" alt="Game-Dev-Verify"></p>

<h1 align="center">Game-Dev-Verify</h1>

<p align="center"><b>AI agents can write your game. They can't see it. Game-Dev-Verify measures what they can't see.</b></p>

<p align="center">
<a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-green.svg" alt="License: MIT"></a>
<a href="https://godotengine.org"><img src="https://img.shields.io/badge/Godot-4.7%2B-478cbf.svg" alt="Godot 4.7+"></a>
<a href="#unity"><img src="https://img.shields.io/badge/Unity-6-222c37.svg" alt="Unity 6"></a>
<a href="#unreal"><img src="https://img.shields.io/badge/Unreal-5.9-313131.svg" alt="Unreal 5.9"></a>
<a href="#install"><img src="https://img.shields.io/badge/Claude%20Code-plugin-d97757.svg" alt="Claude Code plugin"></a>
<a href="#the-checks"><img src="https://img.shields.io/badge/checks-39-blue.svg" alt="39 checks"></a>
<a href="#skills-for-agents"><img src="https://img.shields.io/badge/skills-27-blue.svg" alt="27 skills"></a>
<a href="#this-repos-own-tests"><img src="https://img.shields.io/badge/planted%20bugs%20caught-218-brightgreen.svg" alt="218 planted bugs caught"></a>
</p>

<p align="center">
<a href="#quick-start">Quick start</a> ·
<a href="#the-checks">The checks</a> ·
<a href="#gallery">Gallery</a> ·
<a href="#unity">Unity</a> ·
<a href="#unreal">Unreal</a> ·
<a href="#skills-for-agents">Skills</a> ·
<a href="CHANGELOG.md">Changelog</a>
</p>

An agent can add a door, retarget a rifle animation or restyle a menu in seconds, and then tell you it
works. It doesn't know that the player no longer fits through the door, that the stock now goes through
the character's face, or that the Quit button falls off the screen at 1280x800. Neither do you, until
you play it.

Game-Dev-Verify is **checks, not hands**: 39 checks that look inside the running engine and answer with
numbers, and 27 skills that tell an agent which checks to run, how to read them, and what it must never
do to make them pass. Free, open source, headless, and every run has a time limit.

## One harness, three engines

| Engine | Command | What runs | Planted-bug suite |
|---|---|---|---|
| **Godot 4.7+** | `gv` | Every check, in the engine headless; tried on six real open-source games ([docs/real-games.md](docs/real-games.md)) | 23 runs, 61 bugs, on every push |
| **Unity 6** | `gv-unity` | Every check but the live "eyes" bridge, in the editor in batch mode; co-op as real built players over Netcode for GameObjects | 32 runs, 94 bugs |
| **Unreal 5.9** | `gv-unreal` | Every check but the eyes bridge and the three 2D checks, Blueprint and C++ projects; co-op as a listen server and clients; also live in the open editor through Unreal's MCP server | 28 runs, 63 bugs |

Unreal has no 2D checks on purpose: Paper2D, its 2D plugin, gets little development and few Unreal games use it;
2.5D games made of 3D meshes are covered by level, physics and anim. Reports, the dashboard, known findings and
the rules are the same on all three ([docs/engines.md](docs/engines.md)).

![The three engines' planted-bug suites: the same checks find the same kinds of bug in Godot, Unity and Unreal](docs/images/engines.svg)

![gv demo: 23 example checks in about a minute, each catching the bug its example hides](docs/images/demo.svg)

```
$ tools/gv.sh level verify/level.json
  B  yard    1 fails, 0 warns, 1 notes  (navmesh 42 polygons; looked at 3 door, 1 goal, 0 cover, 1 hide, 0 pieces)
      fail cover_gap (dressing): 20.0 m without cover on the route Door_Gate to Goal_Yard near (-3, 12), limit 10 m
  C  store   1 fails, 0 warns, 0 notes  (navmesh 20 polygons; looked at 1 door, 1 goal, 0 cover, 0 hide, 0 pieces)
      fail one_way_out (layout): Goal_Store has one way out: block it at (7, -0) and nothing gets out
level audit: 2 areas in 0.2 s
LEVEL AUDIT FAILED (an area graded C or worse)
```

---

## Why

| What agents get wrong | What catches it |
|---|---|
| "It compiles", but a scene it didn't open no longer loads | `load`, `changed`: every file loads and instances with no engine errors |
| The player can't reach the goal, fit through the door, or get out of a room | `level`, `level2d`: navmesh and jump reach, clearance per body |
| Guns through the body, a hand off the foregrip, feet sliding, arms through the torso | `anim`, `fit`: every frame, measured against the character's skin and bones |
| A menu that breaks at another resolution or in a longer language | `ui`, `l10n`, `handheld`: every screen at several sizes and on a handheld, longer strings, the translation tables |
| A model imported 100x too big or lying on its side | `assets`: real size, pivot, up axis, mirrored scale |
| Something that used to look or play right and now doesn't | `shots`, `replay`: screenshot baselines and recorded play-throughs |
| "Co-op works", tested with one player | `coop`: a real host and clients, late joiners, lag and loss, and whether they agree |
| Crates through the floor, a bullet through a thin wall | `physics`: falls, explosions, jitter, tunneling |
| "Saving works", but the gold isn't in the file | `save`: save, reload, compare |
| An action the code reads but no key presses; a build that leaves its data behind | `input`, `export` |
| Red and green teams; subtitles gone before anyone can read them | `a11y`: colour-blind views, subtitle timing |
| Nobody mashed buttons, nobody walked the level after the change | `monkey`, `bot`: random input from a seed, a bot with the real controls |
| "It's done", with half the design brief unproven | `brief`: each line graded built, broken, missing or unchecked |

Every check exits 0 (passed), 1 (failed) or 2 (**not run, which is never a pass**), prints what it looked
at, and writes a report with a number in every finding.

## Gallery

| Grip fit: before | Grip fit: after |
|---|---|
| ![A rifle placed through the chest](docs/images/grip_fit_before.png) | ![The same rifle placed by the fit: in the hand, forward](docs/images/grip_fit_after.png) |

`gv.sh fit` searched every hold and aim frame for where the rifle belongs in the hand: from 0.11 m in the
body and 156° off, to clear and pointing forward.

![Screenshot regression: baseline, new, and the changed pixels in red](docs/images/screenshot_diff.png)

`gv.sh shots` caught a renamed button: 0.23% of the picture. Unchanged shots measure 0.000%.

![Team colours red and green, then the same picture as people with deuteranopia, protanopia and tritanopia see it](docs/images/colorblind_teams.png)

`gv.sh a11y` found that the red and green teams look alike to colour-blind players (difference 7.5 of the
15 needed): normal vision, then deuteranopia, protanopia and tritanopia.

![The dashboard: a card per check with its trend line, recent runs, the graded design brief](docs/images/dashboard.jpg)

`gv.sh dashboard`: every check's last result with a line of its fails and warnings over the last runs,
the run history and the graded brief, on one page.

## Quick start

See it first, in this repository: `bin/gv.sh demo` runs every example check (each example hides a bug on
purpose) and builds the dashboard, in a little over a minute. Then in your game:

```bash
git clone https://github.com/vampireal42-cell/game-dev-verify
game-dev-verify/bin/gv.sh install /path/to/your/game     # Godot addon, tools/gv.sh, skills
cd /path/to/your/game
tools/gv.sh import
tools/gv.sh load --skip res://addons                       # does everything load?
tools/gv.sh init action-3d                                 # starting configs in verify/
```

On Windows without Git Bash, `tools\gv.cmd` takes the same commands in PowerShell or cmd
(`tools\gv.cmd load --skip res://addons`).

Then ask your agent for `/gv-setup`: it measures your game's real sizes and asks you the rest (player
height, jump distance, budgets). After that, `/gv-verify` after any change runs the checks that fit what
changed.

## The checks

**Every change**

| Check | Run | Answers |
|---|---|---|
| Load everything | `gv.sh load` | Does every script, scene and resource load and instance with no engine errors? |
| Changed only | `gv.sh changed [REF]` | The same, for files changed since a git ref and everything that uses them. |
| Tests | `gv.sh test` | Your `test_*.gd` (extends `GVTest`), `await` allowed. |
| Scenarios | `gv.sh scenarios` | Each scenario scene as its own time-boxed process; a pass on retry is recorded as flaky, never as a pass. |
| Flakiness | `gv.sh flaky` | From the scenario history: proven flaky, suspected, fixed, failing, stable. No history is "not assessed". |
| Code health | `gv.sh health` | Connections to signals that are gone, `$Node/Path`s a scene doesn't have, unused files, edits outside an owner's folders. |
| Project map | `gv.sh map` | PROJECT_MAP.md: every class, signal, function, scene, autoload and input action, for agents to read before guessing a name. |
| RPC audit | `gv.sh rpc` | `any_peer` RPCs that never check the sender, RPCs taking objects. |

**Levels and worlds**

| Check | Run | Answers |
|---|---|---|
| Level audit | `gv.sh level CONFIG` | Per area: reach, door clearance per body, cover gaps, one way out, floating and doubled pieces, z-fighting, invisible walls, budgets, sightlines. Graded A/B/C, with who fixes each finding. |
| Kit pieces | `gv.sh pieces CONFIG` | Modular pieces before you build with them: collision vs mesh, z-fighting, who fits through, walkable tops. |
| 2D level | `gv.sh level2d CONFIG` | Platformer jump chains to every goal; top-down paths for the body's size; doors; spawns inside walls. |
| TileSet | `gv.sh tiles CONFIG` | Collision against drawn pixels: invisible walls, missing collision, shapes sticking out of the tile. |
| Physics | `gv.sh physics CONFIG` | Bodies falling out of the world, exploding apart, never settling; walls a fast ball passes through. |

**Characters and animation**

| Check | Run | Answers |
|---|---|---|
| Animation | `gv.sh anim CONFIG` | Every clip, frame by frame: held items (in the hand, out of the skinned body, second hand on the foregrip, aimed, upright), limbs through the body, feet sinking, floating or sliding, loops, snaps, AnimationTree states, the rig. IK and other skeleton modifiers included. |
| Grip fit | `gv.sh fit CONFIG` | Where a held item belongs: searches position and rotation over every hold frame; adds support-hand IK and aims it at the palm; says when the clips disagree, the arm can't reach, or no clip suits the rig. Also for items the game places in code (`runtime`). |
| 2D animation | `gv.sh anim2d CONFIG` | Sprite frames whose feet jump, Skeleton2D clips off the floor, pops, loops, drifting held items. |
| Render sheets | `gv.sh sheet CONFIG` | Front, side and top views with bounds, bones and marked points, in one picture. |

**Look, sound and content**

| Check | Run | Answers |
|---|---|---|
| UI | `gv.sh ui CONFIG` | Every screen at several sizes: off-screen controls, cut text, overlaps, font size, contrast, gamepad focus, 40% longer strings; touch targets too small or crowded at a phone's dpi. |
| Handheld | `gv.sh handheld [CONFIG]` | A 1280x800 handheld: UI scaling, black bars, every action on a gamepad, text fields needing the on-screen keyboard, every screen at that size. |
| Translations | `gv.sh l10n [CONFIG]` | Untranslated keys, keys the game uses that no table has, placeholders that differ between languages, text that grew too long, hard-coded text. |
| Screenshots | `gv.sh shots CONFIG` | Scenes against accepted baselines, tolerant of GPU noise; a compare sheet with the change in red. |
| Audio | `gv.sh audio CONFIG` | Loudness (LUFS) and peaks per category, missing and unused sounds, wrong buses, sounds that must play on cue. |
| Assets | `gv.sh assets CONFIG` | Real size, pivot, up axis, mirrored scale, triangles, collision, textures; credits and an AI-use disclosure. |
| Data | `gv.sh data CONFIG` | Resource files: required fields, ranges, unique ids, and a balance table. |
| Accessibility | `gv.sh a11y CONFIG` | Colours colour-blind players can't tell apart, colour-blind views of your screenshots, subtitle reading speed, length and overlap. |
| Input map | `gv.sh input [CONFIG]` | Actions the code reads that don't exist, unbound actions, one key on two actions, no gamepad, no rebinding. |

**Play, multiplayer and performance**

| Check | Run | Answers |
|---|---|---|
| Input replay | `gv.sh replay CONFIG` | A recorded play-through fed back frame by frame: fails when the player leaves the route or gets stuck. |
| Random input | `gv.sh monkey CONFIG` | The game's own actions pressed at random from a seed: errors, NaN positions, leaving the world; each problem saved as a replay. |
| Bot playtest | `gv.sh bot CONFIG` | A bot heads for each goal with the real controls (by navmesh when there is one): reached in how long, or where it got stuck. |
| Determinism | `gv.sh determinism CONFIG` | The same seed and input twice: the first node and moment the runs split, for replays, lockstep and rollback. |
| Co-op smoke | `gv.sh coop CONFIG` | A real host and clients on this machine, stepped in sync, with lag, loss, leavers and late joiners; `same` keys catch desync. |
| Save/load | `gv.sh save CONFIG` | The game's own save, a fresh load, and every value and persist node compared. |
| Export | `gv.sh export [CONFIG]` | Presets, templates, files the export drops (excluded, or data the code opens that isn't shipped); `--build` exports for real. |
| The real build | `gv.sh build [CONFIG]` | The exported game, started as a player would: time to its first frames, time per frame with rendering (vsync off), memory and its growth over the run, crashes, hangs and error lines. `--seconds 600` makes it a soak of the build. Also `gv-unity build`, and `gv-unreal build` (on a Development package it makes from the same cooked content). |
| Load time | `gv.sh startup [CONFIG]` | Each scene loaded cold: load and ready time, memory, estimated texture memory, the biggest files it pulls in. |
| Perf probe | `gv.sh perf CONFIG` | Average and worst frame, what switching each thing off saves, the costliest scripts, hitches along a camera tour. |
| Soak | `gv.sh soak CONFIG` | Minutes of one scene: orphan nodes, objects, memory and late hitches. |
| Eyes | MCP `eyes_*` | The running game for an agent: scene tree, state, input, screenshots. Localhost only, token protected. |

**Progress**

| Check | Run | Answers |
|---|---|---|
| Design brief | `gv.sh brief FILE.md` | Each line of the brief graded built, broken (quoting the finding), missing or unchecked, from a tag naming the check that proves it. |
| Dashboard | `gv.sh dashboard` | `reports/gv/index.html`: every check's last result with its trend line, the runs over time, the brief, every finding and picture. |
| Measure | `gv.sh measure` | Player bodies, rigs, levels, screens, gravity and input actions read from the project, for setup. |

**Every check** also takes `--accept-known` (today's findings are known; they're saved in `verify/known/`)
and `--new` (known findings become notes, so only new problems fail): useful in a big game with old
problems. `gv.sh again [CHECK]` re-runs a check exactly as it last ran, for fix-and-recheck loops, and
`gv.sh all` runs every check that has a config in `verify/` (most in a single Godot launch) and ends with
a table.

Your game's rules (body sizes, jump lengths, budgets, limits) live in one JSON config per check, usually
in `verify/`. Each folder in [examples/](examples/) is a working config with a small neutral scene that is
right in one place and wrong in the others. Presets per kind of game: `gv.sh init action-3d` (also
`coop-3d`, `topdown-3d`, `platformer-2d`, `topdown-2d`).

## Skills for agents

Claude Code skills, in [skills/](skills/):

| Skill | When |
|---|---|
| `gv-verify` | After any change: picks the checks that fit what changed, runs them, reports what was looked at. |
| `gv-setup` | First time in a project: installs, picks a preset, measures the real sizes, asks the rest. |
| `gv-brief` | "How far along is it?": tags the brief's lines with checks and grades them. |
| `gv-level-audit` | After building or changing a level: reads the grades, routes each finding to its fixer. |
| `gv-piece-check` | After making or changing kit pieces. |
| `gv-2d` | After changing a 2D level, TileSet or 2D character animation. |
| `gv-anim` | After adding or retargeting clips, held items or AnimationTree changes; sends render sheets. |
| `gv-ui` | After building or changing a menu, HUD or dialog. |
| `gv-audio` | After adding sounds or changing buses. |
| `gv-assets` | After importing models, textures or sounds. |
| `gv-regression` | After visual, level or movement changes: screenshots, input replay, the dashboard. |
| `gv-playtest` | After changing controls, movement or levels; "playtest it"; replays or netcode drifting apart. |
| `gv-systems` | Save/load, physics, input map, export and accessibility: when a player reports a lost save, a bullet through a wall, a dead key or colours they can't tell apart; before a release. |
| `gv-coop-smoke` | After changing networking. |
| `gv-perf` | After adding per-frame work, or when it's slow. |
| `gv-soak` | Before long-session builds. |
| `gv-flaky` | After several scenario runs: flaky or broken? |
| `gv-health` | Before guessing names, after renames, after editing data. |
| `gv-eyes` | To see and drive the running game. |

Every skill gives the agent the same two rules: **never loosen a limit to make a check pass** (that's
the user's call), and **a check that looked at nothing is not a pass**. The skills are tested too:
[tests/skills](tests/skills/test_skills.py) checks that every command, path, config key and skill they name
exists, and [evals/](evals/) runs real agents on requests like "the rifle goes through his chest" and "just
make it pass" with `claude plugin eval`.

Also included: an after-edit hook that runs the fast load check when an agent edits a script or scene, a
git pre-commit check, a GitHub Actions template ([ci/github](ci/github/game-dev-verify.yml)), an MCP server
for any agent ([mcp/](mcp/gv_mcp.py)), and an editor dock that runs checks and selects the node a finding
points at.

## How it's different

- **Unit-test frameworks** ([GUT](https://github.com/bitwes/gut), [gdUnit4](https://github.com/godot-gdunit-labs/gdUnit4))
  test the code you wrote tests for. These checks test the game's content and how it plays, with no tests
  to write: levels, animation, UI, assets, sound.
- **Agents that play the game from outside** drive the window and look at pixels. These checks read the
  engine from inside, so they return measurements ("block it at (7, -0) and nothing gets out"), headless.
- **Built for agents:** exit codes and reports an agent can't misread, skills that route the work, and
  rules that stop it from making a check pass by relaxing it.

## What it can't do

- Say whether the game is fun, readable or good-looking. The brief grader marks those lines *unchecked*,
  and `gv-eyes` takes screenshots for a person to judge.
- Fix art. The grip fit can say that a rig's arms are too short for a rifle's foregrip, or that two clips
  hold it 30° apart, but the fix is a new clip or a different model.
- Know your game's rules without you. Sizes and limits come from you, once, in the configs.
- Measure an Unreal Shipping build: Shipping has no profiler or log, so `gv-unreal build` measures a Development
  package of the same cooked content. A packaged Unreal game also gets no random presses (game-dev-verify has no
  code inside it); Godot and Unity builds do. perf, startup and soak on Unity and Unreal still run in the editor,
  for comparing scenes; `build` is the one that measures what players get.
- Promise there are no false alarms on your game. Real games found about a dozen in game-dev-verify, now
  fixed ([docs/real-games.md](docs/real-games.md)); if a finding is wrong, it's a bug: please report it.

## Install

- **Claude Code plugin** (skills, the after-edit hook, the MCP server, `gv.sh` on the PATH):
  `/plugin marketplace add vampireal42-cell/game-dev-verify`, then `/plugin install game-dev-verify`.
  In your game: `gv.sh install .` for the Godot addon and `tools/gv.sh`.
- **Without the plugin:** `bin/gv.sh install /path/to/game` (or `bin\gv.cmd install ...`) copies the addon to
  `addons/game_dev_verify/`, the command (`gv.py`, with `gv.sh` for bash and `gv.cmd` for PowerShell and cmd),
  the core, presets and dashboard to `tools/`, and the skills to `.claude/skills/`.
- **MCP only:** `claude mcp add game-dev-verify -- python3 /path/to/game-dev-verify/mcp/gv_mcp.py`. Any MCP
  client works.

Godot 4.7 or newer (tested on 4.7.2 and 4.8), statically typed GDScript, and Python 3.8 or newer (standard
library only) for the command and the helpers. A run whose own tool script can't load stops at once (exit 2). `GODOT` sets the console executable, `GV_TIMEOUT` the time limit per run (default 600 s).
Reports go to `reports/gv/`; keep `reports/` out of version control.

## Unity

Unity 6 has its own command and skills, on the same reports, dashboard, known findings and rules:

```bash
game-dev-verify/bin/gv-unity.sh install /path/to/unity/project   # package, tools/gv-unity.sh, gvu-* skills
cd /path/to/unity/project                                         # close the Unity editor on it first
tools/gv-unity.sh load        # compile errors, missing scripts, deleted references, pink materials, load errors
tools/gv-unity.sh measure     # what setup needs: player size and speeds, markers, rigs, screens, sounds
tools/gv-unity.sh init action-3d                # starting configs in verify/ (or topdown-3d)
tools/gv-unity.sh level verify/level.json       # NavMesh reach to every goal, doors each body fits through
tools/gv-unity.sh physics verify/physics.json   # falling through floors, overlapping at spawn, thin walls
tools/gv-unity.sh ui verify/ui.json             # uGUI screens at several sizes, gamepad navigation, touch
tools/gv-unity.sh input       # Input System actions and Input Manager axes against the code
tools/gv-unity.sh save verify/save.json         # the game's save and load, round trip, value by value
tools/gv-unity.sh shots verify/shots.json       # screenshots against baselines (the same comparison as Godot)
tools/gv-unity.sh assets verify/assets.json     # model scale, pivots, textures, pixel art, credits
tools/gv-unity.sh audio verify/audio.json       # loudness, clipping, 3D sounds heard everywhere, mixer groups
tools/gv-unity.sh monkey verify/monkey.json     # play mode: random presses per seed; exceptions, NaN, falling out
tools/gv-unity.sh replay verify/replay.json     # play mode: recorded inputs again; do things still end the same?
tools/gv-unity.sh bot verify/bot.json           # play mode: walks to each goal with the real controls
tools/gv-unity.sh anim verify/anim.json         # Animator states that never play, renamed bones, events; each character's clips frame by frame: feet, pops, loops, held items
tools/gv-unity.sh fit verify/anim.json          # where each held item should sit in the hand over every frame; --write puts it in the prefab
tools/gv-unity.sh coop verify/coop.json         # a host and clients, each a built player (Netcode for GameObjects): steps, desync, lag
tools/gv-unity.sh test        # the project's Unity Test Framework tests (--playmode for PlayMode)
tools/gv-unity.sh export      # build list, scenes loaded by name, Resources paths, editor code in the game
tools/gv-unity.sh health      # UnityEvents calling methods that are gone, Find("...") of missing objects, unused files
tools/gv-unity.sh data verify/data.json         # ScriptableObjects against rules, every value side by side
tools/gv-unity.sh handheld    # every UI check at 1280x800, actions with no gamepad button, UI that doesn't scale
tools/gv-unity.sh rpc         # Netcode/Mirror RPCs any client can call without a sender check, BinaryFormatter
tools/gv-unity.sh pieces verify/pieces.json     # kit prefabs: collision vs mesh, z-fighting, who fits through
tools/gv-unity.sh sheet verify/sheet.json       # front, side and top views with bounds, bones and points
tools/gv-unity.sh level2d verify/level2d.json   # 2D: platformer jump chains or top-down paths, doors, spawns in walls
tools/gv-unity.sh tiles verify/tiles.json       # Tile collision against the drawn pixels: invisible walls, gaps
tools/gv-unity.sh anim2d verify/anim2d.json     # 2D clips: feet sinking or floating, pops, loops, sprite frames that jump
tools/gv-unity.sh brief verify/brief.md         # each line of the design brief: built, broken, missing or unchecked
tools/gv-unity.sh changed     # load only what changed since HEAD (or a ref) and what depends on it
tools/gv-unity.sh scenarios --repeat 5          # the tests 5 times, failures retried; then flaky sorts them
tools/gv-unity.sh map         # PROJECT_MAP.md: real class, field, action and scene names for agents
tools/gv-unity.sh all         # load, then every check with a config in verify/, in one editor
```

| Skill | When |
|---|---|
| `gvu-setup` | First time in a Unity project: installs, picks a preset, measures the real sizes, asks the rest. |
| `gvu-playtest` | Unity: random input, a bot that walks to each goal, recorded replays and determinism, in real play mode. |
| `gvu-verify` | After any change to a Unity project: load everything, level reach and doors, physics, UI, input, animation, save and load, screenshots, assets, audio, colours, translations, the tests. |
| `gvu-perf` | Unity: frame time and hitches in play, scene load time and memory, a long soak for objects that pile up. |

Each run starts Unity in batch mode (about 7 to 30 s). For several checks in a row, `tools/gv-unity.sh warm` keeps one
editor open for them (1 to 2 s a check; it quits after 5 idle minutes or on `stop`), and it picks up edits made in
between. `bin/gv-unity.sh demo` runs them all on the example. [unity/Example](unity/Example) is a small Unity
project with a bug of each kind planted ([docs/engines.md](docs/engines.md)).

## Unreal

Unreal Engine 5 has its own command and skill too. The checks are editor Python in a content-only
plugin, so there is nothing to compile:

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
tools/gv-unreal.sh ui verify/ui.json            # UMG at several screen sizes: off screen, cut text, contrast, focus
tools/gv-unreal.sh save verify/save.json        # the game's save and load, round trip: values that don't come back
tools/gv-unreal.sh monkey verify/monkey.json    # random input presses: Blueprint runtime errors, falling out
tools/gv-unreal.sh bot verify/bot.json          # walks to each goal with the real controls
tools/gv-unreal.sh test       # the project's automation tests (Project.Maps.PIE plays each map)
tools/gv-unreal.sh export     # default map, cook list, data files not staged, game modules that need the editor
tools/gv-unreal.sh health     # redirectors left by renames, assets nothing refers to
tools/gv-unreal.sh data verify/data.json        # data tables, data assets and Blueprint defaults against rules
tools/gv-unreal.sh handheld   # every UI check at 1280x800, actions with no gamepad button, text fields
tools/gv-unreal.sh rpc        # Server RPCs without validation or taking object pointers (C++)
tools/gv-unreal.sh pieces verify/pieces.json    # kit meshes: collision vs mesh, z-fighting, who fits through
tools/gv-unreal.sh sheet verify/sheet.json      # front, side and top views with bounds, bones and points
tools/gv-unreal.sh brief verify/brief.md        # each line of the design brief: built, broken, missing or unchecked
tools/gv-unreal.sh changed    # load only what changed since HEAD (or a ref) and what refers to it
tools/gv-unreal.sh map        # PROJECT_MAP.md: maps, Blueprints, widgets, input, C++ classes for agents
tools/gv-unreal.sh all        # load, then every check with a config in verify/, in one editor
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
checks with no edits in between: an editor that's open doesn't see assets changed on disk by another. [unreal/Example](unreal/Example) is a small
project with a bug of each kind planted. Tested on Unreal 5.9.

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

## This repo's own tests

The repo root is a small Godot test project. Every example fails on purpose somewhere:

```bash
bin/gv.sh demo                                     # every example check, one line each, then the planted-bug suite
bin/gv.sh check                                    # import, load everything, every test, skills, dashboard, MCP
bin/gv.sh level res://examples/level/level.json    # a room with one way out
bin/gv.sh anim res://examples/anim/anim.json       # a clean walk and six broken clips
bin/gv.sh fit res://examples/fit/fit.json          # a rifle through the chest, placed in the hand
bin/gv.sh ui res://examples/ui/ui.json             # one UI problem of each kind
bin/gv.sh level2d res://examples/level2d/platformer.json
bin/gv.sh replay res://examples/replay/replay.json # a recorded walk, replayed
bin/gv.sh shots res://examples/shots/shots.json    # opens a window
bin/gv.sh brief res://examples/brief/brief.md      # 5 built, 4 broken, 1 missing, 1 unchecked
bin/gv.sh dashboard
claude plugin eval . --tag integrity --runs 1      # the skills with real agents (costs usage)
```

The rest are in [examples/](examples/). [docs/LESSONS.md](docs/LESSONS.md) says why each check exists, from
the bugs that made it necessary.

**Planted-bug suites.** Each engine's demo (`bin/gv.sh demo`, `bin/gv-unity.sh demo`, `bin/gv-unreal.sh demo`)
ends by comparing every run with [tests/planted/](tests/planted/): its exit code, and its failures and warnings by
finding code, exactly. A planted bug it no longer finds fails the suite, and so does a finding nobody planted (a
false alarm). Some example parts are clean on purpose, or are traps from real games (a mouse-only action, a
fullscreen key with no gamepad button), so a false alarm shows up there too. After a change that should change
what a demo finds, `demo --record` rewrites the file; read its diff before committing it. Godot: 23 runs, 61
planted failures (run on every push). Unity: 32 runs, 94. Unreal: 28 runs, 63.

**Nightly.** Godot's suite runs on GitHub's free machines on every push and every night
([.github/workflows/check.yml](.github/workflows/check.yml)). Unity and Unreal need a machine with the editors:
`python bin/nightly.py` runs every engine's tests and planted-bug suite under time limits and writes
`reports/nightly/<date>.md`. Run it from Windows Task Scheduler, or register the machine as a self-hosted GitHub
runner labelled `gv-engines` and set the repository variable `GV_ENGINES_RUNNER` to `true` to turn on
[.github/workflows/engines.yml](.github/workflows/engines.yml). The machine has to be on, with the example projects
closed in the editors.

## Using it with an agent studio

game-dev-verify works inside projects run by agent-studio setups. For
[Claude-Code-Game-Studios](https://github.com/Donchitos/Claude-Code-Game-Studios), see
[docs/with-ccgs.md](docs/with-ccgs.md): where it installs, and how its checks back a story's evidence and
a phase gate.

## Credits

MIT licensed ([LICENSE](LICENSE)).
