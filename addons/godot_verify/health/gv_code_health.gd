class_name GVCodeHealth
extends RefCounted
## Code health checks the load check can't see:
## - signal connections saved in scenes whose signal or method no longer exists (they fail only when
##   the signal fires, or silently);
## - `$Path`, `%Unique` and get_node("Path") in a scene's scripts that point at nodes the scene doesn't
##   have (renamed or moved nodes);
## - files nothing refers to (scripts, scenes, resources, audio; images are left out by default since
##   models refer to them inside binary files);
## - files changed outside an owner's folders (`owners`, with --changed REF --owner NAME).
## Config: {"roots": ["res://"], "skip": ["res://addons"], "entry": ["res://tests/**"],
##          "dead_kinds": ["gd", "tscn", "tres", "res", "wav", "ogg", "mp3"],
##          "owners": {"player": ["player/**"], "shared": ["docs/**"]}}

const DEFAULT_KINDS: Array = ["gd", "tscn", "tres", "res", "wav", "ogg", "mp3"]

var config: Dictionary
var findings: Array[GVFinding] = []
var counts: Dictionary = {"scenes": 0, "connections": 0, "paths": 0, "files": 0, "changed": 0}


func _init(health_config: Dictionary) -> void:
	config = health_config


func roots() -> PackedStringArray:
	return PackedStringArray(config.get("roots", ["res://"]) as Array)


func skip() -> PackedStringArray:
	return PackedStringArray(config.get("skip", ["res://addons"]) as Array)


## Connections and node paths, scene by scene (instantiated without adding to the tree: only _init runs).
func check_scenes() -> void:
	for path: String in GVTool.files(roots(), ["*.tscn"], skip()):
		var scene: PackedScene = ResourceLoader.load(path, "PackedScene") as PackedScene
		if scene == null:
			continue
		var root: Node = scene.instantiate(PackedScene.GEN_EDIT_STATE_DISABLED)
		if root == null:
			continue
		counts["scenes"] = int(counts["scenes"]) + 1
		var map: Dictionary = GVProjectMap.read_scene(path)
		for item: Variant in map["connections"] as Array:
			var c: Dictionary = item as Dictionary
			counts["connections"] = int(counts["connections"]) + 1
			var from: Node = root.get_node_or_null(str(c["from"]))
			var to: Node = root.get_node_or_null(str(c["to"]))
			if from == null or to == null:
				findings.append(GVFinding.new("connection", GVFinding.FAIL, "code", "%s: connection %s.%s -> %s.%s(): node %s is gone" % [path, c["from"], c["signal"], c["to"], c["method"], c["from"] if from == null else c["to"]]))
			elif not from.has_signal(str(c["signal"])):
				findings.append(GVFinding.new("connection", GVFinding.FAIL, "code", "%s: %s has no signal '%s' (connected to %s() on %s)" % [path, c["from"], c["signal"], c["method"], c["to"]]))
			elif not to.has_method(str(c["method"])):
				findings.append(GVFinding.new("connection", GVFinding.FAIL, "code", "%s: %s.%s is connected to %s(), which %s doesn't have" % [path, c["from"], c["signal"], c["method"], c["to"]]))
		for node: Node in [root] + root.find_children("*", "", true, false):
			var script := node.get_script() as Script
			if script == null or script.resource_path.is_empty() or not script.resource_path.ends_with(".gd"):
				continue
			if node != root and node.owner != root:
				continue  # part of an instanced scene: checked in its own file
			check_node_paths(path, root, node, script.resource_path)
		root.free()


func check_node_paths(scene_path: String, root: Node, node: Node, script_path: String) -> void:
	var text: String = FileAccess.get_file_as_string(script_path)
	# $Path ends at a dot ($Sound.play()); quoted paths ($"Odd Name", get_node("...")) may hold spaces. A
	# get_node() called on another object (x.get_node(...)) is relative to that object: left out.
	var re := RegEx.create_from_string("(?<![.\\w])(?:\\$\"([^\"]+)\"|\\$([%A-Za-z0-9_/]+)|get_node(?:_or_null)?\\(\\s*\\^?\"([^\"]+)\")")
	var seen: Dictionary = {}
	for line: String in text.split("\n"):
		var code: String = line.get_slice("#", 0)
		for m: RegExMatch in re.search_all(code):
			var p: String = m.get_string(1) + m.get_string(2) + m.get_string(3)
			if p.begins_with("/") or p.begins_with("..") or seen.has(p) or p.is_empty():
				continue
			seen[p] = true
			counts["paths"] = int(counts["paths"]) + 1
			var target: Node = null
			if p.begins_with("%"):
				target = root.find_child(p.trim_prefix("%").get_slice("/", 0), true, false)
				if target != null and p.contains("/"):
					target = target.get_node_or_null(p.substr(p.find("/") + 1))
			else:
				target = node.get_node_or_null(p)
			if target == null and not line.contains("get_node_or_null"):
				findings.append(GVFinding.new("node_path", GVFinding.WARN, "code", "%s: %s (on %s) refers to '%s', which the scene doesn't have (renamed, moved, or added at runtime?)" % [scene_path, script_path.get_file(), root.get_path_to(node), p]))


## Files nothing refers to. `entry` globs (and the main scene and autoloads) count as used.
func check_dead_files() -> void:
	var kinds: Array = config.get("dead_kinds", DEFAULT_KINDS) as Array
	var globs: PackedStringArray = []
	for k: Variant in kinds:
		globs.append("*." + str(k))
	var candidates: PackedStringArray = GVTool.files(roots(), globs, skip())
	var texts: PackedStringArray = []
	for path: String in GVTool.files(PackedStringArray(["res://"]), ["*.gd", "*.tscn", "*.tres", "*.godot", "*.cfg", "*.json", "*.md"], PackedStringArray(["res://.godot"])):
		texts.append(FileAccess.get_file_as_string(path))
	texts.append(FileAccess.get_file_as_string("res://project.godot"))
	var all_text: String = "\n".join(texts)
	var entry: Array = (config.get("entry", ["res://tests/**"]) as Array).duplicate()
	entry.append(str(ProjectSettings.get_setting("application/run/main_scene", "")))
	for path: String in candidates:
		counts["files"] = int(counts["files"]) + 1
		if GVTool.matches(path, entry):
			continue
		var used: bool = all_text.count(path) > 0 and _referenced_elsewhere(path, all_text)
		if not used:
			var uid: int = ResourceLoader.get_resource_uid(path)
			if uid != ResourceUID.INVALID_ID and all_text.contains(ResourceUID.id_to_text(uid)):
				used = true
		if not used and path.ends_with(".gd"):
			var cls: String = GVProjectMap.read_script(path)["class"]
			if not cls.is_empty() and RegEx.create_from_string("\\b%s\\b" % cls).search_all(all_text).size() > 1:
				used = true
		if not used:
			findings.append(GVFinding.new("dead_file", GVFinding.NOTE, "code", "%s: nothing refers to it (loaded by a built-up path? add it to \"entry\")" % path))


## True if the path appears somewhere other than its own .uid/.import neighbours (the text pool only
## holds project text files, so any hit is a real reference).
static func _referenced_elsewhere(path: String, all_text: String) -> bool:
	return all_text.contains("\"%s\"" % path) or all_text.contains("'%s'" % path) or all_text.contains("(%s)" % path) or all_text.contains("`%s`" % path)


## Files changed since `ref` (plus untracked ones) that fall outside `owner`'s globs.
func check_owners(ref: String, owner_name: String) -> void:
	var owners: Dictionary = config.get("owners", {}) as Dictionary
	if not owners.has(owner_name):
		findings.append(GVFinding.new("owners", GVFinding.FAIL, "", "no owner '%s' in the config (have: %s)" % [owner_name, ", ".join(PackedStringArray(owners.keys()))]))
		return
	var dir: String = ProjectSettings.globalize_path("res://")
	var changed: PackedStringArray = []
	for git_args: Array in [["diff", "--name-only", ref], ["ls-files", "--others", "--exclude-standard"]]:
		var output: Array = []
		var full: PackedStringArray = ["-C", dir]
		full.append_array(PackedStringArray(git_args))
		if OS.execute("git", full, output) != 0:
			findings.append(GVFinding.new("owners", GVFinding.FAIL, "", "git %s failed: %s" % [" ".join(PackedStringArray(git_args)), str(output[0]).strip_edges() if not output.is_empty() else ""]))
			return
		for line: String in str(output[0]).split("\n", false):
			changed.append("res://" + line.strip_edges())
	var mine: Array = owners[owner_name] as Array
	var shared: Array = owners.get("shared", []) as Array
	for path: String in changed:
		counts["changed"] = int(counts["changed"]) + 1
		if GVTool.matches(path, mine) or GVTool.matches(path, shared):
			continue
		var other: String = ""
		for name: Variant in owners:
			if str(name) != owner_name and str(name) != "shared" and GVTool.matches(path, owners[name] as Array):
				other = str(name)
		findings.append(GVFinding.new("owners", GVFinding.FAIL, owner_name, "%s changed outside %s's folders%s" % [path, owner_name, (" (owned by %s)" % other) if not other.is_empty() else ""]))
