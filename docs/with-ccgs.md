# Using game-dev-verify in a Claude-Code-Game-Studios project

[Claude-Code-Game-Studios](https://github.com/Donchitos/Claude-Code-Game-Studios) (CCGS) organises an
AI agent's work into a studio: roles, stories, sprints and phase gates. For Godot, Unity and Unreal it
doesn't run the engine to check the result. game-dev-verify does exactly that, so the two fit together:
CCGS decides what to build and when it counts as done, and game-dev-verify supplies the proof from the
engine. The two projects are independent; this page only shows how to use them side by side.

Checked against CCGS's layout on 2026-12-17. If CCGS has changed since, trust its files over this page.

## 1. Install

Install into the folder that holds the engine project. In a CCGS repository that is the repository's
root: `project.godot` for Godot, `Assets/` for Unity, the `.uproject` for Unreal.

```bash
game-dev-verify/bin/gv.sh install /path/to/ccgs-game          # Godot
game-dev-verify/bin/gv-unity.sh install /path/to/ccgs-game    # Unity (close the editor first)
game-dev-verify/bin/gv-unreal.sh install /path/to/ccgs-game   # Unreal (close the editor first)
```

What it adds: the engine plugin (`addons/game_dev_verify`, `Packages/com.gamedevverify.unity` or
`Plugins/GameDevVerify`), the command in `tools/`, and skills named `gv-*`, `gvu-*` or `gvx-*` in
`.claude/skills/`. It doesn't change CCGS's skills, agents, hooks, `.claude/settings.json` or
`.gitignore`. CCGS's `.gitignore` already leaves out `/reports/`, where game-dev-verify writes its
reports (`reports/gv/`, next to any test framework's own).

Then set up the checks once with the setup skill for your engine: `/gv-setup`, `/gvu-setup` or
`/gvx-setup`. It picks a preset, measures the game and fills in `verify/*.json`.

## 2. Where it plugs in

| CCGS step | Add | Why |
|---|---|---|
| After a story is built | `/gv-verify` (Godot), `/gvu-verify` (Unity), `/gvx-verify` (Unreal) | Runs the checks for what the story changed, in the engine |
| Before a story is closed | A passing run, with its reports kept as evidence | CCGS's story-done step checks that tests and evidence exist but runs nothing itself |
| At a phase gate | game-dev-verify as the project's smoke command | CCGS's gate check runs the project's declared smoke (or build) command |
| On every commit (Godot) | `tools/gv.sh install-hook` | A git pre-commit hook running the quick changed-files check |
| On every push | A CI template from `ci/github/` | The same checks on GitHub |

**Evidence for a story.** CCGS keeps a story's evidence in `production/qa/evidence/<story>/`. Copy in
what the run wrote: the report for each check that ran (`reports/gv/<check>.md`) and, for visual or UI
stories, the screenshots and comparison images from `shots` (`reports/gv/shots/`). Those are real
renders from the engine, compared with the accepted baselines. A run that looked at nothing (exit 2) is
not evidence.

**The gate's smoke command.** Point the smoke command in the project's `project.yaml` at a check that
covers the whole project, for example:

```bash
bash tools/gv.sh load --skip res://addons    # Godot
bash tools/gv-unity.sh load                  # Unity
bash tools/gv-unreal.sh load                 # Unreal
```

`load` opens every scene or map and asset and fails on anything broken. For a fuller gate, chain the
checks your configs cover (`level`, `ui`, `save`, `monkey`, ...). Each exits 0 when it passes, 1 when it
finds a problem and 2 when it couldn't run, and only 0 is a pass.

**Hooks.** CCGS's own hooks are Claude Code hooks in `.claude/settings.json`; game-dev-verify's
`install-hook` adds a git pre-commit hook instead, so the two don't collide. If the repository already
has a pre-commit hook, `install-hook` leaves it alone and writes its own next to it for you to merge.

## 3. Things to know

- An Unreal project with C++ in `Source/` must be built (Development Editor) before the checks can open
  it. A Blueprint-only project needs nothing.
- The Unity and Unreal checks start the engine headless, so the editor must be closed on the project
  while they run. On Unreal 5.9 they can also run inside the open editor through Unreal MCP (see the
  README).
- Never loosen a check's limit or edit its config to get a story or gate through: the limits are the
  team's decision, and that rule holds in both projects' workflows.
