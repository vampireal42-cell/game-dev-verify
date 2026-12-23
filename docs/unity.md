# Game-Dev-Verify on Unity

Unity 6 has its own command and skills, on the same reports, dashboard, known findings and rules:

```bash
game-dev-verify/bin/gv-unity.sh install /path/to/unity/project   # package, tools/gv-unity.sh, gvu-* skills
cd /path/to/unity/project                                         # close the Unity editor on it first
tools/gv-unity.sh load        # compile errors, missing scripts, deleted references, pink materials, load errors
tools/gv-unity.sh measure     # what setup needs: player size and speeds, markers, rigs, screens, sounds
tools/gv-unity.sh init action-3d                # starting configs in verify/ (or topdown-3d)
tools/gv-unity.sh level verify/level.json       # NavMesh reach to every goal, doors each body fits through
tools/gv-unity.sh physics verify/physics.json   # falling through floors, overlapping at spawn, thin walls
tools/gv-unity.sh ui verify/ui.json             # uGUI screens at several sizes, gamepad navigation, touch
tools/gv-unity.sh input       # Input System actions and Input Manager axes against the code
tools/gv-unity.sh save verify/save.json         # the game's save and load, round trip, value by value
tools/gv-unity.sh shots verify/shots.json       # screenshots against baselines (the same comparison as Godot)
tools/gv-unity.sh assets verify/assets.json     # model scale, pivots, textures, pixel art, credits
tools/gv-unity.sh audio verify/audio.json       # loudness, clipping, 3D sounds heard everywhere, mixer groups
tools/gv-unity.sh monkey verify/monkey.json     # play mode: random presses per seed; exceptions, NaN, falling out
tools/gv-unity.sh replay verify/replay.json     # play mode: recorded inputs again; do things still end the same?
tools/gv-unity.sh bot verify/bot.json           # play mode: walks to each goal with the real controls
tools/gv-unity.sh gameplay verify/gameplay.json # play mode: act, then measure what changed (also travel, ai)
tools/gv-unity.sh multiplayer verify/multiplayer.json  # a host and clients, each a built player (also dedicated)
                                                # ("runs": every level; platformer: "hazards", "movers")
tools/gv-unity.sh anim verify/anim.json         # Animator states that never play, renamed bones, events; each character's clips frame by frame: feet, pops, loops, held items
tools/gv-unity.sh fit verify/anim.json          # where each held item should sit in the hand over every frame; --write puts it in the prefab
tools/gv-unity.sh coop verify/coop.json         # a host and clients, each a built player (Netcode for GameObjects): steps, desync, lag
tools/gv-unity.sh test        # the project's Unity Test Framework tests (--playmode for PlayMode)
tools/gv-unity.sh export      # build list, scenes loaded by name, Resources paths, editor code in the game
tools/gv-unity.sh health      # UnityEvents calling methods that are gone, Find("...") of missing objects, unused files
tools/gv-unity.sh data verify/data.json         # ScriptableObjects against rules, every value side by side
tools/gv-unity.sh handheld    # every UI check at 1280x800, actions with no gamepad button, UI that doesn't scale
tools/gv-unity.sh rpc         # Netcode/Mirror RPCs any client can call without a sender check, BinaryFormatter
tools/gv-unity.sh pieces verify/pieces.json     # kit prefabs: collision vs mesh, z-fighting, who fits through
tools/gv-unity.sh sheet verify/sheet.json       # front, side and top views with bounds, bones and points
tools/gv-unity.sh level2d verify/level2d.json   # 2D: platformer jump chains or top-down paths, doors, spawns in walls
tools/gv-unity.sh tiles verify/tiles.json       # Tile collision against the drawn pixels: invisible walls, gaps
tools/gv-unity.sh anim2d verify/anim2d.json     # 2D clips: feet sinking or floating, pops, loops, sprite frames that jump
tools/gv-unity.sh brief verify/brief.md         # each line of the design brief: built, broken, missing or unchecked
tools/gv-unity.sh changed     # load only what changed since HEAD (or a ref) and what depends on it
tools/gv-unity.sh scenarios --repeat 5          # the tests 5 times, failures retried; then flaky sorts them
tools/gv-unity.sh map         # PROJECT_MAP.md: real class, field, action and scene names for agents
tools/gv-unity.sh all         # load, then every check with a config in verify/, in one editor
```

| Skill | When |
|---|---|
| `gvu-setup` | First time in a Unity project: installs, picks a preset, measures the real sizes, asks the rest. |
| `gvu-playtest` | Unity: random input, a bot that walks to each goal, recorded replays and determinism, in real play mode. |
| `gvu-gameplay` | Unity: combat, inventory, objectives, scene changes, enemy AI and networking, played and measured ([configs](play-checks.md)). |
| `gvu-verify` | After any change to a Unity project: load everything, level reach and doors, physics, UI, input, animation, save and load, screenshots, assets, audio, colours, translations, the tests. |
| `gvu-perf` | Unity: frame time and hitches in play, scene load time and memory, a long soak for objects that pile up. |

Each run starts Unity in batch mode (about 7 to 30 s). For several checks in a row, `tools/gv-unity.sh warm` keeps one
editor open for them (1 to 2 s a check; it quits after 5 idle minutes or on `stop`), and it picks up edits made in
between. `bin/gv-unity.sh demo` runs them all on the example. [unity/Example](../unity/Example) is a small Unity
project with a bug of each kind planted ([docs/engines.md](engines.md)).

**Security programs.** `multiplayer`, `dedicated` and `coop` build a small unsigned game and start several copies that
talk to each other. Some security programs take that for malware: the build says "Access is denied", or a peer stops
answering. Look in the program's history or quarantine for `builds/gv-net` or `builds/gv-coop`, and decide there whether
to allow it.
