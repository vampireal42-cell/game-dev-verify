# The checks (Godot)

Every check, with the command that runs it. Unity's and Unreal's commands: [unity.md](unity.md), [unreal.md](unreal.md).
What a report looks like: [report-format.md](report-format.md). Configs for gameplay, travel, ai, multiplayer and
dedicated: [play-checks.md](play-checks.md).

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
| Gameplay | `gv.sh gameplay CONFIG` | Combat, damage, inventory, interaction, objectives: do something, then measure what changed. |
| Travel | `gv.sh travel CONFIG` | Scene changes: the right scene and player, and progress that must survive. |
| Enemy AI | `gv.sh ai CONFIG` | An enemy's state, detection, path, chase and attacks, frame by frame. |
| Multiplayer | `gv.sh multiplayer CONFIG` | A host and clients: replication, RPCs, server authority, player sync, desync. |
| Dedicated server | `gv.sh dedicated CONFIG` | What late joiners and returning players see. |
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
in `verify/`. Each folder in [examples/](../examples/) is a working config with a small neutral scene that is
right in one place and wrong in the others. Presets per kind of game: `gv.sh init action-3d` (also
`coop-3d`, `topdown-3d`, `platformer-2d`, `topdown-2d`).
