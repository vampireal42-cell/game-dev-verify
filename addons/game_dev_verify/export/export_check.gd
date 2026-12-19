extends GVTool
## Export check: gv.sh export [CONFIG] [--build PRESET]
##   export_no_presets   no export_presets.cfg: nothing can be exported                            FAIL
##   export_no_templates the export templates for this Godot version aren't installed               WARN
##   export_no_path      a preset has no export path                                                NOTE
##   export_excluded     a scene the game uses depends on a file the preset's exclude_filter drops  FAIL
##   export_data_missing code opens a non-resource file (json, txt, csv, cfg...) that doesn't exist  FAIL
##   export_data_left    ... or that exists but the preset's include_filter doesn't ship            FAIL
##   export_failed       --build: the real export failed or wrote nothing                           FAIL
## Config (verify/export.json, all optional):
##   {"presets": "res://export_presets.cfg", "scan": ["res://"], "skip": ["res://addons"],
##    "main_scene": "res://main.tscn" (default: the project's), "only": ["Windows Desktop"],
##    "templates": false (this machine checks the export, never builds it: no export_no_templates)}

const DATA := "res://[A-Za-z0-9_\\-/\\. ]+\\.(?:json|txt|csv|cfg|ini|md|dat|bin|yaml|yml|xml|db)"


func tool_name() -> String:
	return "export"


func needs_config() -> bool:
	return false


func run_tool() -> Dictionary:
	await get_tree().process_frame
	var path: String = str(config.get("presets", "res://export_presets.cfg"))
	var presets: Array[Dictionary] = read_presets(path)
	var findings: Array[GVFinding] = []
	var lines: PackedStringArray = []
	if presets.is_empty():
		findings.append(GVFinding.new("export_no_presets", GVFinding.FAIL, "build", "%s has no export presets: add one in Project > Export (it is safe to commit; keep credentials out)" % path))
		return {"count": 1, "findings": findings, "lines": lines, "looked_at": "Looked at %s." % path}
	var tpl: String = templates_dir()
	if tpl.is_empty() and bool(config.get("templates", true)):
		findings.append(GVFinding.new("export_no_templates", GVFinding.WARN, "build", "no export templates for Godot %s on this machine (Editor > Manage Export Templates); CI needs them too" % version_dir()))
	var main: String = str(config.get("main_scene", ProjectSettings.get_setting("application/run/main_scene", "")))
	var deps: PackedStringArray = dependencies(main) if not main.is_empty() else PackedStringArray()
	var scan: PackedStringArray = PackedStringArray(config.get("scan", ["res://"]) as Array)
	var skip: PackedStringArray = PackedStringArray(config.get("skip", ["res://addons"]) as Array)
	var data: Dictionary = data_files(GVTool.files(scan, PackedStringArray(["*.gd", "*.cs"]), skip))
	findings.append_array(missing_data(data))
	for preset: Dictionary in presets:
		if config.has("only") and not GVAnimCheck._any_match(str(preset["name"]), config["only"] as Array):
			continue
		var res: Array[GVFinding] = check_preset(preset, deps, data)
		findings.append_array(res)
		lines.append("%-22s %-18s %d finding(s)" % [preset["name"], preset["platform"], res.size()])
	var build: String = GVConfig.arg(args, "--build")
	if not build.is_empty():
		findings.append_array(run_export(build, presets))
	return {"count": presets.size(), "findings": findings, "lines": lines,
		"looked_at": "Looked at %d preset(s), %d file(s) the main scene uses, %d data file(s) the code opens." % [presets.size(), deps.size(), data.size()]}


static func read_presets(path: String) -> Array[Dictionary]:
	var out: Array[Dictionary] = []
	var cfg := ConfigFile.new()
	if cfg.load(path) != OK:
		return out
	for section: String in cfg.get_sections():
		if section.begins_with("preset.") and not section.ends_with(".options"):
			out.append({"name": cfg.get_value(section, "name", section), "platform": cfg.get_value(section, "platform", ""),
				"filter": cfg.get_value(section, "export_filter", "all_resources"),
				"include": _globs(str(cfg.get_value(section, "include_filter", ""))),
				"exclude": _globs(str(cfg.get_value(section, "exclude_filter", ""))),
				"path": cfg.get_value(section, "export_path", "")})
	return out


static func _globs(text: String) -> PackedStringArray:
	var out: PackedStringArray = []
	for g: String in text.split(",", false):
		if not g.strip_edges().is_empty():
			out.append(g.strip_edges())
	return out


## A filter like "*.json, data/*" matches the file name or the path under res://.
static func filtered(path: String, globs: PackedStringArray) -> bool:
	var rel: String = path.trim_prefix("res://")
	for g: String in globs:
		var gg: String = g.trim_prefix("res://")
		if rel.matchn(gg) or path.get_file().matchn(gg) or rel.matchn(gg.trim_prefix("/")):
			return true
	return false


static func version_dir() -> String:
	var v: Dictionary = Engine.get_version_info()
	var num: String = "%d.%d" % [v["major"], v["minor"]] + (".%d" % v["patch"] if int(v["patch"]) > 0 else "")
	return "%s.%s" % [num, v["status"]]


static func templates_dir() -> String:
	var bases: PackedStringArray = [OS.get_data_dir().path_join("Godot"), OS.get_data_dir().path_join("godot"),
		OS.get_environment("HOME").path_join(".local/share/godot"), OS.get_environment("HOME").path_join("Library/Application Support/Godot")]
	for b: String in bases:
		var d: String = b.path_join("export_templates").path_join(version_dir())
		if DirAccess.dir_exists_absolute(d):
			return d
	return ""


## Every file the scene pulls in, through its dependencies' dependencies.
static func dependencies(scene: String) -> PackedStringArray:
	var seen: PackedStringArray = []
	var todo: PackedStringArray = [scene]
	while not todo.is_empty():
		var p: String = todo[todo.size() - 1]
		todo.remove_at(todo.size() - 1)
		if seen.has(p):
			continue
		seen.append(p)
		for d: String in ResourceLoader.get_dependencies(p):
			var dep: String = d.get_slice("::", 2) if d.contains("::") else d
			if dep.begins_with("uid://"):
				dep = ResourceUID.get_id_path(ResourceUID.text_to_id(dep)) if ResourceUID.has_id(ResourceUID.text_to_id(dep)) else ""
			if not dep.is_empty() and not seen.has(dep):
				todo.append(dep)
	return seen


## "res://x.json" -> "where.gd:line", for non-resource files named in code.
static func data_files(scripts: PackedStringArray) -> Dictionary:
	var out: Dictionary = {}
	var re := RegEx.create_from_string(DATA)
	for s: String in scripts:
		var text: String = FileAccess.get_file_as_string(s)
		for m: RegExMatch in re.search_all(text):
			if not out.has(m.get_string()):
				out[m.get_string()] = "%s:%d" % [s, text.substr(0, m.get_start()).count("\n") + 1]
	return out


static func missing_data(data: Dictionary) -> Array[GVFinding]:
	var out: Array[GVFinding] = []
	for f: Variant in data:
		if not FileAccess.file_exists(str(f)):
			out.append(GVFinding.new("export_data_missing", GVFinding.FAIL, "build", "%s opens %s, which doesn't exist" % [data[f], f]).on(str(f)))
	return out


static func check_preset(preset: Dictionary, deps: PackedStringArray, data: Dictionary) -> Array[GVFinding]:
	var out: Array[GVFinding] = []
	var name: String = str(preset["name"])
	if str(preset["path"]).is_empty():
		out.append(GVFinding.new("export_no_path", GVFinding.NOTE, "build", "%s has no export path; command-line exports need one" % name).on(name))
	for d: String in deps:
		if filtered(d, preset["exclude"] as PackedStringArray):
			out.append(GVFinding.new("export_excluded", GVFinding.FAIL, "build", "%s: the main scene needs %s, but the exclude filter drops it" % [name, d]).on(d))
	for f: Variant in data:
		var file: String = str(f)
		if not FileAccess.file_exists(file):
			continue  # reported once, by missing_data()
		if not filtered(file, preset["include"] as PackedStringArray) or filtered(file, preset["exclude"] as PackedStringArray):
			out.append(GVFinding.new("export_data_left", GVFinding.FAIL, "build", "%s: %s (opened at %s) isn't a resource, so the export leaves it out unless the include filter names it (add \"*.%s\")" % [
				name, file, data[f], file.get_extension()]).on(file))
	return out


func run_export(preset: String, presets: Array[Dictionary]) -> Array[GVFinding]:
	var out: Array[GVFinding] = []
	if not presets.any(func(p: Dictionary) -> bool: return p["name"] == preset):
		out.append(GVFinding.new("export_failed", GVFinding.FAIL, "build", "no preset named '%s' in export_presets.cfg" % preset).on(preset))
		return out
	var dir: String = ProjectSettings.globalize_path("user://gv_export")
	DirAccess.make_dir_recursive_absolute(dir)
	for old: String in DirAccess.get_files_at(dir):
		DirAccess.remove_absolute(dir.path_join(old))
	var exe: String = "game.exe" if presets.any(func(p: Dictionary) -> bool: return p["name"] == preset and str(p["platform"]).begins_with("Windows")) else "game"
	var target: String = dir.path_join(exe)
	var log: Array = []
	var code: int = OS.execute(OS.get_executable_path(), ["--headless", "--path", ProjectSettings.globalize_path("res://"), "--export-release", preset, target], log, true)
	var size: int = 0
	for f: String in DirAccess.get_files_at(dir):
		var fa := FileAccess.open(dir.path_join(f), FileAccess.READ)
		if fa != null:
			size += fa.get_length()
	print("  export %s: exit %d, %d bytes in %s" % [preset, code, size, dir])
	if code != 0 or size == 0:
		var errors: PackedStringArray = []
		for line: String in (str(log[0]) if not log.is_empty() else "").split("\n"):
			if line.contains("ERROR") or line.contains("error:"):
				errors.append(line.strip_edges())
		out.append(GVFinding.new("export_failed", GVFinding.FAIL, "build", "exporting '%s' failed (exit %d, %d bytes)%s" % [preset, code, size, (": " + " | ".join(errors.slice(0, 3))) if not errors.is_empty() else ""]).on(preset))
	return out
