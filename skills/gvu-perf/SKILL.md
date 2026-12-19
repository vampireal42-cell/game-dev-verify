---
name: gvu-perf
description: Measure a Unity game's cost with game-dev-verify and turn it into a list of what to fix - main-thread time per frame and hitches while random inputs play (perf), how long each scene takes to open and the memory, texture memory and biggest files it pulls in (startup), and minutes of play watching for GameObjects that keep piling up, memory and frame time that grow late (soak). Use after adding anything that runs every frame or spawns things, when a scene feels slow or heavy, and before a release.
---

Ask the person to close the Unity editor on the project first: batch mode can't open it twice. The configs
live in `verify/` (Forge's action-3d starter ships `perf.json`, `soak.json` and `startup.json`).

1. **perf**: `tools/gv-unity.sh perf verify/perf.json`. Real play mode, fixed 60 frames a second, the monkey's
   random inputs (`"inputs": "none"` for an idle scene). Quote the frame line.
   - `perf_budget`: the slowest 5% of frames are over `budget_ms`. `perf_hitches`: single frames over `hitch_ms`
     (the report gives the first frame). Batch mode doesn't render: this is scripts, physics, animation and
     UI only, so a pass says nothing about the GPU.
   - To find the cost, measure with and without: disable the new feature's objects in the scene or behind a
     flag, run again, compare. Under about 0.1 ms is noise.
   - `perf_garbage` is a note only: the editor makes about 11 KB a frame of its own in play mode. Look for
     allocations in `Update` (new lists, strings, LINQ, closures, `GetComponent` in a loop) anyway.
2. **startup**: `tools/gv-unity.sh startup [verify/startup.json]` (default: the build's first scene). Each scene
   opened after unloading the last: load time, memory added, texture memory as imported, the biggest files.
   `startup_textures`: lower the texture's Max Size or compress it in its import settings; a big source file
   costs disk, not memory, if the import shrinks it. It is the editor's load, not a build's: compare scenes
   and runs on this machine, don't promise players a number.
3. **soak**: `tools/gv-unity.sh soak verify/soak.json` runs `seconds` of game time (600 by default: minutes of
   real time). `--seconds 120` for a quick look, but a run shorter than `min_seconds` is never a pass.
   - `soak_objects` (fail): GameObjects climb steadily. Something is instantiated and never destroyed:
     projectiles, effects, pooled objects that are never returned. The report gives the counts.
   - `soak_memory`, `soak_slowdown` (warn): memory or frame time grew late. A cache or list that only grows,
     a search over a growing set.
4. After a fix, run the same config again and give before and after numbers from this machine.

Exit 0 passed, 1 failed, 2 not run (the editor had the project open, the scene stopped early, too short).
Never change `budget_ms`, `hitch_ms`, `max_hitches`, `memory_mb`, `texture_mb` or `min_seconds` to make a
run pass: they are the person's limits. Don't compare numbers from different machines, or from a busy
machine against a quiet one.

**The real build.** The editor isn't what players run. After an export, `tools/gv.sh build` (Unity: `tools/gv-unity.sh build`; Unreal: `tools/gv-unreal.sh build`, which packages a Development build into `builds/gv-measure/` when there's none or it's older than the content) starts the built game and measures it: seconds to its first frames, time per frame with rendering and vsync off (p95 against `frame_budget_ms`), hitches, memory and its growth, crashes, hangs, error lines. Config `verify/build.json` (all optional: `seconds`, `warmup`, `startup_s`, `frame_budget_ms`, `hitch_ms`, `memory_mb`, `growth_mb`, `scene`, `ignore_errors`); `--seconds 600` is a soak of the build. Quote its startup, frames and memory lines. A build's first launch after it was made is slow for reasons that aren't the game's (Windows checks a new program); the check launches it once first and says so. On Unreal the frames come with a game thread / render thread / GPU split: the biggest of the three is where to look.
