extends GVTool
## Load time and memory: loads each scene cold (ignoring the resource cache), instances it and waits for
## its first frames, and measures how long that took, how much memory it added, roughly how much
## texture memory it needs, and which files it pulls in are biggest. Players wait through every one of
## these loads, on slower disks and handhelds than yours.
##   gv.sh startup [CONFIG]
## Config (verify/startup.json; optional, the main scene by default):
##   {"scenes": ["res://levels/level1.tscn"] (default: the project's main scene),
##    "budget_ms": 3000 (load + ready, per scene), "memory_mb": 1024, "texture_mb": 512,
##    "big_file_mb": 50 (a single file this big is a note), "biggest": 5 (files listed per scene),
##    "repeats": 2 (the fastest run counts: the first warms up the disk cache)}
## Times come from this machine: set budgets for the slowest machine you support and leave headroom.


func tool_name() -> String:
	return "startup"


func needs_config() -> bool:
	return false


func run_tool() -> Dictionary:
	await get_tree().process_frame
	var findings: Array[GVFinding] = []
	var lines: PackedStringArray = []
	var data: Dictionary = {}
	var scenes: Array = config.get("scenes", []) as Array
	if scenes.is_empty():
		var main: String = str(ProjectSettings.get_setting("application/run/main_scene", ""))
		if not main.is_empty():
			scenes = [main]
	if scenes.is_empty():
		return {"count": 0, "findings": findings, "lines": lines, "looked_at": "No scenes: list them in \"scenes\" (the project has no main scene)."}
	var budget: float = float(config.get("budget_ms", 3000))
	var mem_budget: float = float(config.get("memory_mb", 1024))
	var tex_budget: float = float(config.get("texture_mb", 512))
	var count: int = 0
	for s: Variant in scenes:
		var path: String = ResourceUID.ensure_path(str(s)) if str(s).begins_with("uid://") else str(s)
		if not ResourceLoader.exists(path):
			findings.append(GVFinding.new("startup_scene", GVFinding.FAIL, "", "can't find %s" % path))
			continue
		var best: Dictionary = {}
		for i: int in maxi(1, int(config.get("repeats", 2))):
			var m: Dictionary = await measure(path, get_tree())
			if m.has("error"):
				best = m
				break
			if best.is_empty() or float(m["total_ms"]) < float(best["total_ms"]):
				best = m
		if best.has("error"):
			findings.append(GVFinding.new("startup_scene", GVFinding.FAIL, "", "%s: %s" % [path, best["error"]]))
			continue
		count += 1
		var deps: Array[Dictionary] = dependencies(path)
		var tex_mb: float = 0.0
		var disk_mb: float = 0.0
		for d: Dictionary in deps:
			tex_mb += float(d["texture_mb"])
			disk_mb += float(d["mb"])
		var name: String = path.get_file()
		lines.append("%-24s load %6.0f ms, ready %5.0f ms, +%.1f MB memory, ~%.1f MB textures, %d file(s) %.2f MB on disk" % [
			name, best["load_ms"], best["ready_ms"], best["memory_mb"], tex_mb, deps.size(), disk_mb])
		deps.sort_custom(func(a: Dictionary, b: Dictionary) -> bool: return float(a["mb"]) > float(b["mb"]))
		for d: Dictionary in deps.slice(0, int(config.get("biggest", 5))):
			lines.append("    %9.1f KB  %s" % [float(d["mb"]) * 1024.0, d["path"]])
			if float(d["mb"]) >= float(config.get("big_file_mb", 50)):
				findings.append(GVFinding.new("startup_big_file", GVFinding.NOTE, "art", "%s pulls in %s, %.0f MB on disk" % [name, d["path"], d["mb"]]).on(str(d["path"])))
		if float(best["total_ms"]) > budget:
			findings.append(GVFinding.new("startup_slow", GVFinding.FAIL, "code", "%s takes %.0f ms to load and get ready (load %.0f, ready %.0f), budget %.0f ms" % [
				name, best["total_ms"], best["load_ms"], best["ready_ms"], budget]).on(path))
		if float(best["memory_mb"]) > mem_budget:
			findings.append(GVFinding.new("startup_memory", GVFinding.FAIL, "code", "%s adds %.0f MB of memory, budget %.0f MB" % [name, best["memory_mb"], mem_budget]).on(path))
		if tex_mb > tex_budget:
			findings.append(GVFinding.new("startup_textures", GVFinding.WARN, "art", "%s's textures need about %.0f MB of video memory, budget %.0f MB (smaller or compressed textures, fewer mipmapped 4K maps)" % [name, tex_mb, tex_budget]).on(path))
		data[path] = {"load_ms": best["load_ms"], "ready_ms": best["ready_ms"], "memory_mb": best["memory_mb"], "texture_mb": snappedf(tex_mb, 0.1),
			"files": deps.size(), "disk_mb": snappedf(disk_mb, 0.01), "objects": best["objects"]}
	return {"count": count, "findings": findings, "lines": lines, "data": data,
		"looked_at": "Looked at %d scene(s), loaded cold." % count}


## Cold load (no cached resources), instance, two frames. {"load_ms", "ready_ms", "total_ms", "memory_mb", "objects"}.
static func measure(path: String, tree: SceneTree) -> Dictionary:
	var mem_before: float = Performance.get_monitor(Performance.MEMORY_STATIC)
	var objects_before: float = Performance.get_monitor(Performance.OBJECT_COUNT)
	var t0: int = Time.get_ticks_usec()
	var packed := ResourceLoader.load(path, "", ResourceLoader.CACHE_MODE_IGNORE_DEEP) as PackedScene
	var t1: int = Time.get_ticks_usec()
	if packed == null:
		return {"error": "not a scene, or it doesn't load"}
	var root: Node = packed.instantiate()
	tree.root.add_child(root)
	var t2: int = Time.get_ticks_usec()
	await tree.process_frame
	await tree.process_frame
	var t3: int = Time.get_ticks_usec()
	var out: Dictionary = {"load_ms": snappedf((t1 - t0) / 1000.0, 0.1),
		"memory_mb": snappedf(maxf(0.0, Performance.get_monitor(Performance.MEMORY_STATIC) - mem_before) / 1048576.0, 0.1),
		"objects": int(Performance.get_monitor(Performance.OBJECT_COUNT) - objects_before)}
	out["ready_ms"] = snappedf((t2 - t1) / 1000.0, 0.1)
	out["frames_ms"] = snappedf((t3 - t2) / 1000.0, 0.1)
	out["total_ms"] = snappedf(float(out["load_ms"]) + float(out["ready_ms"]), 0.1)
	root.queue_free()
	packed = null
	await tree.process_frame
	return out


## Every file `path` loads, directly or not: {"path", "mb" (the imported file's size), "texture_mb" (estimate)}.
static func dependencies(path: String) -> Array[Dictionary]:
	var seen: Dictionary = {}
	var todo: PackedStringArray = [path]
	var out: Array[Dictionary] = []
	while not todo.is_empty():
		var p: String = todo[todo.size() - 1]
		todo.remove_at(todo.size() - 1)
		for dep: String in ResourceLoader.get_dependencies(p):
			var d: String = dep.get_slice("::", dep.get_slice_count("::") - 1) if dep.contains("::") else dep
			if d.begins_with("uid://"):
				d = ResourceUID.ensure_path(d)
			if d.is_empty() or seen.has(d):
				continue
			seen[d] = true
			todo.append(d)
			var file: String = _imported_file(d)
			var bytes: int = FileAccess.get_size(file) if FileAccess.file_exists(file) else 0
			out.append({"path": d, "mb": bytes / 1048576.0, "texture_mb": _texture_mb(d)})
	return out


static func _imported_file(path: String) -> String:
	if not FileAccess.file_exists(path + ".import"):
		return path
	var cfg := ConfigFile.new()
	if cfg.load(path + ".import") != OK:
		return path
	for key: String in cfg.get_section_keys("remap") if cfg.has_section("remap") else PackedStringArray():
		if key.begins_with("path"):
			return str(cfg.get_value("remap", key))
	return path


## Width x height x 4 bytes (a third more with mipmaps), for textures; 0 for anything else.
static func _texture_mb(path: String) -> float:
	if not ResourceLoader.exists(path) or not ClassDB.is_parent_class(_type_of(path), "Texture2D"):
		return 0.0
	var tex := load(path) as Texture2D
	if tex == null:
		return 0.0
	var bytes: float = tex.get_width() * tex.get_height() * 4.0
	var img: Image = tex.get_image() if tex is CompressedTexture2D else null
	if img != null and img.has_mipmaps():
		bytes *= 4.0 / 3.0
	return bytes / 1048576.0


static func _type_of(path: String) -> String:
	var cfg := ConfigFile.new()
	if FileAccess.file_exists(path + ".import") and cfg.load(path + ".import") == OK:
		return str(cfg.get_value("remap", "type", ""))
	return ""
