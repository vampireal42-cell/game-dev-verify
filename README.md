# game-dev-verify (working title)

**A verification harness for AI-assisted Godot 4 development.** Agents can already edit and run Godot
projects. These tools let them (and you) *check* the result across the whole game: does every file
load, does the gun stay in the hand and out of the body, do feet slide, does a menu break at 1280x800,
is a sound clipping, does a client that joins late see the world, does a model come in 100x too big,
does the level leave a goal with only one way out. Every tool runs headless (pictures need a window),
exits 0/1/2, prints what it looked at, and writes a report with numbers in every finding. Agents can
also *look at* the running game: a bridge and an MCP server give them its tree, state, input and
screenshots.

Status: early, private. See [docs/PLAN.md](docs/PLAN.md) for the plan and [docs/LESSONS.md](docs/LESSONS.md)
for why each check exists.

## Tools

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
| Animation | `bin/gv.sh anim CONFIG` | Every clip, frame by frame: held items (grip in the hand, not through the body or floor, second hand on the foregrip, barrel forward, not on its side), limbs passing through the body (capsules per bone, beyond what the rest pose already overlaps), feet (sinking, floating, sliding against the clip's speed, footstep events off the touchdowns), loops, one-frame snaps, AnimationTree states (unreachable, dead ends, no cross-fade), the rig (bones, height, facing). Any rig, any clip source; code-driven animation is sampled while the scene runs. `--sheets` (windowed) renders each bad clip's worst frame. |
| Grip fit | `bin/gv.sh fit CONFIG` | Where a held item should sit in the hand: searches position and rotation against every sampled frame of the hold and aim clips (grip in the palm, body, floor, foregrip, aim, upright), re-checks the result for real, prints before → after and the transform; then fits each clip alone to say whether the clips disagree or a clip's pose can't hold it. `--write` saves it into the scene, `--sheets` (windowed) renders before and after. About 2 s on the example, 35 s on a 58-bone Mixamo rig with 5 clips. |
| Render sheets | `bin/gv.sh sheet CONFIG` | Front, side and top orthographic views with bounds, size in metres, bones and marked points, as one PNG (opens a window). |
| Project map | `bin/gv.sh map` | PROJECT_MAP.md: every class, signal, public function, export, scene, connection, autoload, input action and group, for agents to read before guessing a name. |
| Code health | `bin/gv.sh health [CONFIG]` | Scene connections to signals or methods that are gone, `$Node/Path`s to nodes a scene doesn't have, files nothing uses, files changed outside an owner's folders. |
| Data | `bin/gv.sh data CONFIG` | Resource files: required fields, ranges, allowed values, existing paths, unique ids, and a balance table of every value side by side. |
| Assets | `bin/gv.sh assets CONFIG` | Models per type: real size, pivot at the base, upright, mirrored or unapplied scale, triangles, materials, collision present and simple. Textures: size, power of two, mipmaps. A credits row per asset with the AI tool used, summed up as an AI disclosure. |
| UI | `bin/gv.sh ui CONFIG` | Every screen at several window sizes: off-screen controls, cut-off text, overlaps, font px, contrast, gamepad focus (unreachable, dead ends, nothing focused), and again with every string 40% longer. |
| Audio | `bin/gv.sh audio CONFIG` | Loudness (LUFS) and peaks per category, missing and unused sounds, buses that don't exist, 3D sounds heard too far, and sounds that must play when something happens (cues; `GVAudioSpy` in scenarios). |
| RPC audit | `bin/gv.sh rpc` | `any_peer` RPCs that never check the sender, RPCs taking objects, object decoding switched on. |
| Eyes | MCP `eyes_*`, or `eyes_host.tscn` | The running game, for an agent: scene tree, get/set/call, actions, keys and mouse, hold and wait, snapshots (position, velocity, animation, state-machine state), record and replay input, screenshots from any camera. Localhost only, token protected. |
| 2D level | `bin/gv.sh level2d CONFIG` | Platformer: can a chain of jumps (height, distance, falls) reach every goal? Top-down: a navmesh path for the body's size. Both: does the body fit through every door, does anything spawn inside a wall, node/light/shape budgets. |
| TileSet | `bin/gv.sh tiles CONFIG` | Each tile's collision against its drawn pixels: invisible walls, collision over empty space or missing under a solid drawing, polygons sticking out of the tile, sheets that don't divide into tiles. |
| 2D animation | `bin/gv.sh anim2d CONFIG` | Sprite frames whose feet move between frames or whose sizes differ (`--sheets` writes a frame strip); Skeleton2D clips with feet below or never on the floor, one-frame pops, loops that don't close, held items drifting from the hand. |
| Design brief | `bin/gv.sh brief FILE.md` | Grades each line of a design brief as built, broken (quoting the finding), missing or unchecked, from a tag naming the check that proves it: `- Every door fits <!-- gv: level verify/level.json \| check=door_clearance -->`. Each check runs once. |
| Soak | `bin/gv.sh soak CONFIG` | Runs one scene for minutes, sampling objects, orphan nodes, resources, memory and frame time. Steady orphan climbs fail; other climbs and late hitches are concerns. A run shorter than `min_seconds` is never a pass. |

The co-op smoke also runs through a bad network (latency, jitter, loss), measures each peer's
bandwidth per step against a budget, and has clients leave, join late and rejoin
([examples/coop/smoke_net.json](examples/coop/smoke_net.json)).

Your game's rules (body sizes, budgets, limits, who fixes what) live in JSON configs, one per check,
usually in `verify/`. Every example under [examples/](examples/) is a working config with a tiny neutral
scene that is right in one place and wrong in others; each tool's full key list is at the top of its
`gv_*.gd` file. Starting points per kind of game are in [presets/](presets/) (`gv.sh init PRESET`: `action-3d`, `coop-3d`,
`topdown-3d`, `platformer-2d`, `topdown-2d`). 2D games use the 2D level, TileSet and animation checks plus
every shared one (UI, audio with `range_2d`, assets with `pixel_art`, perf, soak, co-op, health, eyes).

## Use it in your project

1. Install, either way:
   - **Claude Code plugin** (skills, the after-edit hook, the MCP server, `gv.sh` on the PATH):
     `/plugin install game-dev-verify --marketplace vampireal42-cell/game-dev-verify` (the repo is its own
     marketplace; while it is private, clone it and use `/plugin marketplace add /path/to/game-dev-verify`).
     Then in the game: `gv.sh install .` for the addon and `tools/gv.sh`.
   - **Without the plugin:** `bin/gv.sh install /path/to/game` copies the addon to `addons/godot_verify/`,
     the wrapper to `tools/gv.sh` and the skills to `.claude/skills/gv-*`.
2. In the project: `tools/gv.sh import`, then `tools/gv.sh load --skip res://addons`.
3. `tools/gv.sh init action-3d` (or `coop-3d`, `topdown-3d`, `platformer-2d`, `topdown-2d`) writes starting configs into `verify/`; the
   `gv-setup` skill measures the real sizes and asks you the rest. Or call Godot directly:

```
godot --headless --path /path/to/game res://addons/godot_verify/load_check/load_all.tscn -- --skip res://addons
```

`GODOT` sets the console executable, `GV_TIMEOUT` the time limit in seconds (default 600), `GV_WINDOWED=1`
runs with a window (for images). Godot 4.7 or newer (tested on 4.7.2 and 4.8). Scripts are fully
statically typed.

**In the editor:** enable the plugin (Project Settings > Plugins > game-dev-verify). The Verify dock runs
any check, streams its output and lists its findings; clicking one selects its node.

**Automatic checks** (each optional): the plugin's after-edit hook runs the changed-only check after an
agent edits a script or scene and tells it what broke (`GV_HOOK=off` or a `.gv-no-hook` file turns it
off); `tools/gv.sh install-hook` adds a git pre-commit check; [ci/github/game-dev-verify.yml](ci/github/game-dev-verify.yml)
is a GitHub Actions template. Deep audits (level, perf, soak, co-op) stay on demand.

**MCP server:** `claude mcp add game-dev-verify -- python3 /path/to/game-dev-verify/mcp/gv_mcp.py` (the plugin
does this for you). Tools: `gv` (any command above), `eyes_start`, `eyes`, `eyes_screenshot`, `eyes_stop`.
Python 3 standard library only; any MCP client works.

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
| `gv-anim` | After adding or retargeting clips, held items or AnimationTree changes; sends render sheets of the worst frames. |
| `gv-assets` | After importing models, textures or sounds: sizes, budgets, collision, credits and AI disclosure. |
| `gv-ui` | After building or changing a menu, HUD or dialog. |
| `gv-audio` | After adding sounds or changing buses; proves sounds fire on cue. |
| `gv-health` | Before guessing names (PROJECT_MAP.md), after renames, after editing data. |
| `gv-eyes` | To see and drive the running game: confirm a change, reproduce a bug, show the user. |
| `gv-2d` | After changing a 2D level, TileSet or 2D character animation. |
| `gv-brief` | "How far along is it?": tags the brief's lines with checks and grades them. |
| `gv-setup` | First time in a project: installs, picks a preset, measures the real sizes, asks the rest. |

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
bin/gv.sh anim res://examples/anim/anim.json      # a stick figure: a clean walk, and six broken clips
GV_WINDOWED=1 bin/gv.sh anim res://examples/anim/anim.json --sheets --out res://reports/anim.md
bin/gv.sh ui res://examples/ui/ui.json            # a menu with one problem of each kind
bin/gv.sh audio res://examples/audio/audio.json   # a clipping alarm, a whisper, a missing bus
bin/gv.sh assets res://examples/assets/assets.json
bin/gv.sh data res://examples/data/data.json
bin/gv.sh coop res://examples/coop/smoke_net.json # lag, loss, a leaver, a late joiner, a rejoin
bin/gv.sh anim res://examples/fit/fit.json       # a rifle through the chest, an arm through the chest, crossed legs
bin/gv.sh fit res://examples/fit/fit.json        # places the rifle: 0.11 m in the body and 156° off -> clear and forward
bin/gv.sh map --out res://reports/PROJECT_MAP.md
bin/gv.sh level2d res://examples/level2d/platformer.json   # a jump too far, a goal in the floor, a low tunnel
bin/gv.sh level2d res://examples/level2d/topdown.json      # a sealed room, a slit too narrow
bin/gv.sh tiles res://examples/tileset/tiles.json          # one right tile, one wrong tile per check
bin/gv.sh anim2d res://examples/anim2d/anim2d.json --sheets
bin/gv.sh brief res://examples/brief/brief.md   # 5 built, 4 broken, 1 missing, 1 unchecked
python3 tests/mcp/test_mcp.py                     # the MCP server end to end
python3 tests/skills/test_skills.py               # the skills: every command, path, key and skill they name exists
claude plugin eval . --tag integrity --runs 1     # the skills' behaviour with real agents (costs usage; see evals/README.md)
```

## License

MIT. See [LICENSE](LICENSE).
