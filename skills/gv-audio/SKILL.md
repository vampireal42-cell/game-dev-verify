---
name: gv-audio
description: Audit a Godot project's sound with game-dev-verify (loudness in LUFS and peaks per category, sounds referred to but missing, unused files, players on buses that don't exist or the wrong bus, 3D sounds heard too far or too near) and prove sounds fire on cue in a running scene. Use after adding or replacing sounds, changing buses, or wiring a sound to an event.
---

1. Config: usually `verify/audio.json` (`examples/audio/audio.json` in game-dev-verify is a working one). Get loudness targets per category from the user once. Common starting points: UI about -18 LUFS, effects -20 to -14, ambience -30 to -22, peaks below -1 dBFS.
2. Run `tools/gv.sh audio verify/audio.json`. Quote the "Looked at" line and the per-file loudness lines. Compressed files (OGG, MP3, QOA WAV) play in real time to be measured, so long music is skipped past `max_seconds` and listed as "not measured", not as fine.
3. Findings:
   - `loudness` / `peak`: fix the file (gain, limiter) rather than the player's volume_db, unless the user prefers a mix fix. A clipping file (peak 0 dBFS) is broken at the source.
   - `sound_missing` FAIL: a path in code or a scene that doesn't exist. `sound_unused` NOTE: check it isn't loaded by a built-up path first.
   - `sound_bus` FAIL: a bus that doesn't exist; Godot plays it on Master without a word, so volume sliders won't reach it.
   - `sound_range`: how far a 3D sound carries at `audible_db`. "Any distance" means no max_distance; set one.
4. Fired on cue: add a cue (scene, method to call, sound globs expected) to the config, or in a scenario add a `GVAudioSpy` node, trigger the event, then check `spy.starts("*door*", since)`. Use this for "a footstep per foot that lands", "the alarm sounds when the laser is crossed".
5. Headless can't judge how a sound *feels* in the mix. After fixes, list the sounds for the user to listen to.

Never loosen a limit or edit the config to make a check pass: limits are the user's call. A run that looked at nothing (exit 2) is not a pass.
