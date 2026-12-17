extends GVTool
## Save/load round trip: gv.sh save CONFIG
## Plays a scene, puts it in a state that isn't the default ("change"), calls the game's own save,
## throws the scene away, loads a fresh copy, calls the game's own load, and compares:
##   save_lost_value   a watched value came back different (or not at all)
##   save_lost_node    a node in the persist group didn't come back
##   save_extra_node   a persist node exists after loading that wasn't there when saving (duplicates)
##   save_untested     the change didn't change anything a fresh scene doesn't already have: the round
##                     trip proves nothing (WARN)
##   save_error        save or load is missing, or crashed
## Config (verify/save.json):
##   {"saves": [{"name": "midgame", "scene": "res://main.tscn", "frames": 10,
##               "save": {"node": "/root/SaveGame", "method": "save_game", "args": ["slot_test"]},
##               "load": {"node": "/root/SaveGame", "method": "load_game", "args": ["slot_test"]},
##               "change": {"Player": {"health": 37, "global_position": [4, 0, -2]}, "World": {"day": 3}},
##               "track": {"Player": ["health", "global_position"], "World": ["day"]},
##               "group": "persist" (also compare every script variable of nodes in this group),
##               "tolerance": 0.001}]}
## "node" is a path in the scene or an absolute path (an autoload). Methods may be coroutines.


func tool_name() -> String:
	return "save"


func run_tool() -> Dictionary:
	await get_tree().process_frame
	var findings: Array[GVFinding] = []
	var lines: PackedStringArray = []
	var count: int = 0
	for spec_v: Variant in config.get("saves", []) as Array:
		var spec: Dictionary = spec_v as Dictionary
		var res: Dictionary = await round_trip(spec, self)
		findings.append_array(res["findings"] as Array[GVFinding])
		count += int(res["compared"])
		lines.append("%-16s %d value(s) compared, %d finding(s)" % [spec.get("name", spec.get("scene", "")), res["compared"], (res["findings"] as Array).size()])
	return {"count": count, "findings": findings, "lines": lines, "looked_at": "Compared %d saved value(s)." % count}


## The whole round trip; `host` holds the scene while it runs. {"findings", "compared"}.
static func round_trip(spec: Dictionary, host: Node) -> Dictionary:
	var out: Array[GVFinding] = []
	var name: String = str(spec.get("name", str(spec.get("scene", "")).get_file()))
	var packed := load(str(spec.get("scene", ""))) as PackedScene
	if packed == null:
		out.append(GVFinding.new("save_error", GVFinding.FAIL, "code", "%s: can't load %s" % [name, spec.get("scene", "")]))
		return {"findings": out, "compared": 0}
	var frames: int = int(spec.get("frames", 10))
	var group: String = str(spec.get("group", ""))
	var track: Dictionary = spec.get("track", {}) as Dictionary
	# What a fresh scene has: if the saved state equals it, loading "worked" without reading anything.
	var root: Node = packed.instantiate()
	host.add_child(root)
	await _frames(host.get_tree(), frames)
	var fresh: Dictionary = snapshot(root, track, group)
	_apply(root, spec.get("change", {}) as Dictionary)
	await _frames(host.get_tree(), 2)
	var saved: Dictionary = snapshot(root, track, group)
	var err: String = await _call(root, spec.get("save", {}) as Dictionary)
	if not err.is_empty():
		out.append(GVFinding.new("save_error", GVFinding.FAIL, "code", "%s: save: %s" % [name, err]))
	root.queue_free()
	await host.get_tree().process_frame
	root = packed.instantiate()
	host.add_child(root)
	await _frames(host.get_tree(), frames)
	err = await _call(root, spec.get("load", {}) as Dictionary)
	if not err.is_empty():
		out.append(GVFinding.new("save_error", GVFinding.FAIL, "code", "%s: load: %s" % [name, err]))
	await _frames(host.get_tree(), 2)
	var loaded: Dictionary = snapshot(root, track, group)
	root.queue_free()
	var res: Array[GVFinding] = compare(name, saved, loaded, fresh, float(spec.get("tolerance", 0.001)))
	out.append_array(res)
	return {"findings": out, "compared": saved.size()}


static func _frames(tree: SceneTree, n: int) -> void:
	for i: int in n:
		await tree.physics_frame


static func _target(root: Node, path: String) -> Node:
	return root.get_node_or_null(path) if not path.begins_with("/") else root.get_tree().root.get_node_or_null(path.trim_prefix("/root/"))


static func _call(root: Node, how: Dictionary) -> String:
	var node: Node = _target(root, str(how.get("node", ".")))
	var method: String = str(how.get("method", ""))
	if node == null:
		return "no node %s" % how.get("node", ".")
	if not node.has_method(method):
		return "%s has no method %s()" % [node.name, method]
	await node.callv(method, how.get("args", []) as Array)
	return ""


static func _apply(root: Node, change: Dictionary) -> void:
	for path: Variant in change:
		var node: Node = _target(root, str(path))
		if node == null:
			continue
		var values: Dictionary = change[path] as Dictionary
		for prop: Variant in values:
			var now: Variant = node.get(str(prop))
			node.set(str(prop), _like(values[prop], now))


## JSON gives arrays and floats; turn them into the property's own type.
static func _like(v: Variant, now: Variant) -> Variant:
	var a: Array = v as Array if v is Array else []
	if now is Vector3 and a.size() == 3:
		return Vector3(a[0], a[1], a[2])
	if now is Vector2 and a.size() == 2:
		return Vector2(a[0], a[1])
	if now is int and (v is float or v is int):
		return int(v)
	if now is Color and a.size() >= 3:
		return Color(a[0], a[1], a[2], a[3] if a.size() > 3 else 1.0)
	return v


## "path:prop" -> value, for the tracked properties and every script variable of the group's nodes.
static func snapshot(root: Node, track: Dictionary, group: String) -> Dictionary:
	var out: Dictionary = {}
	for path: Variant in track:
		var node: Node = _target(root, str(path))
		for prop: Variant in track[path] as Array:
			out["%s:%s" % [path, prop]] = node.get(str(prop)) if node != null else null
	if not group.is_empty() and root.is_inside_tree():
		for node: Node in root.get_tree().get_nodes_in_group(group):
			if node != root and not root.is_ancestor_of(node):
				continue
			var path: String = str(root.get_path_to(node))
			out["%s:" % path] = true
			for prop: Dictionary in node.get_property_list():
				if int(prop["usage"]) & PROPERTY_USAGE_SCRIPT_VARIABLE != 0:
					var v: Variant = node.get(prop["name"])
					if v == null or v is Object:
						continue
					out["%s:%s" % [path, prop["name"]]] = v
	return out


static func compare(name: String, saved: Dictionary, loaded: Dictionary, fresh: Dictionary, tol: float) -> Array[GVFinding]:
	var out: Array[GVFinding] = []
	var differs_from_fresh: bool = false
	for key: Variant in saved:
		var k: String = str(key)
		var node: String = k.get_slice(":", 0)
		if k.ends_with(":"):
			if not loaded.has(k):
				out.append(GVFinding.new("save_lost_node", GVFinding.FAIL, "code", "%s: %s was there when saving but not after loading" % [name, node]).on(node))
			continue
		if not fresh.has(k) or GVReplay.distance(GVReplay.to_json(saved[k]), GVReplay.to_json(fresh[k])) > tol:
			differs_from_fresh = true
		if not loaded.has(k):
			if loaded.has(node + ":") or not saved.has(node + ":"):
				out.append(GVFinding.new("save_lost_value", GVFinding.FAIL, "code", "%s: %s.%s was %s when saving, and is gone after loading" % [name, node, k.get_slice(":", 1), saved[k]]).on(node))
			continue
		var d: float = GVReplay.distance(GVReplay.to_json(saved[k]), GVReplay.to_json(loaded[k]))
		if d > tol:
			out.append(GVFinding.new("save_lost_value", GVFinding.FAIL, "code", "%s: %s.%s was %s when saving, %s after loading%s" % [
				name, node, k.get_slice(":", 1), saved[k], loaded[k], " (the fresh scene's value: not loaded)" if fresh.has(k) and GVReplay.distance(GVReplay.to_json(fresh[k]), GVReplay.to_json(loaded[k])) <= tol else ""]).on(node))
	for key: Variant in loaded:
		var k: String = str(key)
		if k.ends_with(":") and not saved.has(k):
			out.append(GVFinding.new("save_extra_node", GVFinding.FAIL, "code", "%s: %s exists after loading but wasn't there when saving (loaded twice, or a fresh copy kept)" % [name, k.get_slice(":", 0)]).on(k.get_slice(":", 0)))
	if not differs_from_fresh:
		out.append(GVFinding.new("save_untested", GVFinding.WARN, "code", "%s: the saved state is the same as a fresh scene, so this round trip proves nothing; add a \"change\" that moves the player, spends money, opens a door" % name))
	return out
