extends GVTool
## Render sheets of scenes (needs a window; bin/gv.sh sheet runs windowed):
##   godot --path . res://addons/game_dev_verify/sheet/sheet.tscn -- --config res://sheet.json [--out FILE.md]
## Config: {"subjects": [{"scene": "res://prop.tscn", "clip": "walk", "time": 0.5,
##                        "points": {"grip": "Hand/Grip"}}]}   clip and time are optional
## Each subject gets <out>_<scene>.png with front, side and top views, bounds, size and the points.


func tool_name() -> String:
	return "sheet"


func run_tool() -> Dictionary:
	var findings: Array[GVFinding] = []
	var lines: PackedStringArray = []
	var count: int = 0
	var base: String = GVConfig.arg(args, "--out", GVReport.default_out("sheet")).get_basename()
	for item: Variant in config.get("subjects", []) as Array:
		var spec: Dictionary = item as Dictionary
		var path: String = str(spec.get("scene", ""))
		var scene: PackedScene = load(path) as PackedScene if ResourceLoader.exists(path) else null
		if scene == null:
			findings.append(GVFinding.new("setup", GVFinding.FAIL, "", "scene not found: %s" % path))
			continue
		var root := scene.instantiate() as Node3D
		add_child(root)
		var clip: String = str(spec.get("clip", ""))
		var player := GVAnimCheck._find(root, "", "AnimationPlayer") as AnimationPlayer
		if not clip.is_empty() and player != null and player.has_animation(clip):
			player.callback_mode_process = AnimationMixer.ANIMATION_CALLBACK_MODE_PROCESS_MANUAL
			player.play(clip)
			player.seek(float(spec.get("time", 0.0)), true)
		await get_tree().process_frame
		await get_tree().process_frame
		var points: Dictionary = {}
		var named: Dictionary = spec.get("points", {}) as Dictionary
		for label: Variant in named:
			var node := root.get_node_or_null(str(named[label])) as Node3D
			if node != null:
				points[label] = node.global_position
			else:
				findings.append(GVFinding.new("setup", GVFinding.WARN, "", "%s: point '%s' not found at %s" % [path, label, named[label]]))
		var box: AABB = GVRenderSheet.bounds(root)
		var png: String = "%s_%s%s.png" % [base, path.get_file().get_basename(), ("_" + clip) if not clip.is_empty() else ""]
		var why: String = await GVRenderSheet.render(self, root, points, png, path.get_file() + ((" " + clip) if not clip.is_empty() else ""))
		lines.append("%s  size %s m  %s" % [path, GVProbe.vec_text(box.size), ProjectSettings.globalize_path(png) if why.is_empty() else why])
		count += 1
		root.queue_free()
	return {"count": count, "findings": findings, "lines": lines, "looked_at": "Looked at %d subject(s)." % count}
