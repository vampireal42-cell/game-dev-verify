extends GVTool
## Random-input soak ("monkey"): plays each scene with random presses of the game's own input actions
## (and, if asked, random mouse clicks) for a while, from a seed, and watches for what a player mashing
## buttons finds: script and engine errors, the player's position turning NaN, the player leaving the
## world. Every run with a problem saves its inputs as a replay file, so the same seed replays it exactly.
##   gv.sh monkey CONFIG [--only NAME] [--seeds 1,2,3]
## Config (verify/monkey.json):
##   {"runs": [{"name": "level1", "scene": "res://levels/level1.tscn",
##              "seconds": 60, "seeds": [1, 2, 3],
##              "actions": [] (default: every project action not starting with "ui_"),
##              "skip": "quit|exit|pause|menu|fullscreen|screenshot|debug" (actions that would end the run),
##              "hold": [0.05, 0.8] (seconds a press lasts), "busy": 0.3 (share of time each action is held),
##              "mouse": false (random clicks too: for menus and UI-driven games),
##              "player": "Player" (node path: watched for NaN and leaving "bounds"),
##              "bounds": {"min": [-100, -50, -100], "max": [100, 100, 100]} (3D default: y above -100)}]}

const SKIP: String = "quit|exit|pause|menu|fullscreen|screenshot|debug"


func tool_name() -> String:
	return "monkey"


func run_tool() -> Dictionary:
	await get_tree().process_frame
	var findings: Array[GVFinding] = []
	var lines: PackedStringArray = []
	var data: Dictionary = {}
	var count: int = 0
	var only: String = GVConfig.arg(args, "--only")
	var seeds_arg: String = GVConfig.arg(args, "--seeds")
	for spec_v: Variant in config.get("runs", []) as Array:
		var spec: Dictionary = spec_v as Dictionary
		var scene: String = str(spec.get("scene", ""))
		var name: String = str(spec.get("name", scene.get_file().get_basename()))
		if not only.is_empty() and name != only:
			continue
		var packed: PackedScene = load(scene) as PackedScene if ResourceLoader.exists(scene) else null
		if packed == null:
			findings.append(GVFinding.new("monkey_scene", GVFinding.FAIL, "", "%s: can't load %s" % [name, scene]))
			continue
		var acts: PackedStringArray = GVPlay.actions(spec.get("actions", []) as Array, str(spec.get("skip", SKIP)))
		if acts.is_empty() and not bool(spec.get("mouse", false)):
			findings.append(GVFinding.new("monkey_no_actions", GVFinding.WARN, "", "%s: no input actions to press (list them in \"actions\")" % name))
			continue
		var seeds: Array = spec.get("seeds", [spec.get("seed", 1)]) as Array
		if not seeds_arg.is_empty():
			seeds = Array(seeds_arg.split(","))
		var results: Array[Dictionary] = []
		for s: Variant in seeds:
			count += 1
			var r: Dictionary = await _run(packed, spec, name, acts, int(s))
			results.append(r)
			for f: GVFinding in r["findings"] as Array[GVFinding]:
				findings.append(f)
			lines.append("%-16s seed %-4d %5.1f s  %s" % [name, int(s), float(r["seconds"]), r["summary"]])
		data[name] = {"actions": acts, "runs": results.map(func(r: Dictionary) -> Dictionary:
			return {"seed": r["seed"], "seconds": r["seconds"], "errors": r["errors"], "replay": r["replay"]})}
	return {"count": count, "findings": findings, "lines": lines, "data": data,
		"looked_at": "Looked at %d run(s) of random input." % count}


func _run(packed: PackedScene, spec: Dictionary, name: String, acts: PackedStringArray, run_seed: int) -> Dictionary:
	var tree: SceneTree = get_tree()
	var fps: int = Engine.physics_ticks_per_second
	var total: int = roundi(float(spec.get("seconds", 60)) * fps)
	var hold: Array = spec.get("hold", [0.05, 0.8]) as Array
	var busy: float = clampf(float(spec.get("busy", 0.3)), 0.05, 0.95)
	var mouse: bool = bool(spec.get("mouse", false))
	var player_path: String = str(spec.get("player", ""))
	var rng := RandomNumberGenerator.new()
	rng.seed = run_seed
	var collector := GVErrorCollector.new()
	OS.add_logger(collector)
	GVPlay.start(tree, packed, run_seed)
	var drv := GVPlay.Driver.new()
	var next: Dictionary = {}
	for a: String in acts:
		next[a] = rng.randi_range(0, roundi(float(hold[1]) * fps))
	var errors: Array[Dictionary] = []
	var seen: Dictionary = {}
	var problems: Array[GVFinding] = []
	var left_world: bool = false
	var nan: bool = false
	while drv.frame < total:
		for a: String in acts:
			if drv.frame < int(next[a]):
				continue
			var length: int = maxi(1, roundi(rng.randf_range(float(hold[0]), float(hold[1])) * fps))
			if drv.held.has(a):
				drv.release(a)
				next[a] = drv.frame + roundi(length * (1.0 - busy) / busy)
			else:
				drv.press(a)
				next[a] = drv.frame + length
		if mouse and rng.randf() < 3.0 / fps:
			_click(drv, rng)
		await drv.step(tree)
		var t: float = drv.frame / float(fps)
		for e: String in collector.take():
			var key: String = e
			if not seen.has(key):
				seen[key] = true
				errors.append({"t": snappedf(t, 0.01), "text": e})
		var player: Node = GVPlay.node(tree, player_path)
		var pos: Variant = GVPlay.position_of(player) if player != null else null
		if drv.frame % 15 == 0 and player != null:
			drv.checkpoints.append(GVReplay.sample(tree.current_scene, GVReplay.keys([player_path], ["global_position"]), drv.frame))
		if pos != null and not nan and GVPlay.bad_number(pos):
			nan = true
			problems.append(GVFinding.new("monkey_nan", GVFinding.FAIL, "code", "%s seed %d: %s's position became %s at %.2f s" % [name, run_seed, player_path, pos, t]).on(player_path))
		if pos != null and not nan and not left_world and _outside(pos, spec):
			left_world = true
			problems.append(GVFinding.new("monkey_out", GVFinding.FAIL, "gameplay", "%s seed %d: %s left the world at %.2f s, at %s" % [name, run_seed, player_path, t, pos]).on(player_path))
	drv.release_everything()
	await GVPlay.stop(tree, self)
	OS.remove_logger(collector)
	for e: Dictionary in errors.slice(0, 5):
		problems.append(GVFinding.new("monkey_error", GVFinding.FAIL, "code", "%s seed %d at %.2f s: %s" % [name, run_seed, float(e["t"]), e["text"]]))
	if errors.size() > 5:
		problems.append(GVFinding.new("monkey_error", GVFinding.FAIL, "code", "%s seed %d: %d more different error(s), in the report" % [name, run_seed, errors.size() - 5]))
	var replay: String = ""
	if not problems.is_empty():
		replay = "res://reports/gv/monkey/%s_seed%d.json" % [name, run_seed]
		GVReport.write_json(replay, drv.as_replay(str(spec.get("scene", "")), run_seed, [player_path] if not player_path.is_empty() else []))
		problems.append(GVFinding.new("monkey_replay", GVFinding.NOTE, "", "%s seed %d: the inputs are saved; to play them again add {\"name\": \"%s_seed%d\", \"scene\": \"%s\", \"file\": \"%s\"} to verify/replay.json (copy the file out of reports/ first)" % [name, run_seed, name, run_seed, spec.get("scene", ""), replay]))
	var summary: String = "clean" if problems.is_empty() else "%d error(s)%s%s" % [errors.size(), ", NaN" if nan else "", ", left the world" if left_world else ""]
	return {"seed": run_seed, "seconds": drv.frame / float(fps), "errors": errors, "replay": replay, "findings": problems,
		"summary": "%s (%d inputs)" % [summary, drv.events.size()]}


func _click(drv: GVPlay.Driver, rng: RandomNumberGenerator) -> void:
	var size: Vector2 = get_viewport().get_visible_rect().size
	var at := Vector2(rng.randf() * size.x, rng.randf() * size.y)
	var move := InputEventMouseMotion.new()
	move.position = at
	move.global_position = at
	drv.send(move)
	for pressed: bool in [true, false]:
		var click := InputEventMouseButton.new()
		click.button_index = MOUSE_BUTTON_LEFT
		click.pressed = pressed
		click.position = at
		click.global_position = at
		drv.send(click)


func _outside(pos: Variant, spec: Dictionary) -> bool:
	var bounds: Dictionary = spec.get("bounds", {}) as Dictionary
	if bounds.is_empty():
		return pos is Vector3 and (pos as Vector3).y < -100.0
	var lo: Array = bounds.get("min", []) as Array
	var hi: Array = bounds.get("max", []) as Array
	var v: Array = GVReplay.to_json(pos) as Array
	for i: int in v.size():
		if (i < lo.size() and float(v[i]) < float(lo[i])) or (i < hi.size() and float(v[i]) > float(hi[i])):
			return true
	return false
