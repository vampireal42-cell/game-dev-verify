# Gameplay, travel, enemy AI and networking checks (Godot and Unity)

Five checks play the game and measure what happened. They judge by the same rules on every engine. Unreal's settings
differ a little: see [unreal.md](unreal.md#gameplay-scenarios). Working configs, each with planted bugs:
[examples/](../examples/) (`gameplay`, `travel`, `ai`, `multiplayer`) and [unity/Example/verify/](../unity/Example/verify/).

    gv gameplay verify/gameplay.json            gv-unity gameplay verify/gameplay.json

## Naming things

A key is `Thing:member`. A key without a colon comes from your adapter's state.

| | Godot | Unity |
|---|---|---|
| A thing | node path from the scene's root, `/root/Autoload`, or a node's name | object path, or name |
| A member | a property: `Guard:health` | a field or property: `Guard:health`, or `Guard:Health.current` to name the component. A NetworkVariable reads as its value |
| `scene` | `res://town.tscn` | `Assets/Scenes/Town.unity` |
| `input` | an input action: `ui_accept` | a control: `<Keyboard>/e`, so your bindings are tested too |
| `player` | a node path, or `group:player` | an object path, or `tag:Player` |
| `player_type` | the player's scene file | the player's prefab name |

**The adapter** is a small script of yours that names the game's own functions for the config. It should hold no rules
of its own, or you test the adapter and not the game. It's optional, except for `multiplayer` actions and `dedicated`.

- Godot: a script that extends `GVPlayAdapter`, with `step(scene, action, args)` and `state(scene)`; for `ai` also
  `setup(scene, args)` and `tick`. `"adapter": "res://verify/adapter.gd"`.
- Unity: any class with `void Step(string action, Dictionary<string, object> args)` and
  `Dictionary<string, object> State()`; for `ai` also `Setup(args)` and `Tick(int frame)`. `"adapter": "MyAdapter"`.

A value that can't be read never passes, not even for `!=` or a change of 0. NaN and infinity count as unreadable.

A config that can't be played (a typo, a wrong type, a scene that isn't there) starts nothing: the report has one
`CHECK_config` finding that says what's wrong, and the exit code is 2, not run.

## gameplay

Ordered steps in one or more `runs`. A step does one thing (`do` an adapter action with `args`, `call` a function, or press an
`input`), waits `wait_frames`, then checks each `expect`. `kind` is `combat`, `damage`, `inventory`, `interaction` or
`objective`. `op` is `==` (the default), `!=`, `>`, `>=`, `<`, `<=`, `has`, or `delta`: how much it changed in this step.

```json
{"scene": "...", "adapter": "...", "steps": [
  {"name": "burst", "kind": "combat", "do": "fire", "args": {"shots": 2},
   "expect": [{"key": "ammo", "op": "delta", "value": -2}]}]}
```

## travel

Sets progress (`change`), then follows scene changes. Each step goes `to` a scene, by the game's own `call` or by loading it.
On arrival it checks the player, the values it must `expect`, and those it must `preserve`, for `stable_frames` in a row.

```json
{"scene": "TOWN", "player": "...", "change": {"/root/Progress:gold": 250}, "steps": [
  {"name": "leave town", "to": "CAVE", "call": "Town:leave", "preserve": ["/root/Progress:gold"]}]}
```

## ai

Watches an `enemy` and a `target` every frame. A run has any of these `checks`; `args` go to the adapter's setup.
Frame 0 is the scene after setup, before the game runs: damage and distance are measured from it. State and detection
are judged from frame 1.

- `state`: `key` has `value` from `from_frame` to the end.
- `detection`: `key` becomes set (or equals `value`); `"expected": false` when it must not.
- `pathfinding`: `true` for a complete path, `false` for no way through.
- `chase`: the enemy itself covers `min_progress_m` and gets `within_m`. A player walking up to it doesn't count.
- `attack`: `health` drops by `min_damage`, from no farther than `max_range_m`; `"expected": false` when it must not.

"It never happened" takes a reading on every frame. If the health, the detection key or a position is missing even once,
the check fails and names the key and the frame. For detection, `null` is a reading (it sees nobody); a missing key isn't.

## multiplayer

A host and `clients` on this PC, each its own process. `do` names one peer and its adapter action.

| `kind` | passes when |
|---|---|
| `replication` | the host changed `key` and every peer has `value` |
| `rpc` | one side acted and `on` has the new `value`; `"exclusive": true`: nobody else changed, not even for one frame |
| `authority` | only the server decides about `actor`, and a client's attempt (`do`) changes `key` nowhere |
| `player_sync` | every peer sees every player, with the right owner, name, kind and position |
| `desync` | every peer has the same `key` as the host |

`replication`, `rpc` and `desync` are judged in the last `stable_frames` (5) of `frames` (90), so slow delivery is fine.
What must never happen is judged on every frame: an `authority` change, or an `exclusive` RPC reaching someone else. A
check sees only what `key` shows. An RPC that reaches the wrong player and changes nothing readable goes unnoticed, so
have the adapter's `state` count calls if that matters.

At most 32 clients at once, late joiners included: each is a whole copy of the game.

`"network": {"latency_ms": 60, "jitter_ms": 15, "loss": 0.02}` puts a bad connection between them. Godot needs
`players` (such as `group:players`) and `player_owner`, the property with the owner's peer ID. Unity uses the
NetworkManager's player objects; `player_name` names a member of the player (`Player.displayName`).

Unity needs Netcode for GameObjects with Unity Transport. It builds a player with the config's `scene` (and any more `scenes`)
into `builds/gv-net/`, and builds again only when something it was made from changed: the contents of Assets, Packages,
local packages and ProjectSettings, the scenes and their order, the Unity version, the platform, or the built files
themselves. `--build` forces it. Keep generated files out of Assets, or every run builds.

## dedicated

A server with no player of its own. In a `late_join` step the server does something, then a new client joins; in
`reconnect` a `client` leaves, the server moves on, and the client comes back as a fresh process. Either must see what
`expect` says, though it wasn't there when it happened.
