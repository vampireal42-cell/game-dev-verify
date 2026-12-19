---
name: gv-perf
description: Measure a Godot scene's frame cost with game-dev-verify (and how long each scene takes to load and how much memory it needs; baseline, what switching each thing off saves, the costliest per-frame scripts, hitches along a camera tour, memory and object growth) and turn it into a ranked list of what to fix. Use after adding anything that runs every frame, or when a scene feels slow.
---

Anything new that runs every frame per character or per object gets a with/without number before it is called done: a feature can pass every other test and still cost seconds a frame.

1. Find or write the perf config (usually `verify/perf.json`; `examples/perf/perf.json` in the game-dev-verify repo is a working example). Point `toggles` at the things worth asking about: the new feature's group or class, shadows, particles, crowds.
2. Check the machine is quiet: the report counts other Godot processes. If there are any, say the numbers may be high, or wait.
3. Run `tools/gv.sh perf verify/perf.json --out reports/perf.md`. Quote the mode line, the baseline, and every toggle and script line.
4. Read it:
   - a toggle's or script's "saves X ms" is the median over alternating rounds; under about 0.1 ms it is noise;
   - headless mode measures CPU only (scripts, physics, process). For draw calls and GPU time, run the probe without `--headless` and say so;
   - hitches give the camera position of the worst frame; look there first;
   - growth warnings mean objects, nodes or memory kept rising: a leak, or something still loading.
5. Rank what to fix by milliseconds saved, with the script or group and what it does per frame. Typical fixes: cap point counts, cache per update instead of per frame, cull by distance, spread searches over frames with a budget.
6. Load time and memory: `tools/gv.sh startup verify/startup.json` loads each scene cold (no cached resources) and gives load and `_ready` time, memory added, estimated texture memory and the biggest files it pulls in. `startup_slow`: look at the split first (loading is file size and count; ready is code building things at startup). `startup_textures`: compress or shrink textures.
7. After a fix, rerun the same config and give before/after numbers from the same machine.

Rules:
- Never change `budget_ms`, `memory_mb`, `texture_mb`, `hitch_ms` or `max_hitches` to make a run pass without the user's OK.
- Don't compare numbers from different machines, or from a busy machine against a quiet one.

**The real build.** The editor isn't what players run. After an export, `tools/gv.sh build` (Unity: `tools/gv-unity.sh build`; Unreal: `tools/gv-unreal.sh build`, which packages a Development build into `builds/gv-measure/` when there's none or it's older than the content) starts the built game and measures it: seconds to its first frames, time per frame with rendering and vsync off (p95 against `frame_budget_ms`), hitches, memory and its growth, crashes, hangs, error lines. Config `verify/build.json` (all optional: `seconds`, `warmup`, `startup_s`, `frame_budget_ms`, `hitch_ms`, `memory_mb`, `growth_mb`, `scene`, `ignore_errors`); `--seconds 600` is a soak of the build. Quote its startup, frames and memory lines. A build's first launch after it was made is slow for reasons that aren't the game's (Windows checks a new program); the check launches it once first and says so. On Unreal the frames come with a game thread / render thread / GPU split: the biggest of the three is where to look.
