---
name: gv-coop-smoke
description: Run the godot-verify co-op smoke test (a real host and clients as headless processes on this machine, stepped in sync, checking what every peer sees), write or extend the game's smoke adapter and steps, and read the kept logs when it fails. Use after changing networking, spawning or anything replicated.
---

1. Find the smoke config (usually `verify/smoke.json`) and the adapter it names (extends `GVSmokeAdapter`). `examples/coop/` in the godot-verify repo has a working pair.
2. Run `tools/gv.sh coop verify/smoke.json` (`--clients N` to change the count). It prints one line per step, then PASSED or FAILED. A passing run deletes its logs; a failing one keeps every peer's log and result JSON in the folder it prints.
3. On a failure, read that folder: `host.json` has every step's verdict and each peer's reported state; `<peer>.log` has the engine output. Name the first step that failed and what each peer reported.
4. To test something new, add to the adapter, not to the harness:
   - an action in `smoke_step(action, args)` (spawn, move, open a door, pick something up), using the game's real code paths: real RPCs, real spawners;
   - what each peer sees in `smoke_state()`: plain numbers, strings, lists and dictionaries;
   - a step in the config: `{"name": "...", "do": {"client1": "open_door"}, "wait": 0.5, "expect": [{"on": "all", "key": "door_open", "op": "==", "value": true}]}`.
   `do` keys: `all`, `host`, `clients`, `client1`..`clientN`; `op`: `==` `!=` `>` `>=` `<` `<=` `has` `missing`.
5. Check the case players hit: with 2+ clients, one client acts and the *other client* must see it (that goes through the host's relay).

Rules:
- Engine errors on any peer fail the run. Don't hide them; find where they come from.
- If a step fails only sometimes, rerun it alone 3 times before calling it flaky, and report the counts.
- Keep it short: a few seconds per run. Long play sessions belong in a separate soak test.
