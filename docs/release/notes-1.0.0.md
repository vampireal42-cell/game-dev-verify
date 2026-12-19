# Game-Dev-Verify 1.0.0

**AI agents can write your game. They can't see it. Game-Dev-Verify measures what they can't see.**

1.0 is the release where Unity and Unreal reach Godot's level. The same checks, with the same reports, rules
and dashboard, now run on all three engines, and each engine has a planted-bug suite that must find every
bug, exactly, with no false alarms:

| Engine | Command | Planted-bug suite |
|---|---|---|
| Godot 4.7+ | `gv` | 23 runs, 61 bugs, on every push |
| Unity 6 | `gv-unity` | 30 runs, 90 bugs |
| Unreal 5.9 | `gv-unreal` | 27 runs, 62 bugs |

## What's in it

- **39 checks** that look inside the running engine, headless, under a time limit: loading, levels (reach,
  door clearance, one way out), physics, animation frame by frame (feet, pops, loops, held items through the
  body), grip fit, UI at every size and on a handheld, translations, screenshots, audio, assets, input, save
  and load, random input, a bot with the real controls, replays, determinism, co-op with lag and desync, the
  real build, load time, perf, soak, and a design brief graded built, broken, missing or unchecked.
- **27 Claude Code skills** that pick the checks for what changed, read the results, and never loosen a limit
  to make a check pass.
- **Exit codes an agent can't misread:** 0 passed, 1 failed, 2 not run (which is never a pass), and a report
  with a number in every finding.
- **A dashboard** with every check's trend, the run history and the graded brief.

## New in 1.0 for Unity and Unreal

Frame-by-frame animation and held items, grip fit, co-op smoke runs (Unity: real built players over Netcode
for GameObjects; Unreal: a listen server and clients in the editor), lag, jitter and loss, goal effects in the
bot, the design brief, 2D levels, tiles and 2D animation on Unity, the packaged build measured, and Unreal's
checks inside the open editor through Unreal MCP. Full list: [CHANGELOG.md](../../CHANGELOG.md).

## Get it

```bash
# Claude Code plugin
/plugin marketplace add vampireal42-cell/game-dev-verify
/plugin install game-dev-verify

# or straight into a project
git clone https://github.com/vampireal42-cell/game-dev-verify
game-dev-verify/bin/gv.sh install /path/to/godot/game        # or gv-unity.sh / gv-unreal.sh
```

Free and open source (MIT). Needs Python 3.8+ and the engine; nothing paid.
