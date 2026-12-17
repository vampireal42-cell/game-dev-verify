extends Node3D
## Checks every kit piece listed by a config (see GVPieceCheck for the config format) and writes a
## markdown report and a JSON file. Headless:
##   godot --headless --path . res://addons/game_dev_verify/piece_check/piece_check.tscn -- --config res://pieces.json
## Options: --only NAME (pieces whose name starts with it), --out FILE.md (default
## user://piece_check.md; the JSON goes next to it). Exit 0 = no faults, 1 = faults, 2 = could not run.
## The config's "pieces" lists folders (every .tscn in them) and/or single .tscn files.


func _ready() -> void:
	_run.call_deferred()


func _run() -> void:
	var args: PackedStringArray = OS.get_cmdline_user_args()
	var errors: PackedStringArray = []
	var config_path: String = GVConfig.arg(args, "--config")
	var config: Dictionary = GVConfig.load_json(config_path, errors) if not config_path.is_empty() else {}
	if config_path.is_empty():
		errors.append("--config is required")
	var paths: PackedStringArray = piece_paths(config, GVConfig.arg(args, "--only"), errors)
	if not errors.is_empty():
		for e: String in errors:
			printerr("  ", e)
		print("PIECE CHECK NOT RUN")
		get_tree().quit(2)
		return
	var out: String = GVConfig.arg(args, "--out", GVReport.default_out("piece_check"))
	var checker := GVPieceCheck.new(config, self)
	var results: Array[Dictionary] = []
	var faults: int = 0
	var with_rule: int = 0
	for path: String in paths:
		var result: Dictionary = await checker.check(path)
		results.append(result)
		faults += (result["faults"] as PackedStringArray).size()
		with_rule += 1 if bool(result["rule"]) else 0
	var looked: String = "Looked at %d pieces (%d with a rule, %d structure and z-fighting only)." % [paths.size(), with_rule, paths.size() - with_rule]
	GVReport.write_text(out, markdown(results, looked))
	GVReport.write_json(out.get_basename() + ".json", {"pieces": results, "faults": faults})
	for result: Dictionary in results:
		var piece_faults: PackedStringArray = result["faults"]
		print("  %s %s%s" % ["ok  " if piece_faults.is_empty() else "FAIL", result["name"], "" if piece_faults.is_empty() else ": " + "; ".join(piece_faults)])
	print(looked)
	print("piece check: %d pieces, %d faults -> %s" % [paths.size(), faults, ProjectSettings.globalize_path(out)])
	if paths.is_empty():
		print("PIECE CHECK NOT RUN: no pieces matched")
		get_tree().quit(2)
		return
	print("PIECE CHECK PASSED" if faults == 0 else "PIECE CHECK FAILED")
	get_tree().quit(0 if faults == 0 else 1)


## The .tscn files the config lists, sorted, filtered by name prefix.
static func piece_paths(config: Dictionary, only: String, errors: PackedStringArray) -> PackedStringArray:
	var out: PackedStringArray = []
	for item: Variant in config.get("pieces", []) as Array:
		var entry: String = str(item)
		if entry.ends_with(".tscn"):
			if ResourceLoader.exists(entry):
				out.append(entry)
			else:
				errors.append("piece not found: %s" % entry)
			continue
		if not DirAccess.dir_exists_absolute(entry):
			errors.append("pieces folder not found: %s" % entry)
			continue
		var files: PackedStringArray = DirAccess.get_files_at(entry)
		files.sort()
		for file: String in files:
			if file.ends_with(".tscn"):
				out.append(entry.path_join(file))
	if not only.is_empty():
		var kept: PackedStringArray = []
		for path: String in out:
			if path.get_file().begins_with(only):
				kept.append(path)
		out = kept
	return out


static func markdown(results: Array[Dictionary], looked: String) -> String:
	var lines: PackedStringArray = ["# Piece check", "", looked, ""]
	var faults: int = 0
	for result: Dictionary in results:
		var piece_faults: PackedStringArray = result["faults"]
		var notes: PackedStringArray = result["notes"]
		var tail: String = (" · " + "; ".join(notes)) if not notes.is_empty() else ""
		faults += piece_faults.size()
		if piece_faults.is_empty():
			lines.append("- ✅ `%s`%s" % [result["name"], tail])
		else:
			lines.append("- ❌ `%s`: %s%s" % [result["name"], "; ".join(piece_faults), tail])
	lines.append("")
	lines.append("**%d pieces, %d faults.**" % [results.size(), faults])
	return "\n".join(lines) + "\n"
