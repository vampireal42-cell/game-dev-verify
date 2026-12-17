extends GVTool
## TileSet check (see GVTilesetCheck):
##   godot --headless --path . res://addons/game_dev_verify/tileset/tileset_check.tscn -- --config res://tiles.json [--out FILE.md]


func tool_name() -> String:
	return "tiles"


func run_tool() -> Dictionary:
	await get_tree().process_frame
	var checker := GVTilesetCheck.new(config)
	checker.run()
	return {"count": checker.count, "findings": checker.findings, "lines": checker.lines,
		"looked_at": "Looked at %d tile(s) in %d TileSet(s)." % [checker.count, (config.get("tilesets", []) as Array).size()]}
