---
name: gv-flaky
description: Find tests that pass only sometimes from the game-dev-verify scenario history, and sort out which are real bugs and which are bad tests. Use after several scenario runs, when a test failed and then passed, or before trusting a green run.
---

A test that passes only sometimes is worse than one that always fails: people learn to rerun it, and then
it hides a real bug. This skill finds them from history and works out why each one wobbles.

**1. Look at the history.** `tools/gv.sh flaky` reads every result `tools/gv.sh scenarios` has
recorded (`.godot/gv_history/results.tsv`) and sorts each test into one group. Quote its "Looked at"
line. If there is no history, the answer is **NOT ASSESSED**, never "nothing is flaky".

| Group | What the history shows | What it means |
|---|---|---|
| proven flaky | passed only on its retry, or passed and failed on the same clean commit | the same code gives two answers |
| suspected flaky | the same, but from fewer than 3 runs | likely, not yet shown |
| fixed or flaky | failed, then passed after a commit | read that commit: did it fix the cause, or did the test just get lucky? |
| failing | fails in the newest run | a broken test or a bug; not flakiness |

A commit marked `+dirty` had uncommitted changes, so two runs on it don't count as "the same code".

**2. Not enough runs? Make some.** `tools/gv.sh scenarios --repeat 5 --only <name>` runs one test five
times. Use fewer `--jobs` if other Godot work is running on the machine, since load changes timing.

**3. Find out why, one test at a time.** Open the logs the scenarios report points to and ask:
- Does it wait a fixed time (a frame count, a number of seconds) for something that takes a varying
  time? It fails more when the machine is busy. Wait for the thing itself, with a time limit.
- Does it depend on something random or generated: a seed, numbered node names, spawn order? Fix the
  seed, or find nodes by name prefix or group.
- Do two things start in the same spot, or depend on which one is processed first? Give each its own
  place, or wait for the one it needs.
- With several players or peers: does it depend on who connects first? Wait for that peer's signal.
- Has the game's rule changed while the test still expects the old one? Read the current design,
  then update the test.
- Or is the game itself wrong sometimes? Then it's a bug, and the test did its job.

**4. Rule out a real bug before touching the test.** Run it alone several times on a quiet machine
(`--only <name> --repeat 3 --jobs 1`) and measure what differs between a pass and a fail. If you can't
find the cause, say so instead of guessing.

**5. Report** one verdict: **STABLE** (3 runs or more, nothing flaky), **FLAKY** (each test with its
pass rate, the cause and the evidence), **FAILING**, or **NOT ASSESSED**.

Never delete a test or loosen a check to get a green run: limits are the user's call. If a check really
must get weaker, say exactly what it will no longer catch. A run that looked at nothing (exit 2) is not
a pass.
