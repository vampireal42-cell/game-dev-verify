<h1 align="center">Game-Dev-Verify</h1>

<p align="center">
<b>Checks that let AI agents see what they broke in your game.</b><br>
Unreal, Unity and Godot. Free and open source.
</p>

<p align="center">
<a href="#get-started">Get started</a> &nbsp;·&nbsp;
<a href="docs/unreal.md">Unreal</a> &nbsp;·&nbsp;
<a href="docs/unity.md">Unity</a> &nbsp;·&nbsp;
<a href="docs/checks.md">Godot</a> &nbsp;·&nbsp;
<a href="docs/skills.md">Skills</a> &nbsp;·&nbsp;
<a href="CHANGELOG.md">Changelog</a>
</p>

<p align="center"><img src="docs/images/hero.svg" width="100%" alt="AI agents can write your game. They can't see it. An agent says a gate is done, a check finds that a 1.00 m wide body is blocked 0.10 m in, and the agent fixes it and passes."></p>

## What it catches

<p align="center">
<img src="docs/images/catch-level.svg" width="49%" alt="Doors nobody fits through: a 1.00 m wide body is blocked at the gate.">
<img src="docs/images/catch-anim.svg" width="49%" alt="Weapons through the body: the sword goes 0.10 m into the spine.">
<img src="docs/images/catch-ui.svg" width="49%" alt="Buttons off the screen: Credits is cut off at 1280x800.">
<img src="docs/images/catch-network.svg" width="49%" alt="Players out of sync: the server painted the box, the client never saw it.">
<img src="docs/images/catch-ai.svg" width="49%" alt="Enemies that cheat: a melee hit landed from 7 metres away with a reach of 1.5.">
<img src="docs/images/catch-travel.svg" width="49%" alt="Progress that disappears: 250 gold became 100 after a level change.">
</p>

These are real findings from the [Unreal example project](unreal/Example). There are 48 checks in all, including
physics, audio, saves, performance, abilities and Blueprint logic.

## Get started

You need Python 3.8 or newer. Close the engine's editor, then install into your project:

```bash
git clone https://github.com/vampireal42-cell/game-dev-verify
game-dev-verify/bin/gv-unreal.sh install path/to/your/project
```

From your project's folder, check that everything loads:

```bash
tools/gv-unreal.sh load
```

Then ask Claude Code to run `/gvx-setup`. It measures your game and sets up the other checks. After that,
`/gvx-verify` runs the right ones whenever something changes.

<details>
<summary><b>Unity, Godot, Windows without Git Bash, and the Claude Code plugin</b></summary>
<br>

| | Command | Skills |
|---|---|---|
| Unreal | `gv-unreal.sh` | `/gvx-setup`, `/gvx-verify` |
| Unity | `gv-unity.sh` | `/gvu-setup`, `/gvu-verify` |
| Godot | `gv.sh` | `/gv-setup`, `/gv-verify` |

**Windows without Git Bash:** use the `.cmd` files, such as `tools\gv-unreal.cmd load`.

**Godot:** set `GODOT` to the console executable, and run `tools/gv.sh import` before the first check.

**Claude Code plugin,** with the skills, an after-edit hook and the MCP server:

```
/plugin marketplace add vampireal42-cell/game-dev-verify
/plugin install game-dev-verify
```

**Other agents:** the commands work from any terminal. On Godot there's also an MCP server that lets an agent look at
and drive the running game: `python3 path/to/game-dev-verify/mcp/gv_mcp.py`.

</details>

## Engines

Unreal is the main focus and gets new checks first.

| | Unreal 5.9 | Unity 6 | Godot 4.7+ |
|---|:-:|:-:|:-:|
| Levels, animation, UI, physics, saves, performance | ✓ | ✓ | ✓ |
| Co-op | ✓ | ✓ | ✓ |
| Gameplay, enemy AI, level travel | ✓ | ✓ | ✓ |
| Server authority, dedicated servers | ✓ | ✓ | ✓ |
| Blueprints and Gameplay Ability System | ✓ | n/a | n/a |
| 2D games | | ✓ | ✓ |

Fights, enemy AI, level travel and multiplayer are judged by the same rules on all three:
[how to set those up](docs/play-checks.md). [Every check on every engine](docs/engines.md)

## Can you trust it?

- **It's tested against known bugs.** Each engine has an example project with bugs planted in it, 302 in total. A missed
  bug or a false alarm fails [our own tests](docs/testing.md).
- **Agents can't talk their way past it.** The skills forbid loosening a limit to pass. A check that looked at nothing,
  or couldn't read a value it needed, never counts as a pass.
- **It has limits.** It can't tell you whether the game is fun or looks good, and it needs your numbers, such as player
  size and jump height. If it gets something wrong, [tell us](https://github.com/vampireal42-cell/game-dev-verify/issues).

<br>

<p align="center"><a href="CONTRIBUTING.md">Contributing</a> &nbsp;·&nbsp; <a href="docs/real-games.md">Tried on real games</a> &nbsp;·&nbsp; <a href="docs/with-ccgs.md">Use with Claude-Code-Game-Studios</a> &nbsp;·&nbsp; <a href="LICENSE">MIT license</a></p>
