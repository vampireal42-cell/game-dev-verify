# Game-Dev-Verify: plan (was godot-verify)

Working title. Name options are at the end, under "Open decisions".

## The idea in one paragraph

AI agents can now edit and run Godot projects through a dozen MCP servers. What they can't do well is
**tell whether the result is good**. "The scene loads" is not "the door is wide enough", "the piece
doesn't flicker", "the level has a second way out" or "co-op still works". This repo is a set of
**checks** an agent (or a person) runs headlessly and gets a plain verdict from: pass/fail, a grade,
the exact place that failed, and who should fix it. The game's own rules (body sizes, which pieces are
doors, how much open ground is too much) live in **data files**, not in the code, so the same checks
work for any Godot 4 game.

All of it comes from about two months of building a 3D game with agents, where every
check below was written because something slipped through without it. None of that game's content
is in this repo.

## Principles

1. **A check answers a question with numbers.** "Gap of 14 m without cover at (3, -8), limit 12" beats
   "looks exposed". Every finding has a place, a measured value and the limit.
2. **Game rules are data.** Bodies, door rules, grade thresholds and who fixes what come from a JSON
   config. The code knows geometry, physics and navmeshes, not your game.
3. **Measure the real thing.** Checks use the real meshes, real collision shapes and a real
   `CharacterBody3D` / navmesh. They never trust constants or origins (see LESSONS.md).
4. **Say what was looked at.** A check that found nothing to check says so ("0 pieces matched") and
   is not reported as a pass.
5. **Cheap first, then deep.** A fast "only what changed" check runs on every edit; the deep audits run
   at the end of a phase.
6. **Headless and time-boxed.** Every tool runs with `--headless`, exits 0/1, writes a report file and
   finishes in seconds to a few minutes. Nothing runs silently for long.
7. **Static typing, Godot 4 only.** Every script is fully typed GDScript and runs on 4.7 and 4.8.
8. **Grades with a fixer.** Results can roll up into A/B/C grades, and each finding names who fixes it
   (for example: the generator, the artist, the level layout). Agents can then route work without guessing.

## What goes in

Status: **P1** = this first pass (ported, tested), **P2/P3** = later phases, in order.

| # | Tool | What it answers | Phase |
|---|------|-----------------|-------|
| 1 | **Load-everything check** | Does every script, scene and resource in the project load and instance with no engine errors? | P1 ✅ |
| 2 | **Changed-only check** | Same, but only for files changed since a git ref plus everything that uses them. Seconds instead of minutes. | P1 ✅ |
| 3 | **Unit-test runner** | A tiny dependency-free runner (`test_*.gd`, `test_*` methods, `await` allowed). GUT and GdUnit4 are better for big suites; this one exists so the tools test themselves with zero setup. | P1 ✅ |
| 4 | **Piece check** | For modular kit pieces: correct structure, collision covers the mesh, no z-fighting (inside a piece and against its neighbour in a run), which bodies fit through a doorway, walls really block, walkable tops have no holes or steep spots, a real character can climb the stairs. | P1 ✅ |
| 5 | **Level audit core** | Bakes a navmesh **per area** and checks: markers reachable, door clearance for each body, longest stretch of route with no cover, a goal with only one way out. A/B/C grade per area and a "who fixes" per finding. | P1 ✅ |
| 6 | Piece grade sheet | Roll piece-check results into A/B/C per piece with a numbered checklist, like the level grades. | P2 |
| 7 | Level audit, more checks | Done: sightlines (open vs tight areas), collision vs looks (invisible walls, ghost meshes), cost budgets (tris, meshes, lights, shadow lights, shapes), z-fighting between pieces, floating, doubled and off-grid pieces. Still to do: light leaks through walls, navmesh snags for a thinner body, camera room. | P2 ✅ (most) |
| 8 | Grades page generator | JSON findings → a markdown/HTML table per area, sorted by fixer. | P2 |
| 9 | Rule-based placer | Fill an area from a plain layout (rects + doors + kinds) with kit pieces by rules in data, then run the audit on the result. Generator + checker in one loop. | P3 |
| 10 | **Headless co-op smoke test** | Host + N clients as separate headless processes on one machine (real ENet, random port per run). The host drives steps in sync (no fixed sleeps); every peer reports its state and the host checks expectations, so "client 2 sees client 1 move" is one line of config. A game plugs in with a small adapter (`smoke_step`, `smoke_state`). Engine errors on any peer fail the run; failing runs keep every peer's log. | P2 ✅ |
| 11 | Scenario runner | Done: scenario scenes as their own headless processes, N at a time, a time limit each, one retry on its own (pass then = pass-on-retry, never pass), every result appended to a history file with the commit (`+dirty` with uncommitted changes). | P2 ✅ |
| 12 | Soak and flakiness | Done: `scenarios --repeat N` builds history; `flaky` classifies proven / suspected / fixed-or-flaky / failing / stable, NOT ASSESSED without history. `soak` runs one scene for minutes and reads orphan, object and memory trends and late hitches; a short run is never a pass. Skills `gv-flaky`, `gv-soak` (adapted from Claude-Code-Game-Studios, MIT). | P2 ✅ |
| 13 | Perf probes | Done: baseline frame, what switching each group/class off (or setting a property) saves as a median over alternating rounds, every per-frame script ranked by what pausing it saves, hitches on a camera tour through markers, object/node/memory growth, a frame budget. Counts other Godot processes, since they skew timings. | P2 ✅ |
| 14 | Agent skills | Done: `gv-verify` (pick checks by what changed), `gv-piece-check`, `gv-level-audit`, `gv-coop-smoke`, `gv-setup`, installed with `bin/gv.sh install`. Also `gv-perf`. Also `gv-flaky` and `gv-soak`, adapted from Claude-Code-Game-Studios (MIT, attribution kept). | P2 ✅ |
| 15 | Pre-commit check | Blocks untyped `var`, missing return types, Godot 3 syntax, `@warning_ignore` on typing, conflict markers, committed secrets. Looks only at added lines. | P2 |
| 16 | Credits audit (Steam AI disclosure) | Every asset file on disk has a row in `CREDITS.md` saying where it came from (made by hand, licensed, AI-generated with which tool), so the Steam "AI content" form can be filled honestly. | P2 |
| 17 | Template project | A new Godot 4.7 project with the addon, a `CLAUDE.md`, the skills, hooks and a CI workflow already wired. | P3 |
| 18 | Editor live-edit bridge | An editor plugin that lets an agent move/inspect nodes in the open editor and rerun a check on the spot. | Later |
| 19 | Runtime inspector | In a running game: dump the tree, positions, physics state and recent errors to JSON on request, so an agent can check a live play session. | Later |

### How each one is generalised

- **Load-everything + changed-only.** The game's version had a hard-coded skip list. Now: `--root`,
  `--skip` (repeatable), `.gdignore` honoured, and a `--changed <git ref>` mode. Changed-only uses
  `ResourceLoader.get_dependencies` (reads the files, loads nothing) to find every scene/resource that
  uses a changed file. It also finds every script that names a changed script's `class_name`, because
  script-to-script use doesn't show up as a dependency.
- **Piece check.** The game's version had large `const` tables of piece names, body sizes and paths.
  Now one JSON config: `bodies` (name → radius, height), `must_fit` (the body that must get through
  doors), and `rules` keyed by piece name **or glob** (`"*door*"`). A rule can list `passes`
  (from/to points a body walks through), `blocks` (points either side that must stay apart), `top` (a
  rect + height band that must be solid walkable ground), `climb` (a real character walks from A to B,
  with extra ground boxes), `run` (spacing for butting copies together for the z-fight test). Collision
  works for any shape type (the old one assumed one concave shape named "Shape"). Mesh reading works for
  any `Mesh`, including primitives.
- **Level audit.** The game's version read its own layout format, its own marker names and its own
  tier rules. Now: `areas` are rects in the config (or `Area_*` marker boxes in the scene), markers are
  found by name prefix from the config (`"door": "Door_"`), each check has its parameters in the
  config, and grade rules (`soft` checks, warns per fail, max soft fails for B) and `fixers` are data.
- **Co-op smoke (done).** The game's version knew its own menu and RPCs, and used fixed sleeps between
  launching host and clients. The general one: the orchestrator starts the host, starts clients once the
  host writes a ready file, and the host steps everyone through the config's steps with RPC barriers.
  The game writes a `GVSmokeAdapter` (`smoke_step(action, args)`, `smoke_state() -> Dictionary`).
  Expectations are data: `{"on": "clients", "key": "others_min_x", "op": ">=", "value": 4.9}`. The host
  closes the connection itself at the end, because clients leaving at once made ENet's relay log errors.
- **Perf probes (done).** The game's versions loaded its own level and night. The general one takes any
  scene and a config: toggles by group, class (engine or class_name) or node name, per-script costs found
  automatically, a tour along `Tour_*` markers. It switches off the engine's sleep between frames while
  measuring; headless Godot otherwise sleeps about 6.9 ms a frame, hiding every smaller cost.
- **Skills (P2).** Rewritten so they call these tools and don't mention any one game. Adapted ones keep
  "Adapted from … (MIT)".

## Folder layout

```
game-dev-verify/
  project.godot              the tools' own test project (Godot 4.7, Jolt)
  addons/game_dev_verify/       the drop-in addon: copy this folder into any project
    core/                    findings, reports, grades, config and arg reading, body probes
    load_check/              load_all.tscn, run_tests.tscn
    piece_check/             piece_check.tscn and its library
    level_audit/             level_audit.tscn and its library
  bin/gv.sh                  one wrapper: import, load, changed, test, pieces, level, coop, install
  skills/                    Claude Code skills (gv-*), copied into a project by bin/gv.sh install
  addons/game_dev_verify/scenarios, soak, perf, coop_smoke   the runtime tools
  examples/                  tiny neutral sample pieces and a sample level + configs
  tests/                     the tools' own tests (test_*.gd), and fixtures
  docs/                      PLAN.md, LESSONS.md, one page per tool (later)
  LICENSE                    MIT
```

Tools run as **scenes** (not `--script`), so a user's autoloads are registered like in their game.

## Gap check: what already exists

Searched GitHub, the Godot Asset Library, npm and MCP directories (December 2026).

| Existing | What it does | Overlap |
|----------|--------------|---------|
| [Coding-Solo/godot-mcp](https://docsearch.algolia.com/mcp/docs/repo/coding-solo/godot-mcp), [hi-godot/godot-ai](https://docsearch.algolia.com/mcp/docs/repo/hi-godot/godot-ai), [Godot MCP Runtime](https://mcpservers.org/servers/erodenn/godot-mcp-runtime), [Beckett](https://forum.godotengine.org/t/beckett-zero-sidecar-mcp-server-for-godot-4-2-the-ai-sees-and-optionally-playtests-your-game/141177), Godot MCP Enhanced, godotwright, gdharness | Hands for agents: create scenes/nodes, run the project, screenshots, input. | None on checks. These are where our tools would be *called from*. |
| [Godot Agent Loop](https://cdn.jsdelivr.net/gh/beremaran/godot-agent-loop@main/README.md) (MIT) | MCP with `run_project_tests` (native/GUT/GdUnit4) and `verify_project` ("bounded runtime evidence"), export checks. | Closest in spirit. It runs *your* tests and checks the project boots. It has no level, piece, navmesh or co-op checks. |
| [Godot Doctor](https://www.godotengine.org/asset-library/asset/4374) (MIT) | Declarative validation rules on nodes/resources, editor dock and CLI. | Good for "this export is set". Not geometry, physics or navmesh. We could later emit findings in a format it reads. |
| godot-project-doctor (PyPI) | Static analysis: circular deps, missing main scene. | Small overlap with the load check. |
| [GUT](https://github.com/bitwes/Gut), [GdUnit4](https://github.com/MikeSchulze/gdUnit4) | Full unit-test frameworks with CI actions. | Overlaps our tiny test runner only. We don't compete: our runner exists for zero-setup self-tests. |
| Godot's `--headless --quit-after N` | Catches boot errors. | Our load check is the thorough version (every file, not just the main scene). |
| Blender add-ons (Meshproof, Fits, Game Export Checker; commercial) | Mesh checks before export, some claim z-fighting. | Different side of the pipeline. None runs inside Godot against the imported scene, collision included. |
| Research: [navmesh validation by voxel analysis](https://arxiv.org/pdf/2605.21397) | Offline navmesh-vs-geometry consistency. | Academic, not a Godot tool. |
| Agent skill packs (Claude-Code-Game-Studios, gd-agentic-skills, godot-skills) | Prompts/workflows for game dev with agents. | Workflow only. They don't ship the measuring tools. |

**What's genuinely new here** (no existing Godot tool found doing it):

1. **Z-fighting detection inside Godot** on the imported meshes: coplanar same-facing overlap, hidden
   faces buried in solids ignored, and a piece tested against a copy of itself butted on in a run.
2. **Body-fit checks for modular pieces**: which body sizes get through a doorway, whether a wall
   really blocks, whether stairs are climbable by a real `CharacterBody3D`.
3. **Per-area navmesh level audit with gameplay rules as data**: cover gaps along routes, "one way out"
   by cutting the best route and re-baking, door clearance per body, with A/B/C grades and a
   "who fixes" on every finding.
4. **Changed-only load check** driven by git plus reverse dependencies (including `class_name` use).
5. **Headless co-op smoke harness** with real peers on one machine (P2). Search found only advice to
   mock networking.
6. **Everything framed for agents**: one exit code, one report file, numbers in every finding, "what was
   looked at" always printed.

Honest limits: none of this replaces playtesting or a person looking at renders. "Looks right" and
"feels fun" stay human calls; the tools only remove the measurable mistakes first.

**Name clash found:** a skill called `godot-verify` already exists on skills.sh (chen19007/my_skills).
Another reason to choose a different public name.

## Phases

- **P1 (this pass):** plan, lessons, test project, ported tools 1–5 with passing headless tests on
  4.7.2 and 4.8.
- **P2:** co-op smoke harness (done), perf probes (done), scenarios, flakiness and soak (done), level audit extra checks (done, except light leaks, snags and camera room), skills (done for the existing tools), piece grades, grades page, co-op smoke harness, scenario runner +
  flakiness, perf probes, pre-commit check, credits audit, skills.
- **P3:** rule-based placer, template project, docs site, CI workflow (GitHub Actions with a Godot
  image) once the owner decides to publish.
- **Later:** editor live-edit bridge, runtime inspector, maybe an MCP wrapper so MCP-only agents can
  call the checks.

## Open decisions (for the owner)

1. **Name.** Options: `godot-verify` (plain, clashes with a skill name), `godot-checkup`, `plumbline`
   (a builder's tool for "is it true"), `levelproof`, `gdcheck`, `proofkit`, `godot-inspector-general`.
2. **License.** MIT, chosen by the owner (LICENSE in the repo). Adapted skills keep their own MIT
   attribution.
3. **Next tools.** Suggested order: co-op smoke harness → level audit extra checks → skills →
   perf probes → credits audit → placer.
4. **Config format.** JSON now (agents and Python read it easily). Godot `.tres` resources would give
   an inspector UI. Could support both later.

## Roadmap after P2: a harness, not only tests (owner's answers, 2026-12-16)

The owner wants every area covered: animation, look and style, asset import, UI, audio, gameplay
data, netcode and code health. They also want "eyes on a running game", a live editor bridge and
a project map for agents. 3D first, built so a 2D version can follow. Checks must stay general:
they work on any Skeleton3D, AnimationPlayer or AnimationTree, whatever made the clips (Mixamo,
Meshy, Blender, code). Visual results are judged with **measured render sheets**: dead-on views with
real bounds and contact points on them, then the owner decides. Setup is **presets plus interview**.

Order:
1. **Animation checks**
   - Held items fit on every frame (grip in the palm, nothing through the body or floor).
   - Feet: contact, sinking, floating, sliding, and footstep events landing on touchdown.
   - Loops end where they start, blends don't snap, and every AnimationTree state is reachable.
   - Rigs and retargets match a bone profile, rest pose, scale and facing.
   - Code-driven animation is sampled at runtime; clips are sampled by seeking.
   - The worst frame goes on a render sheet. The render sheet tool is then reused by import and UI.
2. **Project map + Claude Code plugin + auto gates.** The map lists scenes, classes, autoload APIs,
   signals and ownership. The plugin bundles the skills, hooks and commands.
3. **Asset import audit**
   - Scale, axis and pivot.
   - Budgets per asset type.
   - Collision present and simple.
   - A credits row per file, including the AI tool used, which feeds store AI-content forms.
4. **Eyes on a running game**, shipped as an MCP server: screenshots from any camera, recorded input
   and replay, and live state dumps.
5. **UI**
   - Layout at 16:9, 16:10, 21:9 and handheld sizes.
   - Text size and contrast.
   - Gamepad and keyboard focus paths.
   - Pseudo-localisation with strings 30-40% longer.
6. **Audio**
   - Loudness (LUFS) and peaks per category.
   - Missing and unused files.
   - Buses and 3D range.
   - Expected sounds actually play on cue in a running scene.
7. **Netcode**
   - Audit any_peer RPCs for sender checks.
   - Bandwidth per peer.
   - Lag, jitter and loss through a UDP relay in the smoke orchestrator.
   - Drops and late joins.
8. **Gameplay data and code health:** data values against declared ranges, broken signal connections,
   autoload API callers, dead files, and ownership boundaries.
9. **Live editor bridge:** an EditorPlugin dock that lists findings; clicking one selects and frames
   the node. Then the same checks run from the dock. After that, a GitHub Action and 2D.

How it's called (recommended, owner unsure):
- The addon and CLI stay the core; everything else wraps them.
- Next comes a Claude Code plugin, which is cheap because the skills exist.
- Then a GitHub Action.
- An MCP server ships with "eyes on a running game", where live calls matter most.

When checks run unasked (recommended, owner unsure):
- After an agent's edits, a hook runs the changed-only load check. It takes seconds and is time-boxed.
- Before a commit, the same plus typing rules. It can be skipped.
- On push, CI runs the full check and tests.
- Deep audits (level, perf, soak, co-op) only run on request, because they load the machine and
  other Godot jobs may share it.

Editor (recommended): headless first, so everything works for agents in parallel worktrees and in
CI. The editor bridge comes later, to *show* findings while the owner watches, not to run them.

## P3 build plan (owner: "make a full plan and implement everything in one go", 2026-12-16)

Every tool follows the same shape: a static, testable class, plus a CLI scene built on `GVTool`, which
handles config, report files and exit codes (0 pass, 1 fail, 2 could not run or nothing checked). Each
tool has tests and a tiny neutral example, and gets a skill.

| # | Tool | Command | What it measures |
|---|---|---|---|
| 20 | Animation check ✅ | `anim CONFIG` | Per clip, sampled every frame: **held items** (grip-to-hand gap, item points inside body capsules, item under the floor); **feet** (sinking, a clip that floats, planted-foot sliding against the clip's speed, footstep events away from touchdowns); **loops** (end pose vs start pose); **pops** (a bone turning more than N° in one frame); **AnimationTree** (states unreachable from Start, dead ends, zero-time cross-fades); **rig** (required bones, height, facing, scale). |
| 21 | Render sheet ✅ | `sheet CONFIG` (windowed) | Dead-on front, side and top orthographic views of a scene or a clip's worst frame, with its bounds, size and marked points drawn on them, saved as a PNG. Headless runs write the numbers and say "not rendered". |
| 22 | Project map ✅ | `map` | Every script (class, base, signals, public functions, exports), scene (root, script, instanced scenes, connections) and autoload, written as markdown and JSON for agents to read before guessing names. |
| 23 | Code health ✅ | `health [CONFIG]` | Scene signal connections to missing methods, calls to autoload members that don't exist, unreferenced files, and files changed outside an owner's folders (`owners` + `--changed REF --owner NAME`). |
| 24 | Data check ✅ | `data CONFIG` | Resource files matched by class or glob: required fields, numeric ranges, existing paths, unique ids, plus a balance table of every value side by side. |
| 25 | Asset audit ✅ | `assets CONFIG` | Models: size range per type, pivot at the base, upright, negative or unapplied scale, triangles, materials, collision present and simple. Textures: size, power of two, mipmaps for 3D. Every asset has a credits row that names any AI tool used, plus an AI-disclosure summary. |
| 26 | UI check ✅ | `ui CONFIG` | Each screen laid out at several sizes (stretch-aware): controls off-screen, text cut off, content overlapping, font px below a minimum, contrast below a ratio, gamepad focus graph (unreachable controls, dead ends), and the same layout checks again with every string 40% longer. |
| 27 | Audio audit ✅ | `audio CONFIG` | Loudness (BS.1770 LUFS, approximate) and peak per category. Sounds referenced but missing, and unused ones. Players on unknown or wrong buses. 3D sounds with no max distance or an audible range out of bounds. Plus a runtime spy that records every sound start, for "fired on cue" checks in scenarios. |
| 28 | Netcode ✅ | `rpc` + co-op smoke options | Static audit: any_peer RPCs that never check the sender, and object decoding turned on. Co-op smoke additions: bytes per second per peer per step against a budget; lag, jitter and loss through a UDP relay; a client that drops and one that joins late. |
| 29 | Eyes ✅ | `eyes --scene S` + MCP | Runs the game with a localhost-only, token-protected bridge: tree, get, set, call, input (actions, keys, mouse), record and replay input, state snapshots (animation states, velocities), and screenshots from any camera (windowed). The MCP server (`mcp/gv_mcp.py`, Python stdlib only) exposes the bridge and every gv command as tools. |
| 30 | Editor dock ✅ | addon plugin | Runs checks from the editor and lists findings from any report. Clicking a finding with a node selects it; one with a place shows its coordinates. |
| 31 | Plugin, gates, CI, presets ✅ | `init PRESET`, `install-hook` | A Claude Code plugin (skills plus a time-boxed after-edit hook), a pre-commit hook, a GitHub Actions template, and presets per kind of 3D game that `gv-setup` starts from before interviewing. |

Status: all of #20-31 are built, tested on Godot 4.7.2 and 4.8, and documented (README, a skill each).
2D (done after #20-31): `level2d` (platformer jump graph or top-down navmesh, doors, stuck spawns,
budgets), `tiles` (TileSet collision vs drawn pixels), `anim2d` (sprite frames and Skeleton2D clips,
frame strips), and 2D in the shared tools (pixel-art import rules, AudioStreamPlayer2D range, eyes on
Node2D and Camera2D), with presets `platformer-2d` and `topdown-2d` and the `gv-2d` skill. Not covered
in 2D: AnimationTree state checks for 2D-only trees beyond what `anim` reads, a rendered sheet of
Skeleton2D poses (frame strips cover sprite frames), and obstacles in a jump's arc: the jump graph
compares platform tops by height and gap only, so a ceiling or wall between two platforms is not seen
(door_clearance and eyes cover those spots).

After 2D: limb clipping (capsules along bones, overlap beyond the rest pose, per bone pair) and the grip
fit (`fit`): a search over the held item's place in the hand against sampled poses, checked again with
the real held checks, with two-handed support, aim and roll. The answer is only as good as the bone
radii and the item's markers; fingers aren't modelled (a hand is its bone, not a closed grip), and a
clip whose arms can't reach a two-handed hold is reported, not re-animated.

Not in this pass: LOD counting (not exposed to scripts), and design-doc contradiction checks, which stay a
human or skill job.

## Briefs and skill tests (done)

- `gv.sh brief FILE.md`: grades a design brief's tagged lines built / broken / missing / unchecked from the checks; skill `gv-brief`.
- `tests/skills/test_skills.py` (in `gv.sh check`): the skills' text against the repo. It found 7 skills with no "don't loosen limits" rule on its first run.
- `evals/`: 5 behaviour cases (routing, integrity) for `claude plugin eval`; not run in CI (they cost usage).

## Public release (Game-Dev-Verify)

Decided 2026-12-16: renamed to Game-Dev-Verify; Godot first with an engine-neutral core
([engines.md](engines.md), [report-format.md](report-format.md)); for developers using AI agents.
Done before launch: input replay (`replay`), screenshot regression (`shots`), the dashboard
(`dashboard`, `core/dashboard.py`, run history), skill `gv-regression`, README in the style of
Claude-Code-Game-Studios. Next: Unity and Unreal adapters, one check at a time.
