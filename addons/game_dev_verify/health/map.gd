extends GVTool
## Project map for agents (see GVProjectMap):
##   godot --headless --path . res://addons/game_dev_verify/health/map.tscn -- [--root res://] [--skip res://addons] [--out FILE.md]
## Writes the map as markdown (default res://PROJECT_MAP.md, meant to be committed and read by agents)
## and as JSON beside it.


func tool_name() -> String:
	return "map"


func needs_config() -> bool:
	return false


## The map itself goes to --out; the short run report goes to user://.
func report_path() -> String:
	return GVReport.default_out("map_run")


func run_tool() -> Dictionary:
	await get_tree().process_frame
	var roots: PackedStringArray = GVConfig.arg_list(args, "--root")
	if roots.is_empty():
		roots.append("res://")
	var skips: PackedStringArray = GVConfig.arg_list(args, "--skip")
	if skips.is_empty():
		skips.append("res://addons")
	var map: Dictionary = GVProjectMap.scan(roots, skips)
	var out: String = GVConfig.arg(args, "--out", "res://PROJECT_MAP.md")
	GVReport.write_text(out, GVProjectMap.markdown(map))
	GVReport.write_json(out.get_basename() + ".json", map)
	print("map: -> %s" % ProjectSettings.globalize_path(out))
	var scripts: int = (map["scripts"] as Array).size()
	var scenes: int = (map["scenes"] as Array).size()
	return {"count": scripts + scenes, "looked_at": "Looked at %d scripts and %d scenes; %d autoloads, %d input actions, %d groups." % [scripts, scenes,
		(map["autoloads"] as Dictionary).size(), (map["actions"] as PackedStringArray).size(), (map["groups"] as PackedStringArray).size()]}
