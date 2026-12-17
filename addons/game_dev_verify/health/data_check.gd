extends GVTool
## Data check (see GVDataCheck):
##   godot --headless --path . res://addons/game_dev_verify/health/data_check.tscn -- --config res://data.json [--out FILE.md]


func tool_name() -> String:
	return "data"


func run_tool() -> Dictionary:
	await get_tree().process_frame
	var checker := GVDataCheck.new()
	checker.check(config)
	return {"count": checker.count, "findings": checker.findings, "lines": checker.tables,
		"looked_at": "Looked at %d data file(s) in %d set(s)." % [checker.count, (config.get("sets", []) as Array).size()]}
