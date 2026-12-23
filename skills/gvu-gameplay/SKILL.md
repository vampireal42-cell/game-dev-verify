---
name: gvu-gameplay
description: Check that a Unity game's rules work while it plays, with game-dev-verify - combat, damage, inventory, interactions and objectives (gv-unity gameplay), progress across scene changes (travel), enemy AI (ai), replication, RPCs, server authority and desync between real peers (multiplayer), and late joins and reconnects on a dedicated server (dedicated). Use after changing any of these, when progress is lost between scenes, when an enemy stands still or attacks from across the room, or when players see different things.
---

Configs go in `verify/`. How to write each one: `docs/play-checks.md` in game-dev-verify, or read a working one (`unity/Example/verify`).

1. Pick the check: `gameplay` (do something, measure what changed), `travel` (progress across scene changes), `ai` (an enemy's state, detection, path, chase, attacks), `multiplayer` (a host and clients, each its own process), `dedicated` (what late joiners and returning players see on a server).
2. Read the game's code for the real functions, properties and controls. Write an adapter (a plain class with `Step` and `State`) when the config needs one. The adapter only calls the game's own functions: a rule written in it tests the adapter, not the game.
3. Take expected values from the design or the user, not from what the game does now. Use `"op": "delta"` for changes, and an `input` step where a player would press a button, so the binding is tested too.
4. Run it: `tools/gv-unity.sh gameplay verify/gameplay.json` (or travel, ai, multiplayer, dedicated). Each failure names the step, the frame, and the value it found against the one it wanted.
5. For multiplayer, run it once more with `"network": {"latency_ms": 60, "jitter_ms": 15, "loss": 0.02}`: timing bugs show there first. A failing run keeps every peer's log in the folder it prints. Mark an RPC meant for one player `"exclusive": true`: everyone else is then watched on every frame. At most 32 clients.
6. `multiplayer` and `dedicated` need Netcode for GameObjects with Unity Transport, and build a player first (rebuilt when the game changed). Close the Unity editor on the project before any of these.

Fix the game, then run the same config again (`tools/gv-unity.sh again`). Never loosen a limit or edit the config to make a check pass: limits are the user's call. A run that looked at nothing (exit 2) is not a pass.
