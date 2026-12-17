extends GVTool
## 2D level audit (see GVLevelAudit2D):
##   godot --headless --path . res://addons/game_dev_verify/level2d/level_audit_2d.tscn -- --config res://level2d.json [--scene S] [--out FILE.md]
## Grades the level A/B/C like the 3D audit; exit 1 at the config's "fail_grade" (default "C") or worse.


func tool_name() -> String:
	return "level2d"


func run_tool() -> Dictionary:
	var path: String = GVConfig.arg(args, "--scene", str(config.get("scene", "")))
	var scene: PackedScene = load(path) as PackedScene if ResourceLoader.exists(path) else null
	if scene == null:
		return {"error": "level scene not found: '%s' (--scene or the config's \"scene\")" % path}
	var level := scene.instantiate() as Node2D
	if level == null:
		return {"error": "%s's root is not a Node2D (use the 3D level audit for 3D levels)" % path}
	add_child(level)
	var auditor := GVLevelAudit2D.new(config, self)
	var findings: Array[GVFinding] = await auditor.audit(level)
	var grade: String = GVReport.grade(findings, config.get("grading", {}) as Dictionary)
	var failed: bool = grade >= str(config.get("fail_grade", "C"))
	if failed:
		findings.append(GVFinding.new("grade", GVFinding.FAIL, "", "the level grades %s (fail_grade %s)" % [grade, config.get("fail_grade", "C")]))
	var parts: PackedStringArray = []
	for key: Variant in auditor.looked_at:
		parts.append("%s %s" % [auditor.looked_at[key], key])
	return {"count": 1, "findings": findings, "lines": PackedStringArray(["%s  grade %s (%s mode)" % [path, grade, config.get("mode", "topdown")]]),
		"data": {"grade": grade, "platforms": auditor.platforms}, "looked_at": "Looked at %s: %s." % [path.get_file(), ", ".join(parts)]}
