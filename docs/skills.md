# Skills for agents

Claude Code skills, in [skills/](../skills/):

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
| `gv-gameplay` | After changing combat, inventory, objectives, scene changes, enemy AI or networking; lost progress; players seeing different things. |
| `gv-systems` | Save/load, physics, input map, export and accessibility: when a player reports a lost save, a bullet through a wall, a dead key or colours they can't tell apart; before a release. |
| `gv-coop-smoke` | After changing networking. |
| `gv-perf` | After adding per-frame work, or when it's slow. |
| `gv-soak` | Before long-session builds. |
| `gv-flaky` | After several scenario runs: flaky or broken? |
| `gv-health` | Before guessing names, after renames, after editing data. |
| `gv-eyes` | To see and drive the running game. |

Every skill gives the agent the same two rules: **never loosen a limit to make a check pass** (that's
the user's call), and **a check that looked at nothing is not a pass**. The skills are tested too:
[tests/skills](../tests/skills/test_skills.py) checks that every command, path, config key and skill they name
exists, and [evals/](../evals/) runs real agents on requests like "the rifle goes through his chest" and "just
make it pass" with `claude plugin eval`.

Also included: an after-edit hook that runs the fast load check when an agent edits a script or scene, a
git pre-commit check, a GitHub Actions template ([ci/github](../ci/github/game-dev-verify.yml)), an MCP server
for any agent ([mcp/](../mcp/gv_mcp.py)), and an editor dock that runs checks and selects the node a finding
points at.

Unity's `gvu-*` and Unreal's `gvx-*` skills: [unity.md](unity.md), [unreal.md](unreal.md).
