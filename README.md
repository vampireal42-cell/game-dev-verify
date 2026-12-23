<p align="center"><img src="docs/images/icon.png" width="112" alt="Game-Dev-Verify"></p>

<h1 align="center">Game-Dev-Verify</h1>

<p align="center"><b>AI agents can write your game. They can't see it.<br>Game-Dev-Verify looks inside the running engine and measures what they broke.</b></p>

<p align="center">
<a href="#unreal"><img src="https://img.shields.io/badge/Unreal-5.9-7b4fc9.svg" alt="Unreal 5.9"></a>
<a href="#unity"><img src="https://img.shields.io/badge/Unity-6-222c37.svg" alt="Unity 6"></a>
<a href="#godot"><img src="https://img.shields.io/badge/Godot-4.7%2B-478cbf.svg" alt="Godot 4.7+"></a>
<a href="https://github.com/vampireal42-cell/game-dev-verify/actions/workflows/check.yml"><img src="https://github.com/vampireal42-cell/game-dev-verify/actions/workflows/check.yml/badge.svg" alt="Godot checks on every push"></a>
<a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-green.svg" alt="License: MIT"></a>
</p>

<p align="center">
<a href="#quick-start">Quick start</a> ·
<a href="#where-each-engine-stands">Engines</a> ·
<a href="#what-it-catches">What it catches</a> ·
<a href="#unreal">Unreal</a> ·
<a href="#unity">Unity</a> ·
<a href="#godot">Godot</a> ·
<a href="#skills-for-agents">Skills</a> ·
<a href="#limits">Limits</a> ·
<a href="CHANGELOG.md">Changelog</a>
</p>

An agent adds an ability, retargets a rifle animation or restyles a menu in seconds, then tells you it
works. It doesn't know that the client keeps a buff the server rejected, that the rifle now goes through the
character's chest, or that the Quit button is off the screen at 1280x800. Neither do you, until you play it.

Game-Dev-Verify gives the agent **48 checks** that answer with numbers, and **27 skills** that tell it which to
run and what it must never do to make them pass. It's free, open source and runs from the command line.

![The nine Unreal-only checks, each finding every bug planted in the example project](docs/images/unreal.svg)

## Where each engine stands

**Unreal is the main focus.** It gets new checks first, and it's the only engine with the nine gameplay and
multiplayer checks pictured above. Unity and Godot have the core checks and are behind on the rest.

| | Unreal 5.9 | Unity 6 | Godot 4.7+ |
|---|---|---|---|
| Command | `gv-unreal` | `gv-unity` | `gv` |
| Core checks: loading, levels, animation, UI, physics, saves, co-op, performance | Yes | Yes | Yes |
| Gameplay scenarios, enemy AI, map travel | **Yes** | Not yet | Not yet |
| Multiplayer authority, dedicated servers | **Yes** | Not yet | Not yet |
| Blueprint logic, Gameplay Ability System | **Yes** | Unreal only | Unreal only |
| 2D levels, tiles and animation | No | Yes | Yes |
| Live view of the running game over MCP | No | No | Yes |
| Planted bugs its suite must find | 97 in 37 runs | 96 in 32 runs | 63 in 23 runs |
| Suite runs automatically | Not yet | Not yet | Every push and every night |

The full list, check by check: [docs/engines.md](docs/engines.md).

## Quick start

You need Python 3.8 or newer and your engine. Close the Unreal or Unity editor on the project first.

```bash
git clone https://github.com/vampireal42-cell/game-dev-verify
game-dev-verify/bin/gv-unreal.sh install /path/to/your/project   # or gv-unity.sh, or gv.sh for Godot
cd /path/to/your/project
tools/gv-unreal.sh load                # does every asset, Blueprint and map load?
tools/gv-unreal.sh init action-3d      # starter configs in verify/
tools/gv-unreal.sh all                 # load, then every check that has a config
```

On Windows without Git Bash, use the `.cmd` files instead: `tools\gv-unreal.cmd load`.

Then ask your agent for the setup skill: `/gvx-setup` on Unreal, `/gvu-setup` on Unity, `/gv-setup` on Godot.
It measures your game's real sizes and asks you for the rest. After any change, `/gvx-verify`, `/gvu-verify` or
`/gv-verify` runs the checks that fit what changed.

**As a Claude Code plugin**, with the skills, an after-edit hook and the MCP server:

```
/plugin marketplace add vampireal42-cell/game-dev-verify
/plugin install game-dev-verify
```

## What it catches

| What agents get wrong | What catches it |
|---|---|
| "It compiles", but a scene nobody opened no longer loads | `load`, `changed` |
| The player can't reach the goal, fit through the door or get out of the room | `level`, `level2d` |
| Guns through the body, sliding feet, a hand off the foregrip | `anim`, `fit` |
| A menu that breaks at another resolution, on a handheld or in a longer language | `ui`, `handheld`, `l10n` |
| "Co-op works", tested with one player | `coop`, and on Unreal `multiplayer` and `dedicated` |
| An ability that costs nothing, or a rejected cast whose effects stay | `gas`, `gas_prediction`, `gas_batch` (Unreal) |
| An enemy that sees the player and does nothing | `ai` (Unreal) |
| A quest that pays twice | `gameplay` (Unreal) |
| "Saving works", but the gold isn't in the file | `save`, and across maps `travel` (Unreal) |
| Crates through the floor, a bullet through a thin wall | `physics` |
| A model imported 100x too big or lying on its side | `assets` |
| Something that used to look or play right and now doesn't | `shots`, `replay` |
| Nobody mashed buttons or walked the level after the change | `monkey`, `bot` |
| "It's done", with half the design brief unproven | `brief` |

Every check exits 0 (passed), 1 (failed) or 2 (**not run, which is never a pass**). It prints what it looked at and
writes a report. Here is one on Godot:

```
$ tools/gv.sh level verify/level.json
  B  yard    1 fails, 0 warns, 1 notes  (navmesh 42 polygons; looked at 3 door, 1 goal, 0 cover, 1 hide, 0 pieces)
      fail cover_gap (dressing): 20.0 m without cover on the route Door_Gate to Goal_Yard near (-3, 12), limit 10 m
  C  store   1 fails, 0 warns, 0 notes  (navmesh 20 polygons; looked at 1 door, 1 goal, 0 cover, 0 hide, 0 pieces)
      fail one_way_out (layout): Goal_Store has one way out: block it at (7, -0) and nothing gets out
LEVEL AUDIT FAILED (an area graded C or worse)
```

What each check measures: [docs/checks.md](docs/checks.md). Reports: [docs/report-format.md](docs/report-format.md).

### In pictures

| Rifle placement: before | After `fit` |
|---|---|
| ![A rifle placed through the chest](docs/images/grip_fit_before.png) | ![The same rifle in the hand, pointing forward](docs/images/grip_fit_after.png) |

`shots` compares screenshots with a baseline you accepted, and marks what changed in red:

![Screenshot regression: baseline, new, and the changed pixels in red](docs/images/screenshot_diff.png)

`dashboard` puts every check's last result, its trend and the graded design brief on one page:

![The dashboard: a card per check with its trend line, recent runs, the graded design brief](docs/images/dashboard.jpg)

These were taken on the Godot examples. The dashboard and the reports are the same on all three engines.

## Unreal

Works with Blueprint and C++ projects. These nine checks play your game in the editor or read its Blueprints:

| Check | What it verifies |
|---|---|
| [`gameplay`](docs/unreal.md#gameplay-scenarios) | Combat, damage, inventory, interactions and objectives, action by action |
| [`ai`](docs/unreal.md#enemy-ai) | Behavior Trees, detection, pathfinding, chasing and attacks |
| [`blueprint`](docs/unreal.md#blueprint-logic) | Disconnected execution wires, events nothing calls, missing interface handlers |
| [`multiplayer`](docs/unreal.md#multiplayer) | Replication, server authority, RPC effects, player sync and desync |
| [`dedicated`](docs/unreal.md#dedicated-server) | Late joins and reconnects on a dedicated server in Play In Editor |
| [`gas`](docs/unreal.md#gameplay-ability-system) | Ability activation, costs, cooldowns, effects and tags |
| [`gas_prediction`](docs/unreal.md#gas-prediction) | Client prediction, server correction and rollback after a rejection |
| [`gas_batch`](docs/unreal.md#gas-batches) | Overlapping casts and prediction chains, also between two packaged game processes |
| [`travel`](docs/unreal.md#map-travel) | Level changes, possession and progress that must survive them |

`dedicated`, the three GAS checks and [exact Behavior Tree checks](docs/unreal.md#runtime-tree-identity) build a small
native helper, so they need Unreal's C++ toolchain. The rest run on editor Python alone.

To see them find every planted bug in [unreal/Example](unreal/Example), run `bin/gv-unreal.sh demo`. For repeated
runs, `tools/gv-unreal.sh warm` keeps an editor open and most checks take 1 to 10 seconds. Everything else,
including running checks through Unreal's own MCP server: [docs/unreal.md](docs/unreal.md).

## Unity

Unity 6 has the core checks, including 2D and co-op between real built players over Netcode for GameObjects. The
nine Unreal checks above have no Unity version.

```bash
game-dev-verify/bin/gv-unity.sh install /path/to/unity/project
cd /path/to/unity/project
tools/gv-unity.sh load        # compile errors, missing scripts, deleted references, pink materials
tools/gv-unity.sh all
```

Every command and the warm editor (1 to 2 seconds a check): [docs/unity.md](docs/unity.md).

## Godot

Godot is where the project started. It has every core check and an editor dock, it's the only engine whose suite
runs on every push, and its checks were tried on six open-source games ([docs/real-games.md](docs/real-games.md)).
The nine Unreal checks above have no Godot version.

```bash
game-dev-verify/bin/gv.sh install /path/to/godot/project
cd /path/to/godot/project
tools/gv.sh import
tools/gv.sh load --skip res://addons
tools/gv.sh all
```

It needs Godot 4.7 or newer (tested on 4.7.2 and 4.8) and statically typed GDScript. Set `GODOT` to the console
executable. Without installing anything, `bin/gv.sh demo` runs every example in a little over a minute.

The MCP server runs these checks and lets an agent look at and drive the running game. It's Godot only, and works
with any MCP client: `claude mcp add game-dev-verify -- python3 /path/to/game-dev-verify/mcp/gv_mcp.py`.

## Skills for agents

The [27 skills](docs/skills.md) work in Claude Code: `gvx-*` for Unreal, `gvu-*` for Unity and `gv-*` for Godot.
They pick the checks that fit a change and explain the findings, and they hold the agent to two rules:

1. **Never loosen a limit to make a check pass.** Limits are your call.
2. **A check that looked at nothing is not a pass.**

Useful with any agent: `again` repeats the last check exactly, `--accept-known` records today's findings, and `--new`
then fails only on new ones. There's also a [GitHub Actions template](ci/github/) for your game.

## Limits

- **It can't tell you whether the game is fun or good-looking.** `brief` marks those lines *unchecked*, for a person.
- **It doesn't fix art.** It can say a rig's arms are too short for a rifle; you still need a new clip or model.
- **It needs your numbers.** Player size, jump distance and budgets come from you, once, in the configs.
- **It can't measure an Unreal Shipping build**, which has no profiler or log. `build` measures a Development package
  of the same content.
- **Most Unreal network checks run on one machine, inside the editor.** Remote machines and online accounts need
  their own testing.
- **It can be wrong.** Trying it on real games turned up about a dozen false alarms, now fixed. If a finding is wrong,
  please [report it](https://github.com/vampireal42-cell/game-dev-verify/issues).

It works beside unit-test frameworks such as [GUT](https://github.com/bitwes/gut) and
[gdUnit4](https://github.com/godot-gdunit-labs/gdUnit4), which test your code. This tests the game's content and how
it plays.

## How it's tested

Each engine has an example project with bugs planted on purpose. The `demo` command must find every one of them and
nothing else, so a missed bug and a false alarm both fail the suite.

![The three engines' planted-bug suites side by side](docs/images/engines.svg)

How to run them, and the nightly run for Unreal and Unity: [docs/testing.md](docs/testing.md). To contribute:
[CONTRIBUTING.md](CONTRIBUTING.md).

Using [Claude-Code-Game-Studios](https://github.com/Donchitos/Claude-Code-Game-Studios)? See
[docs/with-ccgs.md](docs/with-ccgs.md) to add these checks to it.

## License

MIT ([LICENSE](LICENSE)).
