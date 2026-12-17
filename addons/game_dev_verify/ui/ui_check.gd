extends GVTool
## UI check (see GVUICheck):
##   godot --headless --path . res://addons/game_dev_verify/ui/ui_check.tscn -- --config res://ui.json [--out FILE.md]


func tool_name() -> String:
	return "ui"


func run_tool() -> Dictionary:
	var checker := GVUICheck.new(config, self)
	await checker.run()
	return {"count": checker.count, "findings": checker.findings, "lines": checker.lines,
		"looked_at": "Looked at %d screen(s) at %d size(s), plus longer text at the smallest." % [checker.count, (config.get("sizes", [1, 2, 3, 4]) as Array).size()]}
