class_name GVProjectMap
extends RefCounted
## A map of the project for agents to read before guessing names: every script (class, base, signals,
## public functions, exports, constants), scene (root, script, instanced scenes, groups, connections),
## autoload, input action and group. Read from the files as text, so nothing runs.

const SCRIPT_RE: String = "^(?:static\\s+)?func\\s+([A-Za-z]\\w*)\\s*\\(([^)]*)\\)\\s*(?:->\\s*([\\w\\[\\]., ]+))?"


static func scan(roots: PackedStringArray, skip: PackedStringArray) -> Dictionary:
	var scripts: Array[Dictionary] = []
	for path: String in GVTool.files(roots, ["*.gd"], skip):
		scripts.append(read_script(path))
	var scenes: Array[Dictionary] = []
	for path: String in GVTool.files(roots, ["*.tscn"], skip):
		scenes.append(read_scene(path))
	var autoloads: Dictionary = {}
	var actions: PackedStringArray = []
	for prop: Dictionary in ProjectSettings.get_property_list():
		var name: String = str(prop["name"])
		if name.begins_with("autoload/"):
			autoloads[name.trim_prefix("autoload/")] = str(ProjectSettings.get_setting(name)).trim_prefix("*")
		elif name.begins_with("input/") and not name.begins_with("input/ui_"):
			actions.append(name.trim_prefix("input/"))
	var groups: Dictionary = {}
	for s: Dictionary in scripts:
		for g: String in s["groups"] as PackedStringArray:
			groups[g] = true
	for s: Dictionary in scenes:
		for g: String in s["groups"] as PackedStringArray:
			groups[g] = true
	var group_list: PackedStringArray = []
	for g: Variant in groups:
		group_list.append(str(g))
	group_list.sort()
	return {"scripts": scripts, "scenes": scenes, "autoloads": autoloads, "actions": actions, "groups": group_list,
		"main_scene": str(ProjectSettings.get_setting("application/run/main_scene", ""))}


static func read_script(path: String) -> Dictionary:
	var text: String = FileAccess.get_file_as_string(path)
	var out: Dictionary = {"path": path, "class": "", "extends": "", "doc": ""}
	# Packed arrays are values: build them locally and store them at the end.
	var signals: PackedStringArray = []
	var funcs: PackedStringArray = []
	var exports: PackedStringArray = []
	var consts: PackedStringArray = []
	var groups: PackedStringArray = []
	var func_re := RegEx.create_from_string(SCRIPT_RE)
	var group_re := RegEx.create_from_string("add_to_group\\(\\s*[&]?\"([^\"]+)\"")
	var lines: PackedStringArray = text.split("\n")
	for i: int in lines.size():
		var line: String = lines[i]
		if line.begins_with("class_name "):
			out["class"] = line.trim_prefix("class_name ").get_slice(" ", 0).strip_edges()
		elif line.begins_with("extends "):
			out["extends"] = line.trim_prefix("extends ").strip_edges()
			if i + 1 < lines.size() and lines[i + 1].begins_with("##") and str(out["doc"]).is_empty():
				out["doc"] = lines[i + 1].trim_prefix("##").strip_edges()
		elif line.begins_with("signal "):
			signals.append(line.trim_prefix("signal ").strip_edges())
		elif line.begins_with("@export"):
			var at: int = line.find("var ")
			if at >= 0:
				exports.append(line.substr(at + 4).get_slice("=", 0).strip_edges())
		elif line.begins_with("const ") and line.length() > 6 and line[6] == line[6].to_upper():
			consts.append(line.trim_prefix("const ").get_slice("=", 0).get_slice(":", 0).strip_edges())
		else:
			var m: RegExMatch = func_re.search(line)
			if m != null and not m.get_string(1).begins_with("_"):
				var ret: String = m.get_string(3).strip_edges()
				funcs.append("%s%s(%s)%s" % ["static " if line.begins_with("static") else "", m.get_string(1),
					m.get_string(2).strip_edges(), (" -> " + ret) if not ret.is_empty() else ""])
		for g: RegExMatch in group_re.search_all(line):
			groups.append(g.get_string(1))
	out.merge({"signals": signals, "funcs": funcs, "exports": exports, "consts": consts, "groups": groups})
	return out


## A scene's root, script, instanced scenes, groups and signal connections, from the .tscn text.
static func read_scene(path: String) -> Dictionary:
	var text: String = FileAccess.get_file_as_string(path)
	var ext: Dictionary = {}
	var ext_re := RegEx.create_from_string("\\[ext_resource[^\\]]*?type=\"([^\"]+)\"[^\\]]*?path=\"([^\"]+)\"[^\\]]*?id=\"([^\"]+)\"")
	for m: RegExMatch in ext_re.search_all(text):
		ext[m.get_string(3)] = {"type": m.get_string(1), "path": m.get_string(2)}
	var out: Dictionary = {"path": path, "root": "", "root_type": "", "script": "", "connections": [], "nodes": 0}
	var instances: PackedStringArray = []
	var groups: PackedStringArray = []
	var node_re := RegEx.create_from_string("^\\[node name=\"([^\"]+)\"(?: type=\"([^\"]+)\")?(?: parent=\"([^\"]*)\")?(?: instance=ExtResource\\(\"([^\"]+)\"\\))?([^\\]]*)\\]")
	var conn_re := RegEx.create_from_string("^\\[connection signal=\"([^\"]+)\" from=\"([^\"]*)\" to=\"([^\"]*)\" method=\"([^\"]+)\"")
	var group_re := RegEx.create_from_string("groups=\\[([^\\]]*)\\]")
	var in_root: bool = false
	for line: String in text.split("\n"):
		var m: RegExMatch = node_re.search(line)
		if m != null:
			out["nodes"] = int(out["nodes"]) + 1
			var root: bool = line.find(" parent=") < 0
			in_root = root
			if root:
				out["root"] = m.get_string(1)
				out["root_type"] = m.get_string(2)
			if not m.get_string(4).is_empty() and ext.has(m.get_string(4)):
				instances.append(str((ext[m.get_string(4)] as Dictionary)["path"]))
				if root:
					out["root_type"] = "instance of " + str((ext[m.get_string(4)] as Dictionary)["path"])
			var g: RegExMatch = group_re.search(line)
			if g != null:
				for name: String in g.get_string(1).split(","):
					var clean: String = name.strip_edges().trim_prefix("&").trim_prefix("\"").trim_suffix("\"")
					if not clean.is_empty():
						groups.append(clean)
			continue
		if in_root and line.begins_with("script = ExtResource("):
			var id: String = line.get_slice("\"", 1)
			if ext.has(id):
				out["script"] = str((ext[id] as Dictionary)["path"])
		var c: RegExMatch = conn_re.search(line)
		if c != null:
			(out["connections"] as Array).append({"signal": c.get_string(1), "from": c.get_string(2), "to": c.get_string(3), "method": c.get_string(4)})
	out["instances"] = instances
	out["groups"] = groups
	return out


## The map as compact markdown: what an agent reads.
static func markdown(map: Dictionary) -> String:
	var md: PackedStringArray = ["# Project map", "", "Generated by game-dev-verify (`map`). Read this before guessing a class, signal, node or action name.", ""]
	md.append("Main scene: `%s`" % map["main_scene"])
	md.append("")
	md.append("## Autoloads")
	var autoloads: Dictionary = map["autoloads"] as Dictionary
	for name: Variant in autoloads:
		md.append("- `%s` = `%s`" % [name, autoloads[name]])
	if autoloads.is_empty():
		md.append("- (none)")
	md.append("")
	md.append("## Input actions")
	md.append(", ".join(Array(map["actions"] as PackedStringArray).map(func(a: Variant) -> String: return "`%s`" % a)) if not (map["actions"] as PackedStringArray).is_empty() else "(none besides ui_*)")
	md.append("")
	md.append("## Groups")
	md.append(", ".join(Array(map["groups"] as PackedStringArray).map(func(a: Variant) -> String: return "`%s`" % a)) if not (map["groups"] as PackedStringArray).is_empty() else "(none)")
	md.append("")
	md.append("## Scripts")
	for s: Dictionary in map["scripts"] as Array[Dictionary]:
		var head: String = "### `%s`" % s["path"]
		if not str(s["class"]).is_empty():
			head += " class `%s`" % s["class"]
		md.append(head + (" extends `%s`" % s["extends"] if not str(s["extends"]).is_empty() else ""))
		if not str(s["doc"]).is_empty():
			md.append(str(s["doc"]))
		for key: String in ["signals", "exports", "consts", "funcs"]:
			var items: PackedStringArray = s[key] as PackedStringArray
			if not items.is_empty():
				md.append("- %s: %s" % [key, "; ".join(items)])
		md.append("")
	md.append("## Scenes")
	for s: Dictionary in map["scenes"] as Array[Dictionary]:
		md.append("### `%s`" % s["path"])
		md.append("- root `%s` (%s)%s, %d nodes" % [s["root"], s["root_type"], (" script `%s`" % s["script"]) if not str(s["script"]).is_empty() else "", s["nodes"]])
		if not (s["instances"] as PackedStringArray).is_empty():
			md.append("- instances: %s" % ", ".join(s["instances"] as PackedStringArray))
		if not (s["groups"] as PackedStringArray).is_empty():
			md.append("- groups: %s" % ", ".join(s["groups"] as PackedStringArray))
		for c: Variant in s["connections"] as Array:
			var conn: Dictionary = c as Dictionary
			md.append("- connects `%s`.%s -> `%s`.%s()" % [conn["from"], conn["signal"], conn["to"], conn["method"]])
		md.append("")
	return "\n".join(md) + "\n"
