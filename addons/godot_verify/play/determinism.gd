extends GVTool
## Determinism: plays each scene twice (or more) from the same seed with the same input, and compares
## the tracked nodes frame by frame. Where the runs split, something doesn't come from the seed: a
## RandomNumberGenerator seeded with randomize(), the clock (Time, OS), iterating a Dictionary filled
## in a different order, state kept from the first run (autoloads, static variables), or threads.
## Replays, lockstep netcode, rollback and "same seed, same level" all need this to hold.
##   gv.sh determinism CONFIG [--only NAME]
## Config (verify/determinism.json):
##   {"runs": [{"name": "level1", "scene": "res://levels/level1.tscn", "seconds": 10, "seed": 1,
##              "track": ["Player", "group:enemies"] (node paths; group: every node of the group),
##              "props": ["global_position"], "every": 5 (physics frames between samples),
##              "tolerance": 0.001, "repeats": 2,
##              "input": "monkey" (random presses, the same each run: default) | "none" |
##                       "res://verify/replays/x.json" (a recorded replay),
##              "actions": [], "skip": "quit|exit|pause|..." (as monkey)}]}


func tool_name() -> String:
	return "determinism"


func run_tool() -> Dictionary:
	await get_tree().process_frame
	var findings: Array[GVFinding] = []
	var lines: PackedStringArray = []
	var data: Dictionary = {}
	var count: int = 0
	var only: String = GVConfig.arg(args, "--only")
	for spec_v: Variant in config.get("runs", []) as Array:
		var spec: Dictionary = spec_v as Dictionary
		var scene: String = str(spec.get("scene", ""))
		var name: String = str(spec.get("name", scene.get_file().get_basename()))
		if not only.is_empty() and name != only:
			continue
		var packed: PackedScene = load(scene) as PackedScene if ResourceLoader.exists(scene) else null
		if packed == null:
			findings.append(GVFinding.new("determinism_scene", GVFinding.FAIL, "", "%s: can't load %s" % [name, scene]))
			continue
		var track: Array = spec.get("track", []) as Array
		if track.is_empty():
			findings.append(GVFinding.new("determinism_track", GVFinding.WARN, "", "%s: nothing to track (list node paths or group:NAME in \"track\")" % name))
			continue
		count += 1
		var runs: Array = []
		var errors: int = 0
		for i: int in maxi(2, int(spec.get("repeats", 2))):
			var r: Dictionary = await _run(packed, spec)
			runs.append(r["samples"])
			errors += int(r["errors"])
		var split: Dictionary = {}
		for i: int in range(1, runs.size()):
			split = compare(runs[0] as Array, runs[i] as Array, float(spec.get("tolerance", 0.001)))
			if not split.is_empty():
				split["run"] = i + 1
				break
		var fps: int = Engine.physics_ticks_per_second
		if split.is_empty():
			lines.append("%-16s %d runs the same over %.1f s (%d values sampled)" % [name, runs.size(), float(spec.get("seconds", 10)),
				(runs[0] as Array).size() * ((runs[0] as Array)[0] as Dictionary).size() if not (runs[0] as Array).is_empty() else 0])
		else:
			var t: float = int(split["frame"]) / float(fps)
			lines.append("%-16s split at %.2f s: %s" % [name, t, split["key"]])
			findings.append(GVFinding.new("determinism_split", GVFinding.FAIL, "code", "%s: run 1 and run %d split at %.2f s (frame %d): %s is %s in run 1, %s in run %d; %d tracked value(s) differ by the end. Something doesn't come from the seed: randomize(), the clock, or state kept from the first run" % [
				name, int(split["run"]), t, int(split["frame"]), split["key"], split["a"], split["b"], int(split["run"]), int(split["differ_at_end"])]).on(str(split["key"]).get_slice(":", 0)))
		if errors > 0:
			findings.append(GVFinding.new("determinism_errors", GVFinding.WARN, "code", "%s: %d engine error(s) during the runs (gv.sh monkey shows them)" % [name, errors]))
		data[name] = {"runs": runs.size(), "split": split}
	return {"count": count, "findings": findings, "lines": lines, "data": data,
		"looked_at": "Looked at %d scene(s), each run from the same seed and input." % count}


func _run(packed: PackedScene, spec: Dictionary) -> Dictionary:
	var tree: SceneTree = get_tree()
	var fps: int = Engine.physics_ticks_per_second
	var total: int = roundi(float(spec.get("seconds", 10)) * fps)
	var every: int = maxi(1, int(spec.get("every", 5)))
	var run_seed: int = int(spec.get("seed", 1))
	var input: String = str(spec.get("input", "monkey"))
	var track: Array = spec.get("track", []) as Array
	var props: Array = spec.get("props", ["global_position"]) as Array
	var collector := GVErrorCollector.new()
	OS.add_logger(collector)
	GVPlay.start(tree, packed, run_seed)
	var drv := GVPlay.Driver.new()
	var rng := RandomNumberGenerator.new()
	rng.seed = run_seed
	var acts: PackedStringArray = GVPlay.actions(spec.get("actions", []) as Array, str(spec.get("skip", "quit|exit|pause|menu|fullscreen|screenshot|debug")))
	var recorded: Dictionary = {}
	if input.begins_with("res://"):
		var rec: Variant = JSON.parse_string(FileAccess.get_file_as_string(input))
		for ev: Variant in ((rec as Dictionary).get("events", []) as Array if rec is Dictionary else []):
			var f: int = int((ev as Dictionary)["f"])
			recorded[f] = (recorded.get(f, []) as Array) + [str_to_var(str((ev as Dictionary)["e"]))]
	var next: Dictionary = {}
	var samples: Array[Dictionary] = []
	while drv.frame < total:
		if input == "monkey":
			for a: String in acts:
				if drv.frame >= int(next.get(a, 0)):
					if drv.held.has(a):
						drv.release(a)
					else:
						drv.press(a)
					next[a] = drv.frame + rng.randi_range(3, 40)
		for e: Variant in recorded.get(drv.frame, []) as Array:
			if e is InputEvent:
				drv.send(e as InputEvent)
		await drv.step(tree)
		if drv.frame % every == 0:
			samples.append({"f": drv.frame, "values": GVPlay.snapshot(tree, track, props)})
	drv.release_everything()
	await GVPlay.stop(tree, self)
	OS.remove_logger(collector)
	return {"samples": samples, "errors": collector.take().size()}


## The first sample where two runs differ: {"frame", "key", "a", "b", "differ_at_end"}, or {} if they agree.
static func compare(a: Array, b: Array, tolerance: float) -> Dictionary:
	var first: Dictionary = {}
	for i: int in mini(a.size(), b.size()):
		var va: Dictionary = (a[i] as Dictionary)["values"]
		var vb: Dictionary = (b[i] as Dictionary)["values"]
		var keys: Array = va.keys()
		for k: Variant in vb.keys():
			if not keys.has(k):
				keys.append(k)
		keys.sort()
		for k: Variant in keys:
			if va.has(k) != vb.has(k) or GVReplay.distance(va.get(k), vb.get(k)) > tolerance:
				first = {"frame": int((a[i] as Dictionary)["f"]), "key": str(k), "a": va.get(k, "(absent)"), "b": vb.get(k, "(absent)")}
				break
		if not first.is_empty():
			break
	if first.is_empty():
		return first
	var last_a: Dictionary = (a[a.size() - 1] as Dictionary)["values"] if not a.is_empty() else {}
	var last_b: Dictionary = (b[b.size() - 1] as Dictionary)["values"] if not b.is_empty() else {}
	var differ: int = 0
	for k: Variant in last_a:
		if not last_b.has(k) or GVReplay.distance(last_a[k], last_b[k]) > tolerance:
			differ += 1
	first["differ_at_end"] = differ
	return first
