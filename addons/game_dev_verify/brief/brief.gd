extends GVTool
## Grades a design brief (see GVBrief):
##   godot --headless --path . res://addons/game_dev_verify/brief/brief.tscn -- --brief res://docs/brief.md [--seconds 300] [--out FILE.md]
## Exit 0 = every tagged line is built; 1 = something is broken or missing; 2 = no tagged lines.


func tool_name() -> String:
	return "brief"


func needs_config() -> bool:
	return false


func run_tool() -> Dictionary:
	await get_tree().process_frame
	var path: String = GVConfig.arg(args, "--brief", str(config.get("brief", "")))
	if path.is_empty() or not FileAccess.file_exists(path):
		return {"error": "brief not found: '%s' (--brief res://docs/brief.md)" % path}
	var brief := GVBrief.new()
	brief.items = GVBrief.parse(FileAccess.get_file_as_string(path))
	brief.run_all(int(GVConfig.arg(args, "--seconds", str(config.get("seconds", 300)))))
	brief.grade()
	var findings: Array[GVFinding] = []
	var lines: PackedStringArray = []
	var tally: Dictionary = {"built": 0, "broken": 0, "missing": 0, "unchecked": 0}
	for item: Dictionary in brief.items:
		var g: String = str(item["grade"])
		tally[g] = int(tally[g]) + 1
		lines.append("%-9s L%-4d %s" % [g.to_upper(), item["line"], item["text"]])
		if g != "built":
			lines.append("               %s" % item["why"])
		if g == "broken" or g == "missing":
			findings.append(GVFinding.new("brief_" + g, GVFinding.FAIL, "", "line %d \"%s\": %s" % [item["line"], item["text"], item["why"]]))
		elif g == "unchecked":
			findings.append(GVFinding.new("brief_unchecked", GVFinding.NOTE, "", "line %d \"%s\": no gv tag; judge it by eye (gv-eyes) or tag it" % [item["line"], item["text"]]))
	var tagged: int = int(tally["built"]) + int(tally["broken"]) + int(tally["missing"])
	lines.append("%d built, %d broken, %d missing, %d unchecked (%d check run(s))" % [tally["built"], tally["broken"], tally["missing"], tally["unchecked"], brief.runs.size()])
	return {"count": tagged, "findings": findings, "lines": lines, "data": {"brief": path, "lines": brief.items, "tally": tally},
		"looked_at": "Looked at %s: %d line(s), %d tagged, %d check run(s)." % [path, brief.items.size(), tagged, brief.runs.size()]}
