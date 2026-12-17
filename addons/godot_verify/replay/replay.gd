extends GVTool
## Input replay (see GVReplay):
##   gv.sh replay CONFIG                 replay every recording and compare with the route it took then
##   gv.sh replay CONFIG --record NAME   play NAME's scene yourself (a window opens); F12 or closing the
##                                       window stops and saves. --seconds N stops after N seconds.
##   gv.sh replay CONFIG --update [--only NAME]   the game changed on purpose: replay and keep the new
##                                       route as the expected one (look at why it changed first)
## Config (verify/replay.json):
##   {"replays": [{"name": "level1_route", "scene": "res://levels/level1.tscn",
##                 "track": ["Player"], "props": ["global_position"],
##                 "file": "res://verify/replays/level1_route.json" (default from the name),
##                 "every": 15 (physics frames between checkpoints), "tolerance": 0.25 (m, or px in 2D),
##                 "stuck_seconds": 1.5, "seed": 1}]}
## The global random seed is set before the scene loads, for recording and replay alike, so spawns and
## loot that use randi()/randf() come out the same. A game that calls randomize() or seeds its own
## RandomNumberGenerator from the clock needs a switch to keep its seed during a replay.


func tool_name() -> String:
	return "replay"


func run_tool() -> Dictionary:
	await get_tree().process_frame
	var specs: Array = config.get("replays", []) as Array
	var only: String = GVConfig.arg(args, "--only")
	var record: String = GVConfig.arg(args, "--record")
	if not record.is_empty():
		for spec: Variant in specs:
			if str((spec as Dictionary).get("name", "")) == record:
				return await _record(spec as Dictionary)
		return {"error": "no replay named '%s' in the config" % record}
	var findings: Array[GVFinding] = []
	var lines: PackedStringArray = []
	var data: Dictionary = {}
	var count: int = 0
	var update: bool = args.has("--update")
	for spec_v: Variant in specs:
		var spec: Dictionary = spec_v as Dictionary
		var name: String = str(spec.get("name", ""))
		if not only.is_empty() and name != only:
			continue
		var file: String = _file(spec)
		if not FileAccess.file_exists(file):
			findings.append(GVFinding.new("replay_unrecorded", GVFinding.WARN, "", "%s: nothing recorded yet (gv.sh replay CONFIG --record %s)" % [name, name]))
			continue
		var rec: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(file)) as Dictionary
		var scene_path: String = str(spec.get("scene", rec.get("scene", "")))
		var packed := load(scene_path) as PackedScene
		if packed == null:
			findings.append(GVFinding.new("replay_scene", GVFinding.FAIL, "", "%s: can't load %s" % [name, scene_path]))
			continue
		count += 1
		var fps: int = int(rec.get("physics_fps", 60))
		Engine.physics_ticks_per_second = fps
		seed(int(rec.get("seed", spec.get("seed", 1))))
		var root: Node = packed.instantiate()
		get_tree().root.add_child(root)
		var now: Array[Dictionary] = await GVReplay.play(root, rec, get_tree())
		root.queue_free()
		await get_tree().process_frame
		if update:
			rec["checkpoints"] = now
			GVReport.write_json(file, rec)
			lines.append("%-20s kept the new route as expected (%d checkpoints)" % [name, now.size()])
			continue
		var diffs: Array[Dictionary] = GVReplay.compare(rec.get("checkpoints", []) as Array, now,
			float(spec.get("tolerance", 0.25)), roundi(float(spec.get("stuck_seconds", 1.5)) * fps), fps)
		for d: Dictionary in diffs:
			findings.append(GVFinding.new(str(d["check"]), GVFinding.FAIL, "gameplay", "%s: %s" % [name, d["text"]]).on(str(d["key"]).get_slice(":", 0)))
		lines.append("%-20s %s (%d events, %.1f s)" % [name, "same route" if diffs.is_empty() else "%d difference(s)" % diffs.size(),
			(rec.get("events", []) as Array).size(), int(rec.get("frames", 0)) / float(fps)])
		data[name] = {"checkpoints": now.size(), "differences": diffs}
	return {"count": count, "findings": findings, "lines": lines, "data": data,
		"looked_at": "Looked at %d recording(s)." % count}


func _file(spec: Dictionary) -> String:
	return str(spec.get("file", "res://verify/replays/%s.json" % spec.get("name", "replay")))


func _record(spec: Dictionary) -> Dictionary:
	if DisplayServer.get_name() == "headless":
		return {"error": "recording needs a window and a person playing (gv.sh runs --record windowed)"}
	var packed := load(str(spec.get("scene", ""))) as PackedScene
	if packed == null:
		return {"error": "can't load %s" % spec.get("scene", "")}
	seed(int(spec.get("seed", 1)))
	var root: Node = packed.instantiate()
	get_tree().root.add_child(root)
	var rec := GVReplay.Recorder.new()
	rec.root = root
	rec.every = int(spec.get("every", 15))
	rec.keys_list = GVReplay.keys(spec.get("track", []) as Array, spec.get("props", ["global_position"]) as Array)
	get_tree().root.add_child(rec)
	get_tree().auto_accept_quit = false
	var stop: Array[bool] = [false]
	rec.stop_requested.connect(func() -> void: stop[0] = true)
	get_tree().root.close_requested.connect(func() -> void: stop[0] = true)
	var seconds: float = float(GVConfig.arg(args, "--seconds", "0"))
	var started: int = Time.get_ticks_msec()
	print("recording %s: play; F12 or close the window to stop" % spec.get("name", ""))
	while not stop[0] and (seconds <= 0.0 or (Time.get_ticks_msec() - started) / 1000.0 < seconds):
		await get_tree().process_frame
	var out: Dictionary = rec.result(str(spec.get("scene", "")), spec.get("track", []) as Array, spec.get("props", ["global_position"]) as Array)
	out["seed"] = int(spec.get("seed", 1))
	var file: String = _file(spec)
	GVReport.write_json(file, out)
	rec.queue_free()
	root.queue_free()
	return {"count": 1, "findings": [] as Array[GVFinding], "lines": PackedStringArray(["recorded %d events over %.1f s -> %s" % [
		(out["events"] as Array).size(), int(out["frames"]) / float(Engine.physics_ticks_per_second), ProjectSettings.globalize_path(file)]]),
		"looked_at": "Recorded 1 route."}
