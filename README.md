# godot-verify (working title)

**Checks for AI-assisted Godot 4 development.** Agents can already edit and run Godot projects. These
tools let them (and you) *check* the result: does every file load, do the kit pieces z-fight, does a
body fit through the door, does the level leave a goal with only one way out. Every tool runs
headless, exits 0/1, prints what it looked at, and writes a report with numbers in every finding.

Status: early, private. See [docs/PLAN.md](docs/PLAN.md) for the plan and [docs/LESSONS.md](docs/LESSONS.md)
for why each check exists.

## Tools so far

| Tool | Run | What it answers |
|------|-----|-----------------|
| Load everything | `bin/gv.sh load` | Does every script, scene and resource load and instance with no engine errors? |
| Changed only | `bin/gv.sh changed [REF]` | Same, for files changed since a git ref plus everything that uses them. |
| Tests | `bin/gv.sh test` | Runs `test_*.gd` (extends `GVTest`) under `res://tests`. `await` allowed. |
| Piece check | `bin/gv.sh pieces CONFIG` | Kit pieces: structure, collision vs mesh, z-fighting (alone and in a run), who fits through, walls block, walkable tops, real climbs. |
| Level audit | `bin/gv.sh level CONFIG` | Per-area navmesh: reach, door clearance per body, longest stretch without cover, one way out. Plus floating, doubled and off-grid pieces, z-fighting between pieces, invisible walls and ghost meshes, cost budgets and sightlines. A/B/C grade per area, "who fixes" per finding. |
| Co-op smoke | `bin/gv.sh coop CONFIG` | Starts a real host and N clients on this PC, runs your steps (spawn, move...) in sync and checks what every peer sees, e.g. "each client sees the other client move". Your game plugs in through a small adapter script. |
| Perf probe | `bin/gv.sh perf CONFIG` | Average and worst frame, what switching each group or class off saves (median of alternating rounds), the costliest per-frame scripts, hitches along a camera tour, object and memory growth. Headless measures CPU; run windowed for GPU. |
| Scenarios | `bin/gv.sh scenarios` | Runs every scenario scene (quits 0 or 1) as its own process, a few at a time, with a time limit each. A failure gets one retry on its own: passing then is recorded as flaky, never as a pass. Every result goes into a history file with its commit. `--repeat N` is a flakiness soak. |
| Flakiness | `bin/gv.sh flaky` | Reads the history: proven flaky, suspected (under 3 runs), fixed or flaky (read that commit), failing, stable. No history is NOT ASSESSED, never "stable". |
| Soak | `bin/gv.sh soak CONFIG` | Runs one scene for minutes, sampling objects, orphan nodes, resources, memory and frame time. Steady orphan climbs fail; other climbs and late hitches are concerns. A run shorter than `min_seconds` is never a pass. |

Your game's rules (body sizes, door pieces, cover limits, grade rules, who fixes what) live in a
JSON config. See [examples/pieces/pieces.json](examples/pieces/pieces.json) and
[examples/level/level.json](examples/level/level.json) and [examples/coop/smoke.json](examples/coop/smoke.json)
(with its adapter [box_adapter.gd](examples/coop/box_adapter.gd)); the full key list is at the top of
`gv_piece_check.gd`, `gv_level_audit.gd` and `gv_coop_smoke.gd`.

## Use it in your project

1. Install: `bin/gv.sh install /path/to/game`. This copies the addon to `addons/godot_verify/`, the wrapper
   to `tools/gv.sh` and the agent skills to `.claude/skills/gv-*`.
2. In the project: `tools/gv.sh import`, then `tools/gv.sh load --skip res://addons`.
3. Write configs from the examples (the `gv-setup` skill walks an agent through it), or call Godot directly:

```
godot --headless --path /path/to/game res://addons/godot_verify/load_check/load_all.tscn -- --skip res://addons
```

`GODOT` sets the console executable, `GV_TIMEOUT` the time limit in seconds (default 600).
Godot 4.7 or newer (tested on 4.7.2 and 4.8). Scripts are fully statically typed.

## Agent skills

Claude Code skills in [skills/](skills/), installed by `bin/gv.sh install`:

| Skill | When |
|-------|------|
| `gv-verify` | After any change: picks the checks that fit what changed, runs them, reports what was looked at. |
| `gv-piece-check` | After making or changing kit pieces: adds rules for new pieces, fixes faults at the source. |
| `gv-level-audit` | After building or changing a level: reads the grades and routes each finding to its fixer. |
| `gv-coop-smoke` | After changing networking: runs the smoke, extends the adapter, reads kept logs. |
| `gv-perf` | After adding per-frame work, or when slow: measures, ranks what to fix by ms saved. |
| `gv-flaky` | After several scenario runs: sorts flaky from broken, finds causes, rules out real bugs first. |
| `gv-soak` | Before long-session builds: long run, reads leak trends, checklist for what headless can't see. |
| `gv-setup` | First time in a project: installs and writes the first configs from the project's real sizes. |

The skills never let an agent relax a limit to make a check pass; that stays the user's call. `gv-flaky` and
`gv-soak` are adapted from [Claude-Code-Game-Studios](https://github.com/Donchitos/Claude-Code-Game-Studios) (MIT).

## This repo's own tests

The repo root is a small Godot 4.7 test project (Jolt physics) with neutral, box-built example pieces
and a sample level:

```
bin/gv.sh check                                   # import + load everything + all tests
bin/gv.sh pieces res://examples/pieces/pieces.json
bin/gv.sh level res://examples/level/level.json   # exits 1 on purpose: the sample has a one-way-out room
bin/gv.sh coop res://examples/coop/smoke.json     # host + 2 clients, about 2 s
bin/gv.sh perf res://examples/perf/perf.json      # finds the example's deliberately slow script
bin/gv.sh scenarios --dir res://examples/scenarios # one example scenario
bin/gv.sh soak res://examples/soak/soak.json --seconds 20   # short, so NOT ASSESSED by design
```

## License

MIT. See [LICENSE](LICENSE).
