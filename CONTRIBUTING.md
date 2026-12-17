# Contributing

Thanks for helping. Game-Dev-Verify is checks, not hands: every tool measures something in the game and
says so with a number. A good contribution keeps that true.

## Set up

1. Godot 4.7 or newer (console build on Windows). Point `GODOT` at it if it isn't at the default path.
2. `bin/gv.sh check` from the repo root: import, load everything, every test, the skills, the dashboard
   and the MCP server. It must pass before and after your change. CI runs it on Linux for 4.7.2 and 4.8.

## Adding a check

1. **Start from a bug.** Write down the real failure it catches (an agent did X, nobody saw Y). Add it to
   [docs/LESSONS.md](docs/LESSONS.md) when it taught something.
2. **An example that fails on purpose.** Under `examples/<check>/`: a tiny neutral scene that is right in
   one place and wrong in each way the check knows, and a config. No assets, names or rules from a real
   game. Generated content goes through a script in `tools_dev/`.
3. **The check.** A `GVTool` scene under `addons/game_dev_verify/<check>/` that writes the
   [report format](docs/report-format.md): exit 0/1/2, a `Looked at ...` line, a number in every finding,
   `fixer` set. Looking at nothing is exit 2, never a pass. Keys and limits go in the config, documented at
   the top of the script. Statically typed GDScript, no `@warning_ignore` for typing.
4. **Tests** in `tests/test_<check>.gd` (extends `GVTest`), on the example: the wrong parts are found, the
   right parts aren't.
5. **Wire it in:** a command in `bin/gv.sh`, the dock (`editor/gv_dock.gd`) if it runs headless, the brief
   grader's list (`brief/gv_brief.gd`), a preset entry if most games want it, and a skill: a new
   `skills/gv-<name>/SKILL.md` or a section in an existing one, routed from `gv-verify` and listed in the
   README. `tests/skills/test_skills.py` checks the skill names real commands, keys and paths.

## Skills

Skills are instructions for agents. Every skill that runs a check must say the two rules: never loosen a
limit or edit a config to make a check pass, and a run that looked at nothing is not a pass. Keep them
short and in plain words. Behaviour evals live in [evals/](evals/); run them with
`claude plugin eval . --runs 1` (they use real agents and cost usage).

## Another engine

Unity and Unreal adapters are welcome. Read [docs/engines.md](docs/engines.md): start with a wrapper,
`load`, `test` and the report format, then port one check at a time with its example. The skills, the
dashboard and the brief grader then work unchanged.

## Pull requests

Small and focused, with the check's example output in the description. Say what you couldn't test (a GPU
check run headless, an OS you don't have).
