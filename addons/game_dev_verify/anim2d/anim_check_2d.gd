extends GVTool
## 2D animation check (see GVAnimCheck2D):
##   godot --headless --path . res://addons/game_dev_verify/anim2d/anim_check_2d.tscn -- --config res://anim2d.json [--scene S] [--out FILE.md] [--sheets]
## --sheets writes a frame strip (PNG, next to the report) for every sprite animation with a problem.


func tool_name() -> String:
	return "anim2d"


func run_tool() -> Dictionary:
	var path: String = GVConfig.arg(args, "--scene", str(config.get("scene", "")))
	var scene: PackedScene = load(path) as PackedScene if ResourceLoader.exists(path) else null
	if scene == null:
		return {"error": "character scene not found: '%s' (--scene or the config's \"scene\")" % path}
	var root: Node = scene.instantiate()
	add_child(root)
	await get_tree().process_frame
	var checker := GVAnimCheck2D.new(config)
	checker.check(root)
	if args.has("--sheets"):
		var done: Dictionary = {}
		for f: GVFinding in checker.findings:
			if not f.check.begins_with("frame_") or f.node == "" or not f.text.contains("\""):
				continue
			var anim: String = f.text.get_slice("\"", 1)
			var sprite := root.get_node_or_null(NodePath(f.node)) as AnimatedSprite2D
			if sprite == null or done.has(f.node + anim):
				continue
			done[f.node + anim] = true
			var png: String = report_path().get_base_dir().path_join("anim2d_%s_%s.png" % [f.node.validate_filename(), anim.validate_filename()])
			checker.lines.append("sheet: " + GVAnimCheck2D.frame_strip(sprite.sprite_frames, StringName(anim), png))
	return {"count": checker.frames_looked, "findings": checker.findings, "lines": checker.lines,
		"looked_at": "Looked at %s: %d clip(s), %d frame(s) in all (sprite frames and sampled clip frames)." % [path.get_file(), checker.clips_seen, checker.frames_looked]}
