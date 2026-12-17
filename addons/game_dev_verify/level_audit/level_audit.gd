extends Node3D
## Audits a level scene area by area (see GVLevelAudit for the config) and writes a markdown report
## and a JSON file. Headless:
##   godot --headless --path . res://addons/game_dev_verify/level_audit/level_audit.tscn -- --config res://level.json
## Options: --scene res://level.tscn (else the config's "scene"), --out FILE.md (default
## user://level_audit.md; the JSON goes next to it).
## Exit 0 = every area grades better than the config's "fail_grade" (default "C"), 1 = some area
## doesn't, 2 = could not run.


func _ready() -> void:
	_run.call_deferred()


func _run() -> void:
	var args: PackedStringArray = OS.get_cmdline_user_args()
	var errors: PackedStringArray = []
	var config_path: String = GVConfig.arg(args, "--config")
	var config: Dictionary = GVConfig.load_json(config_path, errors) if not config_path.is_empty() else {}
	if config_path.is_empty():
		errors.append("--config is required")
	var scene_path: String = GVConfig.arg(args, "--scene", str(config.get("scene", "")))
	for t: String in GVConfig.typos(config):
		printerr("  config ", t)
	var scene: PackedScene = load(scene_path) as PackedScene if ResourceLoader.exists(scene_path) else null
	if errors.is_empty() and scene == null:
		errors.append("level scene not found or not a scene: '%s' (--scene or the config's \"scene\")" % scene_path)
	if not errors.is_empty():
		for e: String in errors:
			printerr("  ", e)
		print("LEVEL AUDIT NOT RUN")
		get_tree().quit(2)
		return
	var level := scene.instantiate() as Node3D
	add_child(level)
	var auditor := GVLevelAudit.new(config, self)
	var started: int = Time.get_ticks_msec()
	var results: Array[Dictionary] = await auditor.audit(level)
	# Known findings (see GVReport.apply_known): --accept-known saves today's, --new regrades without them.
	var every: Array[GVFinding] = []
	for result: Dictionary in results:
		every.append_array(result["findings"] as Array[GVFinding])
	if args.has("--accept-known"):
		print("%d finding(s) saved as known in %s" % [GVReport.save_known("level_audit", every), GVReport.known_path("level_audit")])
	if args.has("--new"):
		print("%d known finding(s) shown as notes; only new ones count" % GVReport.apply_known("level_audit", every))
		for result: Dictionary in results:
			result["grade"] = GVReport.grade(result["findings"] as Array[GVFinding], config.get("grading", {}) as Dictionary)
	var fail_grade: String = str(config.get("fail_grade", "C"))
	var failed: bool = false
	var rows: Array[Dictionary] = []
	for result: Dictionary in results:
		var findings: Array[GVFinding] = result["findings"]
		var row: Dictionary = result.duplicate()
		row["findings"] = GVReport.findings_to_array(findings)
		rows.append(row)
		failed = failed or str(result["grade"]) >= fail_grade
		print("  %s  %-16s %d fails, %d warns, %d notes  (navmesh %d polygons; looked at %s)" % [result["grade"], result["name"],
			GVReport.count(findings, GVFinding.FAIL), GVReport.count(findings, GVFinding.WARN), GVReport.count(findings, GVFinding.NOTE),
			result["polygons"], _looked_text(result["looked_at"] as Dictionary)])
		for f: GVFinding in findings:
			if f.level != GVFinding.NOTE:
				print("      %s %s (%s): %s" % [f.level, f.check, f.fixer, f.text])
	var out: String = GVConfig.arg(args, "--out", GVReport.default_out("level_audit"))
	GVReport.write_text(out, markdown(scene_path, results))
	# known_handled: --new regraded the areas here; core/postrun.py only adds the trend line.
	GVReport.write_json(out.get_basename() + ".json", {"scene": scene_path, "areas": rows, "count": rows.size(), "known_handled": true})
	GVReport.mark_last(out.get_basename() + ".json")
	print("level audit: %d areas in %.1f s -> %s" % [results.size(), (Time.get_ticks_msec() - started) / 1000.0, ProjectSettings.globalize_path(out)])
	print("LEVEL AUDIT FAILED (an area graded %s or worse)" % fail_grade if failed else "LEVEL AUDIT PASSED")
	get_tree().quit(1 if failed else 0)


static func _looked_text(looked: Dictionary) -> String:
	var parts: PackedStringArray = []
	for kind: Variant in looked:
		parts.append("%d %s" % [looked[kind], kind])
	return ", ".join(parts)


static func markdown(scene_path: String, results: Array[Dictionary]) -> String:
	var lines: PackedStringArray = ["# Level audit: `%s`" % scene_path, "", "| Area | Grade | Fails | Warns | Navmesh polygons | Looked at |", "|---|---|---|---|---|---|"]
	for result: Dictionary in results:
		var findings: Array[GVFinding] = result["findings"]
		lines.append("| %s | **%s** | %d | %d | %d | %s |" % [result["name"], result["grade"], GVReport.count(findings, GVFinding.FAIL),
			GVReport.count(findings, GVFinding.WARN), result["polygons"], _looked_text(result["looked_at"] as Dictionary)])
	for result: Dictionary in results:
		var findings: Array[GVFinding] = result["findings"]
		lines.append("")
		lines.append("## %s (%s)" % [result["name"], result["grade"]])
		if findings.is_empty():
			lines.append("No findings.")
			continue
		var by_fixer: Dictionary[String, PackedStringArray] = {}
		for f: GVFinding in findings:
			if not by_fixer.has(f.fixer):
				by_fixer[f.fixer] = PackedStringArray()
			by_fixer[f.fixer].append("- **%s** `%s` %s" % [f.level, f.check, f.text])
		for fixer: String in by_fixer:
			lines.append("")
			lines.append("Who fixes: **%s**" % fixer)
			lines.append_array(by_fixer[fixer])
	return "\n".join(lines) + "\n"
