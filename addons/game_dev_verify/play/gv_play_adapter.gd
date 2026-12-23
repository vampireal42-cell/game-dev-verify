class_name GVPlayAdapter
extends RefCounted
## The part of a gameplay, ai or multiplayer config your game writes: how to do one named thing, and what to report.
## Extend it and name the script in the config's "adapter". Call the game's own functions here; don't copy its rules.
## Every method may await. Each run (and each multiplayer peer) gets its own.

## Multiplayer only: "host" or "client", and 0 for the host, 1..N for the clients.
var role: String = "host"
var index: int = 0


## Does one named action ("do"). Return a String to say why it couldn't.
func step(_scene: Node, action: String, _args: Dictionary) -> Variant:
	return "the adapter has no action '%s'" % action


## What the checks may read by name ("ammo", "quest.stage").
func state(_scene: Node) -> Dictionary:
	return {}


## ai: prepares one encounter from the run's "args", before the first frame.
func setup(_scene: Node, _args: Dictionary) -> void:
	pass


## ai: called every frame, to walk the player for instance.
func tick(_scene: Node, _frame: int) -> void:
	pass


## multiplayer: starts the network the game's own way. Return false to let the check do it (plain ENet).
func connect_to(_role: String, _address: String, _port: int, _max_clients: int) -> bool:
	return false


## A node by path under the current scene, by absolute path ("/root/Game"), or "group:NAME" (the first in the scene).
static func find_in(tree: SceneTree, path: String) -> Node:
	if path.begins_with("/"):
		return tree.root.get_node_or_null(path.trim_prefix("/root").trim_prefix("/")) if path != "/root" else tree.root
	var scene: Node = tree.current_scene
	if scene == null:
		return null
	if path.begins_with("group:"):
		for n: Node in tree.get_nodes_in_group(path.substr(6)):
			if scene == n or scene.is_ancestor_of(n):
				return n
		return null
	if path == "." or path == str(scene.name):
		return scene
	return scene.get_node_or_null(NodePath(path))


static func has_in(tree: SceneTree, key: String) -> bool:
	var cut: int = key.rfind(":")
	var n: Node = find_in(tree, key.substr(0, cut))
	return n != null and key.substr(cut + 1) in n


## "Node:property" as plain JSON values, or null when there is no such node or property.
static func read_in(tree: SceneTree, key: String) -> Variant:
	var cut: int = key.rfind(":")
	var n: Node = find_in(tree, key.substr(0, cut))
	var prop: String = key.substr(cut + 1)
	return plain(n.get(prop)) if n != null and prop in n else null


## A value from nested dictionaries by a dotted key ("quest.stage"), or null.
static func dig(data: Variant, key: String) -> Variant:
	for part: String in key.split(".", false):
		data = (data as Dictionary).get(part) if data is Dictionary else null
	return data


## A value as JSON can hold it: vectors as lists, a node as its path in the scene, a resource as its file.
static func plain(v: Variant) -> Variant:
	if typeof(v) == TYPE_OBJECT and not is_instance_valid(v):
		return null
	if v is Dictionary:
		var d: Dictionary = {}
		for k: Variant in v as Dictionary:
			d[str(k)] = plain((v as Dictionary)[k])
		return d
	if v is Array or typeof(v) >= TYPE_PACKED_BYTE_ARRAY:
		var a: Array = []
		for x: Variant in v:
			a.append(plain(x))
		return a
	if v is Color:
		return [(v as Color).r, (v as Color).g, (v as Color).b, (v as Color).a]
	if v is float:
		return v if is_finite(v) else str(v)
	if v == null or v is bool or v is int:
		return v
	if v is Node:
		var tree: SceneTree = (v as Node).get_tree() if (v as Node).is_inside_tree() else null
		if tree == null:
			return str((v as Node).name)
		var scene: Node = tree.current_scene
		return str(scene.get_path_to(v)) if scene != null and scene.is_ancestor_of(v) else str((v as Node).get_path())
	if v is Resource:
		return (v as Resource).resource_path
	return GVReplay.to_json(v) if v is Vector2 or v is Vector3 else str(v)
