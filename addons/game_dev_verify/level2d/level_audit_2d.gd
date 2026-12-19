extends GVTool
## 2D level audit (see GVLevelAudit2D):
##   godot --headless --path . res://addons/game_dev_verify/level2d/level_audit_2d.tscn -- --config res://level2d.json [--scene S] [--out FILE.md]
## Grades each level A/B/C like the 3D audit; exit 1 at the config's "fail_grade" (default "C") or worse.
## "scene": one level, or "scenes": ["res://levels/level_1.tscn", ...]: every level of a game with the same rules,
## each graded on its own (a finding names its level). --scene checks just that one.


func tool_name() -> String:
	return "level2d"


func run_tool() -> Dictionary:
	var paths: PackedStringArray = []
	var one: String = GVConfig.arg(args, "--scene", str(config.get("scene", "")))
	if GVConfig.arg(args, "--scene", "") != "" or not config.has("scenes"):
		paths.append(one)
	else:
		for item: Variant in config.get("scenes", []) as Array:
			paths.append(str(item))
	if paths.is_empty() or paths[0] == "":
		return {"error": "no level scene: give \"scene\" or \"scenes\" in the config, or --scene"}
	var findings: Array[GVFinding] = []
	var lines: PackedStringArray = []
	var looked: PackedStringArray = []
	var data: Dictionary = {}
	var worst: String = "A"
	for path: String in paths:
		var scene: PackedScene = load(path) as PackedScene if ResourceLoader.exists(path) else null
		if scene == null:
			return {"error": "level scene not found: '%s' (--scene or the config's \"scene\"/\"scenes\")" % path}
		var level := scene.instantiate() as Node2D
		if level == null:
			return {"error": "%s's root is not a Node2D (use the 3D level audit for 3D levels)" % path}
		add_child(level)
		var auditor := GVLevelAudit2D.new(config, self)
		var found: Array[GVFinding] = await auditor.audit(level)
		var grade: String = GVReport.grade(found, config.get("grading", {}) as Dictionary)
		if grade >= str(config.get("fail_grade", "C")):
			found.append(GVFinding.new("grade", GVFinding.FAIL, "", "the level grades %s (fail_grade %s)" % [grade, config.get("fail_grade", "C")]))
		if paths.size() > 1:
			for f: GVFinding in found:
				f.text = "%s: %s" % [path.get_file(), f.text]
		findings.append_array(found)
		worst = maxs(worst, grade)
		lines.append("%s  grade %s (%s mode)" % [path, grade, config.get("mode", "topdown")])
		var parts: PackedStringArray = []
		for key: Variant in auditor.looked_at:
			parts.append("%s %s" % [auditor.looked_at[key], key])
		looked.append("%s: %s" % [path.get_file(), ", ".join(parts)])
		data[path] = {"grade": grade, "platforms": auditor.platforms}
		level.queue_free()
		await get_tree().process_frame
	var result: Dictionary = {"count": paths.size(), "findings": findings, "lines": lines, "looked_at": "Looked at %s." % "; ".join(looked)}
	result["data"] = (data[paths[0]] as Dictionary) if paths.size() == 1 else {"grade": worst, "levels": data}
	return result


static func maxs(a: String, b: String) -> String:
	return a if a >= b else b
