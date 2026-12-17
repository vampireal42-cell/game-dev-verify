extends GVTool
## Code health (see GVCodeHealth): broken scene connections, broken node paths in scripts, unreferenced
## files, and, with --changed REF --owner NAME, files changed outside an owner's folders.
##   godot --headless --path . res://addons/game_dev_verify/health/health.tscn -- [--config FILE] [--changed REF --owner NAME] [--out FILE.md]


func tool_name() -> String:
	return "health"


func needs_config() -> bool:
	return false


func run_tool() -> Dictionary:
	await get_tree().process_frame
	var health := GVCodeHealth.new(config)
	health.check_scenes()
	if config.get("dead_files", true):
		health.check_dead_files()
	var owner_name: String = GVConfig.arg(args, "--owner")
	if not owner_name.is_empty():
		health.check_owners(GVConfig.arg(args, "--changed", "HEAD"), owner_name)
	var c: Dictionary = health.counts
	return {"count": int(c["scenes"]) + int(c["files"]) + int(c["changed"]), "findings": health.findings,
		"looked_at": "Looked at %d scenes (%d connections, %d node paths), %d files for references%s." % [c["scenes"], c["connections"], c["paths"], c["files"],
			(", %d changed files for owner %s" % [c["changed"], owner_name]) if not owner_name.is_empty() else ""]}
