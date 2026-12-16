extends GVTool
## 2D animation check (see GVAnimCheck2D):
##   godot --headless --path . res://addons/godot_verify/anim2d/anim_check_2d.tscn -- --config res://anim2d.json [--scene S] [--out FILE.md]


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
	return {"count": checker.frames_looked, "findings": checker.findings, "lines": checker.lines,
		"looked_at": "Looked at %s: %d clip(s), %d frame(s) in all (sprite frames and sampled clip frames)." % [path.get_file(), checker.clips_seen, checker.frames_looked]}
