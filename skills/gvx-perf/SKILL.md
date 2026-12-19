---
name: gvx-perf
description: Measure an Unreal Engine 5 game's cost with game-dev-verify and turn it into a list of what to fix - time per frame (offscreen rendering included) and hitches while random inputs play in the editor (perf), how long each map takes to open and the memory, texture memory and biggest packages it pulls in (startup), and minutes of play watching for actors that keep piling up, memory and frame time that grow late (soak). Use after adding anything that ticks every frame or spawns actors, when a map feels slow or heavy, and before a release.
---

Ask the person to close the Unreal editor on the project first. The configs live in `verify/` (Forge's
action-3d starter ships `perf.json`, `soak.json` and `startup.json`). Play checks render offscreen: they need
a GPU.

1. **perf**: `tools/gv-unreal.sh perf verify/perf.json`. Play In Editor on fixed 1/60 s frames with the
   monkey's random Enhanced Input actions (`"inputs": "none"` for an idle map). Quote the frame line.
   - `perf_budget`: the slowest 5% of frames are over `budget_ms`. `perf_hitches`: single frames over
     `hitch_ms`. The time is everything outside game-dev-verify's own work: Blueprints, C++, physics,
     animation and the rendering.
   - To find the cost, measure with and without: turn the new thing off (a variable on the Blueprint, or
     remove it from the map in a scratch copy), run again, compare. Event Tick on many actors, Get All Actors
     Of Class every frame, and line traces in loops are the usual suspects.
2. **startup**: `tools/gv-unreal.sh startup [verify/startup.json]` (default: the game's default map). Each map
   opened after an empty level: load time, the process's memory added, texture memory estimated from size
   and compression, the biggest packages. `startup_textures`: lower the texture's Maximum Texture Size or
   LOD bias, or use a compressed setting. It is the editor's load, not a cooked build's: compare maps and
   runs on this machine.
3. **soak**: `tools/gv-unreal.sh soak verify/soak.json` runs `seconds` of game time (600 by default).
   `--seconds 120` for a quick look, but shorter than `min_seconds` is never a pass.
   - `soak_actors` (fail): actors climb steadily. Something is spawned and never destroyed: projectiles,
     effects, pickups. Set a Life Span or destroy them when done.
   - `soak_memory`, `soak_slowdown` (warn): memory or frame time grew late.
4. After a fix, run the same config again and give before and after numbers from this machine.

Exit 0 passed, 1 failed, 2 not run. Never change `budget_ms`, `hitch_ms`, `max_hitches`, `memory_mb`,
`texture_mb` or `min_seconds` to make a run pass: they are the person's limits.

**The real build.** The editor isn't what players run. After an export, `tools/gv.sh build` (Unity: `tools/gv-unity.sh build`; Unreal: `tools/gv-unreal.sh build`, which packages a Development build into `builds/gv-measure/` when there's none or it's older than the content) starts the built game and measures it: seconds to its first frames, time per frame with rendering and vsync off (p95 against `frame_budget_ms`), hitches, memory and its growth, crashes, hangs, error lines. Config `verify/build.json` (all optional: `seconds`, `warmup`, `startup_s`, `frame_budget_ms`, `hitch_ms`, `memory_mb`, `growth_mb`, `scene`, `ignore_errors`); `--seconds 600` is a soak of the build. Quote its startup, frames and memory lines. A build's first launch after it was made is slow for reasons that aren't the game's (Windows checks a new program); the check launches it once first and says so. On Unreal the frames come with a game thread / render thread / GPU split: the biggest of the three is where to look.
