---
name: gv-soak
description: Run a long headless game-dev-verify soak of one scene to find slow leaks (objects, orphan nodes, memory) and hitches that only come late, and give a checklist for what headless can't see. Use before a build meant for long sessions, or after adding things that spawn or load over time.
---

Adapted from `soak-test` in [Claude-Code-Game-Studios](https://github.com/Donchitos/Claude-Code-Game-Studios) (MIT).

1. Check the machine is quiet: the report counts other Godot processes. Other jobs skew timings badly, so note the count.
2. Find or write the soak config (usually `verify/soak.json`; `examples/soak/soak.json` in the game-dev-verify repo is a working example). If the scene does nothing on its own, use `poke` to call a method every few seconds (move the player, spawn a wave) so it gets exercised.
3. Run `tools/gv.sh soak verify/soak.json --out reports/soak.md`. It is long (default 600 s), so run it in the background with a timeout longer than the run, and check on it. Never let it run silently past its time.
4. Read the samples and findings:
   - **orphans** should stay flat; a steady climb means nodes leave the tree without being freed (a FAIL);
   - **objects, resources, memory**: some rise while things load, then a plateau. A steady climb after warm-up is a leak; a single step after an event usually isn't;
   - **hitches** come with the time they happened: match them to what the scene was doing then.
5. Headless can't see GPU memory, the HUD, sound, or how a long session feels. Give the user a short checklist for the next long playtest: frame rate at the start and the end, audio dropouts, anything that only breaks late.

Verdict, as the probe gives it: **PASS** (at least `min_seconds` on a quiet machine, flat orphans, no steady climb), **PASS WITH CONCERNS**, **FAIL**, or **NOT ASSESSED** (shorter run). A short run is never a PASS, and a soak nobody ran isn't a result.

Never loosen a limit or edit the config to make a check pass: limits are the user's call. A run that looked at nothing (exit 2) is not a pass.
