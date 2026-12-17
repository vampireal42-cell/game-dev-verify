extends GVTool
## Screenshot regression (see GVShots):
##   gv.sh shots CONFIG                  render every shot and compare it with its baseline
##   gv.sh shots CONFIG --accept NAME|all   the change is wanted: the new shot becomes the baseline
## Runs windowed (rendering needs a GPU); gv.sh does that. Config (verify/shots.json):
##   {"shots": [{"name": "menu", "scene": "res://ui/menu.tscn", "size": [640, 360],
##               "camera": "Path/To/Camera3D" (optional; else the scene's first camera),
##               "frames": 10 (frames to wait before the picture),
##               "ignore": [[x, y, w, h]] (px rectangles left out), "ignore_nodes": ["HUD/Clock"] (Controls
##               left out wherever they are drawn), "seed": 1 (random seed before the scene loads)}],
##    "baselines": "res://verify/baselines", "pixel_tolerance": 0.1, "max_changed": 0.0005,
##    "shift": 1 (px: a pixel matching the baseline this close by isn't a change)}
## A shot with no baseline yet gets one, as a warning: look at it once, since everything after is
## compared with it. Compare sheets (baseline | new | diff in red) go to reports/gv/shots/.


func tool_name() -> String:
	return "shots"


func run_tool() -> Dictionary:
	await get_tree().process_frame
	if DisplayServer.get_name() == "headless":
		return {"error": "screenshots need a window (gv.sh shots runs windowed)"}
	var dir: String = str(config.get("baselines", "res://verify/baselines"))
	var out_dir: String = GVReport.DIR + "/shots"
	DirAccess.make_dir_recursive_absolute(ProjectSettings.globalize_path(dir))
	DirAccess.make_dir_recursive_absolute(ProjectSettings.globalize_path(out_dir))
	GVReport.hide_from_import()
	var only: String = GVConfig.arg(args, "--only")
	var accept: String = GVConfig.arg(args, "--accept")
	var tol: float = float(config.get("pixel_tolerance", 0.1))
	var max_changed: float = float(config.get("max_changed", 0.0005))
	var findings: Array[GVFinding] = []
	var lines: PackedStringArray = []
	var data: Dictionary = {}
	var count: int = 0
	for spec_v: Variant in config.get("shots", []) as Array:
		var spec: Dictionary = spec_v as Dictionary
		var name: String = str(spec.get("name", ""))
		if not only.is_empty() and name != only:
			continue
		var shot: Image = await render(spec)
		if shot == null:
			findings.append(GVFinding.new("shot_scene", GVFinding.FAIL, "", "%s: can't load %s" % [name, spec.get("scene", "")]))
			continue
		count += 1
		var base_path: String = "%s/%s.png" % [dir, name]
		var new_path: String = "%s/%s_new.png" % [out_dir, name]
		shot.save_png(new_path)
		if accept == name or accept == "all" or not FileAccess.file_exists(base_path):
			var first: bool = not FileAccess.file_exists(base_path)
			shot.save_png(base_path)
			if first:
				findings.append(GVFinding.new("shot_new_baseline", GVFinding.WARN, "", "%s: first shot, kept as the baseline (%s): look at it once" % [name, ProjectSettings.globalize_path(base_path)]))
			lines.append("%-20s %s" % [name, "new baseline" if first else "accepted as the new baseline"])
			continue
		var base := Image.load_from_file(ProjectSettings.globalize_path(base_path))
		var r: Dictionary = GVShots.compare(base, shot, tol, int(spec.get("shift", config.get("shift", 1))), _mask)
		var sheet_path: String = "%s/%s_compare.png" % [out_dir, name]
		var changed: float = float(r["changed"])
		data[name] = {"changed": snappedf(changed, 0.00001), "box": [r["box"].position.x, r["box"].position.y, r["box"].size.x, r["box"].size.y]}
		if bool(r.get("size_changed", false)):
			findings.append(GVFinding.new("shot_size", GVFinding.FAIL, "", "%s: the shot is %s, the baseline %s" % [name, shot.get_size(), base.get_size()]))
		elif changed > max_changed:
			GVShots.side_by_side(base, shot, r["diff"] as Image).save_png(sheet_path)
			findings.append(GVFinding.new("shot_changed", GVFinding.FAIL, "", "%s: %.2f%% of the picture changed, in the %dx%d px area at (%d, %d) (allowed %.2f%%); see %s, then fix it or --accept %s" % [
				name, changed * 100.0, r["box"].size.x, r["box"].size.y, r["box"].position.x, r["box"].position.y, max_changed * 100.0, ProjectSettings.globalize_path(sheet_path), name]))
		lines.append("%-20s %.3f%% changed" % [name, changed * 100.0])
	return {"count": count, "findings": findings, "lines": lines, "data": data, "looked_at": "Looked at %d shot(s)." % count}


## Renders one shot in its own viewport: {"scene", "size", "camera", "frames"}. Null if it can't load.
var _mask: Array[Rect2i] = []


func render(spec: Dictionary) -> Image:
	var packed := load(str(spec.get("scene", ""))) as PackedScene
	if packed == null:
		return null
	seed(int(spec.get("seed", 1)))
	var size_v: Array = spec.get("size", [640, 360]) as Array
	var vp := SubViewport.new()
	vp.size = Vector2i(int(size_v[0]), int(size_v[1]))
	vp.own_world_3d = true
	vp.transparent_bg = false
	vp.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	add_child(vp)
	var scene: Node = packed.instantiate()
	vp.add_child(scene)
	var cam_path: String = str(spec.get("camera", ""))
	var cam: Node = scene.get_node_or_null(cam_path) if not cam_path.is_empty() else null
	if cam == null:
		var found: Array[Node] = scene.find_children("*", "Camera3D", true, false)
		if found.is_empty():
			found = scene.find_children("*", "Camera2D", true, false)
		cam = found[0] if not found.is_empty() else null
	if cam is Camera3D:
		(cam as Camera3D).current = true
	elif cam is Camera2D:
		(cam as Camera2D).make_current()
	for i: int in int(spec.get("frames", 10)):
		await get_tree().process_frame
	await RenderingServer.frame_post_draw
	var img: Image = vp.get_texture().get_image()
	_mask.clear()
	for r: Variant in spec.get("ignore", []) as Array:
		var a: Array = r as Array
		_mask.append(Rect2i(int(a[0]), int(a[1]), int(a[2]), int(a[3])))
	for path: Variant in spec.get("ignore_nodes", []) as Array:
		var c := scene.get_node_or_null(str(path)) as Control
		if c != null:
			var g: Rect2 = c.get_global_rect()
			_mask.append(Rect2i(Vector2i(g.position.floor()), Vector2i(g.size.ceil())))
	vp.queue_free()
	return img
