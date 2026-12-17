class_name GVLoadCheck
extends RefCounted
## Loads scripts, scenes and resources and reports any that fail or raise engine errors. Also works
## out which files to check when only some changed: the changed files plus everything that uses them.

const CHECKED_EXTENSIONS: PackedStringArray = ["gd", "tscn", "scn", "tres", "res"]
## Text formats whose dependencies ResourceLoader can list without loading them.
const DEPENDENCY_EXTENSIONS: PackedStringArray = ["tscn", "scn", "tres", "res"]


## Every checkable file under `root`, skipping folders in `skips` (res:// paths), folders with a
## .gdignore, folders with a .gv-load-skip file (broken on purpose, loaded only by the tests that use
## them), and folders starting with a dot.
static func collect(root: String, skips: PackedStringArray, out: PackedStringArray, extensions: PackedStringArray = CHECKED_EXTENSIONS) -> void:
	var trimmed: String = root.trim_suffix("/") if root != "res://" else root
	for skip: String in skips:
		if trimmed == skip.trim_suffix("/"):
			return
	if FileAccess.file_exists(root.path_join(".gdignore")) or FileAccess.file_exists(root.path_join(".gv-load-skip")):
		return
	for file: String in DirAccess.get_files_at(root):
		if file.get_extension() in extensions:
			out.append(root.path_join(file))
	for sub: String in DirAccess.get_directories_at(root):
		if not sub.begins_with("."):
			collect(root.path_join(sub), skips, out, extensions)


## Loads one file (and instances it if it is a scene). Empty string if fine, else the problem.
static func check_path(path: String) -> String:
	if not ResourceLoader.exists(path):
		return "%s: does not exist" % path
	var resource: Resource = ResourceLoader.load(path)
	if resource == null:
		return "%s: failed to load" % path
	var script := resource as Script
	if script != null and not script.can_instantiate() and not _is_abstract_ok(script):
		return "%s: script has errors and cannot be used" % path
	var scene := resource as PackedScene
	if scene != null:
		if not scene.can_instantiate():
			return "%s: scene cannot be instantiated" % path
		var node: Node = scene.instantiate()
		if node == null:
			return "%s: instantiate() returned null" % path
		node.free()
	return ""


## Checks every path and returns the problems, engine errors included (one line each).
static func check_paths(paths: PackedStringArray) -> PackedStringArray:
	var collector := GVErrorCollector.new()
	OS.add_logger(collector)
	var failures: PackedStringArray = []
	for path: String in paths:
		var problem: String = check_path(path)
		if not problem.is_empty():
			failures.append(problem)
	OS.remove_logger(collector)
	failures.append_array(collector.take())
	return failures


## The res:// paths changed since a git ref (committed, staged, unstaged, and new untracked files),
## for the project at res://. Deleted files are included: what used them must be checked.
## On a git problem returns [] and appends the reason to `errors`.
static func changed_since(ref: String, errors: PackedStringArray) -> PackedStringArray:
	var project: String = ProjectSettings.globalize_path("res://")
	var out: PackedStringArray = []
	var listed: Array = []
	var code: int = OS.execute("git", ["-C", project, "diff", "--name-only", "--relative", ref, "--"], listed, true)
	if code != 0:
		errors.append("git diff against %s failed: %s" % [ref, "".join(listed).strip_edges()])
		return out
	var untracked: Array = []
	code = OS.execute("git", ["-C", project, "ls-files", "--others", "--exclude-standard"], untracked, true)
	if code != 0:
		errors.append("git ls-files failed: %s" % "".join(untracked).strip_edges())
		return out
	for block: Variant in listed + untracked:
		for line: String in str(block).split("\n", false):
			var clean: String = line.strip_edges()
			if not clean.is_empty():
				var path: String = "res://" + clean
				if not out.has(path):
					out.append(path)
	return out


## The files in `changed` plus every file in `all_files` that uses one of them, directly or through
## other files: scenes and resources via their dependencies, scripts via the class_name of a changed
## script (script-to-script use is not a listed dependency).
static func with_dependents(changed: PackedStringArray, all_files: PackedStringArray) -> PackedStringArray:
	var uses: Dictionary[String, PackedStringArray] = {}
	for path: String in all_files:
		if path.get_extension() in DEPENDENCY_EXTENSIONS:
			uses[path] = dependencies_of(path)
	var result: PackedStringArray = changed.duplicate()
	var queue: PackedStringArray = changed.duplicate()
	while not queue.is_empty():
		var current: String = queue[queue.size() - 1]
		queue.remove_at(queue.size() - 1)
		var users: PackedStringArray = []
		for path: String in uses:
			if uses[path].has(current):
				users.append(path)
		if current.get_extension() == "gd":
			users.append_array(_class_users(current, all_files))
		for user: String in users:
			if not result.has(user):
				result.append(user)
				queue.append(user)
	return result


## The res:// paths a scene or resource depends on (read from the file, nothing loaded).
static func dependencies_of(path: String) -> PackedStringArray:
	var out: PackedStringArray = []
	for entry: String in ResourceLoader.get_dependencies(path):
		var found: String = ""
		for part: String in entry.split("::"):
			if part.begins_with("res://"):
				found = part
			elif part.begins_with("uid://") and found.is_empty():
				var id: int = ResourceUID.text_to_id(part)
				if id != ResourceUID.INVALID_ID and ResourceUID.has_id(id):
					found = ResourceUID.get_id_path(id)
		if not found.is_empty():
			out.append(found)
	return out


## Scripts in `all_files` that mention the class_name declared in `script_path`, if it has one.
static func _class_users(script_path: String, all_files: PackedStringArray) -> PackedStringArray:
	var users: PackedStringArray = []
	if not FileAccess.file_exists(script_path):
		return users
	var declared: String = ""
	var head := RegEx.create_from_string("(?m)^class_name\\s+(\\w+)")
	var hit: RegExMatch = head.search(FileAccess.get_file_as_string(script_path))
	if hit == null:
		return users
	declared = hit.get_string(1)
	var word := RegEx.create_from_string("\\b%s\\b" % declared)
	for path: String in all_files:
		if path == script_path or path.get_extension() != "gd":
			continue
		if word.search(FileAccess.get_file_as_string(path)) != null:
			users.append(path)
	return users


## Abstract scripts (@abstract) can't be instanced but are fine.
static func _is_abstract_ok(script: Script) -> bool:
	return script.has_method("is_abstract") and bool(script.call("is_abstract"))
