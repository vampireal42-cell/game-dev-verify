# Engines

Game-Dev-Verify is Godot-first. It is split so other engines can follow:

| Layer | Where | Engine-specific? |
|---|---|---|
| Skills (what to run, how to read it, the rules) | `skills/` | No: they name `gv.sh` commands and report fields |
| Report format, exit codes, run history | [report-format.md](report-format.md) | No |
| Dashboard | `core/dashboard.py` | No: reads reports only |
| Design-brief tags (`<!-- gv: CHECK ARGS -->`) | `skills/gv-brief` | No: the tag names a `gv.sh` command |
| Skill tests and behaviour evals | `tests/skills`, `evals/` | No |
| MCP server | `mcp/gv_mcp.py` | Partly: runs `gv.sh`; the "eyes" bridge talks to a game-side server |
| The checks themselves | `addons/godot_verify/` | Yes: they look inside the running engine |
| The wrapper | `bin/gv.sh` | Partly: it launches the engine |

## What an engine adapter provides

1. **A wrapper** with the same commands (`load`, `test`, `level`, `anim`, `ui`, `shots`, `replay`, ...), the
   same arguments (`CONFIG`, `--only`, `--out`) and the same exit codes, each run time-boxed.
2. **Reports** in [the format](report-format.md), in `reports/gv/`.
3. **Checks** that measure the same things. Each Godot check's config is JSON with the same keys an
   adapter can reuse: bone names, limits in metres and degrees, and node paths become object paths.

## Unity and Unreal, planned

- **Unity**: C# editor code run with `Unity -batchmode -nographics -executeMethod GameDevVerify.Run`
  (rendering checks without `-nographics`), reading the same JSON configs. Scenes are loaded with
  `EditorSceneManager`; NavMesh, Physics and the Animator give the same measurements as Godot's.
- **Unreal**: editor Python (`UnrealEditor-Cmd -run=pythonscript`) or C++ commandlets, with Automation
  for rendering. NavigationSystem and the skeletal mesh APIs cover the level and animation checks.

Contributions welcome: start with `load`, `test` and the report format, then one check at a time with
an example that fails on purpose, as the Godot checks have.
