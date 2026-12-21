<p align="center"><img src="docs/images/icon.png" width="112" alt="Game-Dev-Verify"></p>

<h1 align="center">Game-Dev-Verify</h1>

<p align="center"><b>AI agents can write your game. They can't see it. Game-Dev-Verify measures what they can't see.</b></p>

<p align="center">
<a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-green.svg" alt="License: MIT"></a>
<a href="https://godotengine.org"><img src="https://img.shields.io/badge/Godot-4.7%2B-478cbf.svg" alt="Godot 4.7+"></a>
<a href="#unity"><img src="https://img.shields.io/badge/Unity-6-222c37.svg" alt="Unity 6"></a>
<a href="#unreal"><img src="https://img.shields.io/badge/Unreal-5.9-313131.svg" alt="Unreal 5.9"></a>
<a href="#install"><img src="https://img.shields.io/badge/Claude%20Code-plugin-d97757.svg" alt="Claude Code plugin"></a>
<a href="#the-checks"><img src="https://img.shields.io/badge/checks-48-blue.svg" alt="48 checks"></a>
<a href="#skills-for-agents"><img src="https://img.shields.io/badge/skills-27-blue.svg" alt="27 skills"></a>
<a href="#this-repos-own-tests"><img src="https://img.shields.io/badge/planted%20bugs%20caught-256-brightgreen.svg" alt="256 planted bugs caught"></a>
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

Game-Dev-Verify includes 48 checks that look inside the running engine and answer with
numbers, and 27 skills that tell an agent which checks to run, how to read them, and what it must never
do to make them pass. Free, open source, headless, and every run has a time limit.

## One harness, three engines

| Engine | Command | What runs | Planted-bug suite |
|---|---|---|---|
| **Godot 4.7+** | `gv` | All 39 core checks in the engine headless, tried on six real open-source games ([docs/real-games.md](docs/real-games.md)) | 23 runs, 63 bugs, on every push |
| **Unity 6** | `gv-unity` | Core checks except the live "eyes" bridge, in the editor in batch mode. Co-op uses real built players over Netcode for GameObjects. | 32 runs, 96 bugs |
| **Unreal 5.9** | `gv-unreal` | Core checks except the eyes bridge and three 2D checks, plus [Blueprint logic](docs/unreal.md#blueprint-logic), [enemy AI](docs/unreal.md#enemy-ai) and [gameplay scenarios](docs/unreal.md#gameplay-scenarios). Supports Blueprint and C++ projects, [multiplayer verification](docs/unreal.md#multiplayer) and Unreal MCP. | 37 runs, 97 bugs |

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

The 39 core checks fall into six groups. Each one has a command, a config with your game's numbers, and an example in
[examples/](examples/) that is right in one place and wrong in the others. Every check, in full:
[docs/checks.md](docs/checks.md).

| Group | Checks |
|---|---|
| Every change | `load`, `changed`, `test`, `scenarios`, `flaky`, `health`, `map`, `rpc` |
| Levels and worlds | `level`, `pieces`, `level2d`, `tiles`, `physics` |
| Characters and animation | `anim`, `fit`, `anim2d`, `sheet` |
| Look, sound and content | `ui`, `handheld`, `l10n`, `shots`, `audio`, `assets`, `data`, `a11y`, `input` |
| Play, multiplayer and performance | `replay`, `monkey`, `bot`, `determinism`, `coop`, `save`, `export`, `build`, `startup`, `perf`, `soak`, eyes |
| Progress | `brief`, `dashboard`, `measure` |
| Unreal-specific checks | `blueprint`, `gameplay`, `ai`, `multiplayer`, `dedicated`, `gas`, `gas_prediction`, `gas_batch`, `travel` |

`gv.sh all` runs every check that has a config in `verify/` (most in one Godot launch) and ends with a table;
`gv.sh again` re-runs the last check exactly as it ran; `--new` fails only on problems that weren't there
before (`--accept-known` records today's). Every run says how long it took.

## Skills for agents

27 Claude Code skills, in [skills/](skills/): `gv-verify` after any change picks the checks that fit what
changed; `gv-setup` sets a project up; the rest cover levels, animation, UI, audio, assets, playtests,
co-op, performance and more ([docs/skills.md](docs/skills.md)). Unity has `gvu-*` and Unreal `gvx-*`.

Every skill gives the agent the same two rules: **never loosen a limit to make a check pass** (that's
the user's call), and **a check that looked at nothing is not a pass**. Also included: an after-edit hook,
a git pre-commit check, a GitHub Actions template, an MCP server for any agent, and an editor dock.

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

Unity 6 has its own command and skills (`gvu-*`) on the same reports, dashboard, known findings and rules:

```bash
game-dev-verify/bin/gv-unity.sh install /path/to/unity/project   # package, tools/gv-unity.sh, gvu-* skills
cd /path/to/unity/project                                         # close the Unity editor on it first
tools/gv-unity.sh load        # compile errors, missing scripts, deleted references, pink materials
tools/gv-unity.sh init action-3d                # starting configs in verify/
tools/gv-unity.sh all         # load, then every check with a config in verify/, in one editor
```

Every command, the skills, and the warm editor that takes a check from ~20 s to 1 to 2 s:
[docs/unity.md](docs/unity.md).

## Unreal

Unreal 5.9 has its own command and skills (`gvx-*`). The main plugin runs editor Python.
[Runtime tree identity](docs/unreal.md#runtime-tree-identity), [dedicated servers](docs/unreal.md#dedicated-server) and [GAS](docs/unreal.md#gameplay-ability-system) also require Unreal’s C++ toolchain.

```bash
game-dev-verify/bin/gv-unreal.sh install /path/to/unreal/project  # plugin, tools/gv-unreal.sh, gvx-* skills
cd /path/to/unreal/project                                        # close the Unreal editor on it first
tools/gv-unreal.sh load       # every asset, Blueprint and map: deleted references, missing parents
tools/gv-unreal.sh init action-3d   # starter configs in verify/
tools/gv-unreal.sh all        # load, then every check with a config in verify/
```

Use `tools/gv-unreal.sh blueprint` to find disconnected execution paths, unreachable custom events and
missing Blueprint Interface handlers. See [Blueprint logic](docs/unreal.md#blueprint-logic) for the example and settings.

Run `tools/gv-unreal.sh multiplayer verify/multiplayer.json` to check replication, server authority,
RPC effects, player synchronisation and desync. The [example](unreal/Example/verify/multiplayer.json)
uses Unreal’s network driver with a listen server and two clients.
Use `tools/gv-unreal.sh dedicated verify/dedicated.json` for [late joins and reconnects](docs/unreal.md#dedicated-server) on a dedicated PIE server.
Use `tools/gv-unreal.sh gas verify/gas.json` to check [Gameplay Ability System](docs/unreal.md#gameplay-ability-system) costs, cooldowns, effects and tags.
Use `tools/gv-unreal.sh gas_prediction verify/gas_prediction.json` to check [client prediction, server correction and rollback](docs/unreal.md#gas-prediction).
Use `tools/gv-unreal.sh gas_batch verify/gas_batch.json` for [overlapping casts, prediction chains and packaged sessions](docs/unreal.md#gas-batches).
Use `tools/gv-unreal.sh travel verify/travel.json` to check [map travel](docs/unreal.md#map-travel), possession and persistent progress.

Run `tools/gv-unreal.sh ai verify/ai.json` to check Behaviour Trees and observe enemy detection,
pathfinding, chasing and attacks. The [example](unreal/Example/verify/ai.json) exercises a working guard
and six broken encounters in Play In Editor, including a switch to the wrong tree.

Unreal also has [gameplay scenarios](docs/unreal.md#gameplay-scenarios). Run
`tools/gv-unreal.sh gameplay verify/gameplay.json` to verify combat, damage, inventory, interactions and
objectives. The [example](unreal/Example/verify/gameplay.json) checks ammo and health after a shot,
opens a chest, collects a key and catches a quest that pays twice.

Every command, the skills, the warm editor, and running checks in the open editor through Unreal's own MCP
server: [docs/unreal.md](docs/unreal.md).

## This repo's own tests

`bin/gv.sh demo` runs every example check and compares each run with [tests/planted/](tests/planted/): every
planted bug must be found, exactly, and nothing else (a finding nobody planted is a false alarm). Godot: 23 runs,
63 planted bugs, on every push. Unity: 32 runs, 96. Unreal: 37 runs, 97. `bin/gv.sh check` runs everything
else. More, and the nightly run for Unity and Unreal: [docs/testing.md](docs/testing.md).

## Using it with an agent studio

[Game-Dev-Forge](https://github.com/vampireal42-cell/game-dev-forge) is a free AI game studio built on these
checks: seven stages from idea to release, each ending at a gate of Game-Dev-Verify checks. It also works inside
other agent-studio setups; for [Claude-Code-Game-Studios](https://github.com/Donchitos/Claude-Code-Game-Studios),
see [docs/with-ccgs.md](docs/with-ccgs.md).

## Credits

MIT licensed ([LICENSE](LICENSE)).
