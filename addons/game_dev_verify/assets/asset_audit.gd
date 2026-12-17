extends GVTool
## Asset audit (see GVAssetAudit):
##   godot --headless --path . res://addons/game_dev_verify/assets/asset_audit.tscn -- --config res://assets.json [--out FILE.md]


func tool_name() -> String:
	return "assets"


func run_tool() -> Dictionary:
	var audit := GVAssetAudit.new(config, self)
	await audit.run()
	var c: Dictionary = audit.counts
	return {"count": int(c["models"]) + int(c["textures"]), "findings": audit.findings, "lines": audit.lines,
		"data": {"ai_tools": audit.ai_tools},
		"looked_at": "Looked at %d model(s) and %d texture(s); %d asset(s) credited." % [c["models"], c["textures"], c["credited"]]}
