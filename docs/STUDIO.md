# Game-Dev-Forge: design (draft)

Status: draft. The owner's decisions of 2026-12-17 are at the end. Nothing here is built yet.

## The idea

Game-Dev-Verify already answers "does the game actually work?" for Godot, Unity and Unreal. The
studio adds the rest of making a game with an AI agent: turning an idea into a plan, building it one
playable step at a time, making the content, polishing, and shipping. It is one free, open package
where every step ends with proof from the engine, not with the agent saying it's done.

It is designed from scratch around that proof. Other AI game-dev setups mostly guide how the agent
behaves; this one is built around checks that run the real engine.

## Principles

1. **Proof over process.** Every stage ends at a gate made of checks that run the engine. The gate
   passes, or the work isn't done. No stage can be closed by a document or a promise.
2. **Always playable.** The game runs from the first hour. Each change keeps it playable, and the
   bot, the random-input monkey and the replays prove it after every feature.
3. **Small and plain.** A handful of roles and commands a beginner can hold in their head. More
   only when a real project needs it.
4. **The person decides.** The agent proposes, the person picks (multiple choice). Limits, the
   game's rules and accepted screenshots are the person's, never loosened by the agent to pass.
5. **Any engine, any agent.** Godot, Unity and Unreal, each with its own commands. Claude Code
   first, but everything is also a command line and an MCP server, so other agents can drive it.
6. **Honest about cost.** The package is free and open source. The AI agent and the engines have
   their own costs and licences, and the docs say so.

## How a game gets made

One loop, with a gate at each stage. The checks named are the ones that exist today.

| Stage | What happens | Gate (must pass) |
|---|---|---|
| 1. Idea | A short interview, then a one-page game brief: the core loop, the player, the feel, the scope of a first playable, the engine | The person approves the brief |
| 2. Project | A new engine project, game-dev-verify installed, a preset picked, configs filled in from `measure` | `load` passes; every config looks at something |
| 3. First playable | The smallest version of the core loop: move, one goal, one way to win or lose | `load`, `test`, `monkey` (no errors in random play), `bot` reaches the goal |
| 4. Feature loop | One feature at a time: a short plan, build, check what changed, play it, commit | The checks for what changed, plus `replay` (old inputs still play the same); no new findings |
| 5. Content | Models, textures, sounds and animations, with a credits row for each (and which AI tool made it, if any) | `assets`, `audio`, `anim`, credits |
| 6. Polish | Menus, readability, accessibility, translations, performance, screenshots kept as baselines | `ui`, `shots`, `perf`, `a11y`, `l10n` (where the engine has them) |
| 7. Release | A real build, long play sessions, CI on every push | `export`, `soak`, `startup`, CI green |

After every stage the agent reports what it checked and what it found ("Looked at 12 scenes...")
and the person chooses what's next.

## Roles

Few roles, each a skill with one job, all sharing one project memory (the brief, the plan, the
reports):

| Role | Job |
|---|---|
| **Designer** | The brief, the feature list, the rules as data (body sizes, budgets, what counts as a goal) |
| **Builder** | Writes the code, scenes and Blueprints for one feature at a time |
| **Checker** | game-dev-verify: picks the checks for what changed and runs them in the engine |
| **Playtester** | Plays the game by itself: bot, monkey, replays, determinism, long sessions |
| **Artist** | Brings in models, textures, sounds and animations to the project's sizes and credits |
| **Producer** | Keeps the plan and the gates, says what's next, writes the progress page |

A person can run any role themself; the agent fills the others.

## What exists and what's missing

**Exists:** the Checker and most of the Playtester, for all three engines (Godot most complete);
setup with presets and `measure`; the MCP server for Godot and the in-editor toolset for Unreal 5.9;
reports, dashboard, CI templates.

**To build:**
- The studio commands and skills: `/new-game` (stages 1 to 3), `/feature` (stage 4), `/content`,
  `/polish`, `/release`, `/status` (where the game stands, what's next).
- Project memory: `studio/brief.md`, `studio/plan.md` (features with their state and gate), and a
  progress page built from the reports.
- Starter projects per engine and genre that pass every gate on day one.
- Unity and Unreal versions of `export`, `perf` and `changed`.
- Instructions other agents read (an `AGENTS.md`), so it isn't Claude-only.

## First milestone

On each of Godot, Unity and Unreal: a person types `/new-game`, answers a few questions, and in one
session gets a small playable game that passes stage 3's gate, with a progress page showing what was
proved. Those runs, recorded, are the demo. The studio's commands are shared; what each stage runs is
the engine's own (`gv`, `gv-unity`, `gv-unreal`).

## What it won't be

- Not a "type a sentence, get a finished game" generator. It makes games step by step with the person.
- Not a hosted service: it runs on the person's machine, with their engine and their AI agent.
- Not tied to one AI company or one engine.

## Decisions (owner, 2026-12-17)

1. **Name: Game-Dev-Forge.** The studio has its own name, with game-dev-verify inside it as the Checker.
   "Game-Dev-Studio" was dropped: about 80 GitHub repositories already use it, several of them AI
   game-studio tools. Game-Dev-Forge had one small, inactive look-alike on GitHub (checked 2026-12-17;
   trademarks, domains and stores not checked).
2. **Order:** build the studio's first milestone before releasing anything.
3. **Our own work:** the studio is designed from scratch, not copied from another project. Ideas from
   elsewhere may inform it, but its text, structure and names are our own. `gv-flaky` and `gv-soak`,
   which were adapted from another project, have been rewritten in our own words.
4. **Engines:** Godot, Unity and Unreal together from the start.
