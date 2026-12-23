# This repo's own tests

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

The rest are in [examples/](../examples/). [docs/LESSONS.md](LESSONS.md) says why each check exists, from
the bugs that made it necessary.

**Planted-bug suites.** Each engine's demo (`bin/gv.sh demo`, `bin/gv-unity.sh demo`, `bin/gv-unreal.sh demo`)
ends by comparing every run with [tests/planted/](../tests/planted/): its exit code, and its failures and warnings by
finding code, exactly. A planted bug it no longer finds fails the suite, and so does a finding nobody planted (a
false alarm). Some example parts are clean on purpose, or are traps from real games (a mouse-only action, a
fullscreen key with no gamepad button), so a false alarm shows up there too. After a change that should change
what a demo finds, `demo --record` rewrites the file; read its diff before committing it. Godot: 28 runs, 85
planted failures (run on every push). Unity: 37 runs, 118. Unreal: 37 runs, 99. The Unreal demo builds native helpers for [runtime tree identity](unreal.md#runtime-tree-identity), [GAS](unreal.md#gameplay-ability-system) and [dedicated sessions](unreal.md#dedicated-server) and requires Unreal’s C++ toolchain. The separate [packaged GAS integration test](unreal.md#packaged-development-sessions) uses `GV_GAS_EXE` and runs both planted and clean batches.

![The three engines' planted-bug suites side by side](images/engines.svg)

**Nightly.** Godot's suite runs on GitHub's free machines on every push and every night
([.github/workflows/check.yml](../.github/workflows/check.yml)). Unity and Unreal need a machine with the editors:
`python bin/nightly.py` runs every engine's tests and planted-bug suite under time limits and writes
`reports/nightly/<date>.md`. Run it from Windows Task Scheduler, or register the machine as a self-hosted GitHub
runner labelled `gv-engines` and set the repository variable `GV_ENGINES_RUNNER` to `true` to turn on
[.github/workflows/engines.yml](../.github/workflows/engines.yml). The machine has to be on, with the example projects
closed in the editors.
