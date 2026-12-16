---
name: gv-flaky
description: Find tests that pass only sometimes from the game-dev-verify scenario history, and sort out which are real bugs and which are bad tests. Use after several scenario runs, when a test failed and then passed, or before trusting a green run.
---

Adapted from `test-flakiness` in [Claude-Code-Game-Studios](https://github.com/Donchitos/Claude-Code-Game-Studios) (MIT).

1. Run `tools/gv.sh flaky`. It reads the history every `tools/gv.sh scenarios` run appends to (`.godot/gv_history/results.tsv`). Quote its "Looked at" line. With no history the verdict is **NOT ASSESSED**: say so, and never report "no flaky tests".
2. Too few runs? Build some: `tools/gv.sh scenarios --repeat 5 --only <name>` (fewer `--jobs` if other Godot work shares the machine). This is the soak for flakiness.
3. How to read it:
   - **proven flaky**: passed only on the retry, or both passed and failed on the same clean commit;
   - **suspected flaky**: the same, with fewer than 3 runs;
   - **fixed or flaky**: failed, then passed after a commit. Read that commit before deciding; don't call it fixed unless it explains the failure;
   - **failing**: fails in the latest run. That's a broken test or a bug, not flakiness;
   - commits marked `+dirty` had uncommitted changes, so they never count as "the same commit".
4. For each flaky test, read its logs (the scenarios report names the folder) and find the cause:

| Cause | Signs | Fix direction |
|---|---|---|
| Timing | a fixed wait (`for i in 60`, a set number of seconds); fails more with more `--jobs` | wait for the condition, with a time limit |
| Design moved | the rule changed and the test still assumes the old one | read the design, update the test |
| Generated names | numbered node names, positions from a random seed | find by name prefix or group; fix the seed |
| Shared spot | two bodies placed at one point push each other | separate spots |
| Network order | only with host and clients; depends on who arrives first | wait for the peer's signal |
| Real bug | a crash, or a failure a player could cause | treat it as a bug, not a test problem |

5. **Rule out a real bug before changing a test.** Reproduce it at least 3 times on its own (`--only <name> --repeat 3 --jobs 1`) on a quiet machine, and measure what happens. If the cause can't be found, say so.
6. Never delete or loosen a check just to make the run green. If a check must be weakened, say what it no longer catches.

Verdict: **STABLE** (at least 3 runs, nothing flaky), **FLAKY** (list them with pass rates, causes and evidence), **FAILING**, or **NOT ASSESSED**.

Never loosen a limit or edit the config to make a check pass: limits are the user's call. A run that looked at nothing (exit 2) is not a pass.
