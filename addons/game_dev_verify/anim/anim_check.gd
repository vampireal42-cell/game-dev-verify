extends GVTool
## Animation check (see GVAnimCheck for the config):
##   godot --headless --path . res://addons/game_dev_verify/anim/anim_check.tscn -- --config res://anim.json [--only NAME] [--out FILE.md]
## Run windowed with --sheets to save a render sheet of each failing clip's worst frame next to --out.


func tool_name() -> String:
	return "anim"


func run_tool() -> Dictionary:
	var only: String = GVConfig.arg(args, "--only")
	var findings: Array[GVFinding] = []
	var lines: PackedStringArray = []
	var count: int = 0
	var frames: int = 0
	var sheets: Dictionary = {}
	for item: Variant in config.get("characters", []) as Array:
		var spec: Dictionary = item as Dictionary
		var path: String = str(spec.get("scene", ""))
		if not only.is_empty() and not path.contains(only):
			continue
		var scene: PackedScene = load(path) as PackedScene if ResourceLoader.exists(path) else null
		if scene == null:
			findings.append(GVFinding.new("setup", GVFinding.FAIL, "", "scene not found: %s" % path))
			continue
		var checker := GVAnimCheck.new(spec, self)
		var root := scene.instantiate() as Node3D
		add_child(root)
		var before: int = checker.findings.size()
		await checker.check(root)
		count += 1
		lines.append(path)
		for line: String in checker.lines():
			lines.append("  " + line)
			frames += int(line.substr(23, 4).strip_edges()) if line.length() > 27 else 0
		findings.append_array(checker.findings)
		if args.has("--sheets") and checker.findings.size() > before:
			sheets.merge(await _sheets(checker, root, path))
		root.queue_free()
	return {"count": count, "findings": findings, "lines": lines, "data": {"sheets": sheets},
		"looked_at": "Looked at %d character(s), %d clip frames sampled." % [count, frames]}


## A render sheet of each problem clip at its worst moment, with feet and held items marked.
func _sheets(checker: GVAnimCheck, root: Node3D, path: String) -> Dictionary:
	var out: Dictionary = {}
	var player := GVAnimCheck._find(root, str(checker.config.get("player", "")), "AnimationPlayer") as AnimationPlayer
	var skeleton := GVAnimCheck._find(root, str(checker.config.get("skeleton", "")), "Skeleton3D") as Skeleton3D
	if player == null or skeleton == null:
		return out
	var base: String = GVConfig.arg(args, "--out", GVReport.default_out("anim")).get_basename()
	for row: Dictionary in checker.clips_seen:
		var worst: Dictionary = row["worst"] as Dictionary
		if worst.is_empty() or not player.has_animation(str(row["clip"])):
			continue
		player.play(str(row["clip"]))
		player.seek(maxf(float(worst["t"]), 0.0), true)
		await get_tree().process_frame
		await get_tree().process_frame
		var points: Dictionary = {}
		for foot: Variant in checker.config.get("feet", []) as Array:
			var b: String = str((foot as Dictionary).get("bone", ""))
			var idx: int = skeleton.find_bone(b)
			if idx >= 0:
				points[b] = (skeleton.global_transform * skeleton.get_bone_global_pose(idx)).origin
		for held: Variant in checker.config.get("held", []) as Array:
			var node := root.get_node_or_null(str((held as Dictionary).get("item", ""))) as Node3D
			if node != null:
				points[node.name] = node.global_position
		var png: String = "%s_%s_%s.png" % [base, path.get_file().get_basename(), row["clip"]]
		var why: String = await GVRenderSheet.render(self, root, points, png, "%s @ %.2f s (%s)" % [row["clip"], worst["t"], worst["check"]])
		out[str(row["clip"])] = ProjectSettings.globalize_path(png) if why.is_empty() else why
	return out
