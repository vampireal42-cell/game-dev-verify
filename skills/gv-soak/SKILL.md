---
name: gv-soak
description: Run a long headless game-dev-verify soak of one scene to find slow leaks (objects, orphan nodes, memory) and hitches that only come late, and give a checklist for what headless can't see. Use before a build meant for long sessions, or after adding things that spawn or load over time.
---

Some bugs need time: a node that's never freed, a list that only grows, a stutter that starts after
twenty minutes. A soak plays one scene for a long while and watches the numbers that give them away.

**Before the run**
- Pick the scene that runs longest in real play, and its config: usually `verify/soak.json`
  (`examples/soak/soak.json` in game-dev-verify is a working one).
- A scene that sits idle proves little. Give it work with `poke`: a method called every few seconds
  that moves the player, spawns enemies or loads the next area.
- Keep the machine quiet. The report counts other Godot processes running alongside, because they
  distort timings. Mention that count in the result.

**The run**
`tools/gv.sh soak verify/soak.json --out reports/soak.md`. It lasts minutes (600 s by default), so
start it in the background with a time limit longer than the run, and come back to it. Never leave it
running unwatched past that limit.

**Reading it**

| Number | Healthy | A problem |
|---|---|---|
| orphan nodes | flat | climbing: nodes leave the tree but are never freed (a FAIL) |
| objects, resources, memory | rise while things load, then level off | still climbing after the warm-up; a one-off step after an event is usually fine |
| hitches | none, or explained | each comes with its time: line it up with what the scene was doing then |

**What headless can't tell you**
It has no GPU, screen or speakers. Give the person a short list for their next long playtest: frame
rate at the start and after half an hour, sound dropping out, the HUD drifting or piling up, anything
that only goes wrong late.

**Verdict**, as the soak reports it: **PASS** (ran at least `min_seconds` on a quiet machine, orphans
flat, nothing climbing), **PASS WITH CONCERNS**, **FAIL**, or **NOT ASSESSED** (stopped short). A short
run is never a pass, and a soak nobody ran is not a result.

Never loosen a limit or edit the config to make a check pass: limits are the user's call. A run that
looked at nothing (exit 2) is not a pass.
