extends GVTool
## Measures the project so setup asks less: gv.sh measure [--skip res://addons]
## Finds player-like bodies (CharacterBody2D/3D) and their collision size and speed/jump values,
## rigs (Skeleton3D) with their feet and hands, animation players and clip names, levels (scenes with
## navigation, tile maps or gridmaps), UI screens (scenes whose root is a Control), and gravity.
## Writes reports/gv/measure.json; the gv-setup skill fills verify/*.json from it and asks the rest.

const SPEEDISH: PackedStringArray = ["speed", "run", "walk", "sprint", "jump", "gravity", "accel", "friction"]


func tool_name() -> String:
	return "measure"


func needs_config() -> bool:
	return false


func run_tool() -> Dictionary:
	await get_tree().process_frame
	var skip: PackedStringArray = GVConfig.arg_list(args, "--skip")
	if skip.is_empty():
		skip = PackedStringArray(["res://addons"])
	var scenes: PackedStringArray = GVTool.files(PackedStringArray(["res://"]), PackedStringArray(["*.tscn", "*.scn"]), skip)
	var bodies: Array[Dictionary] = []
	var rigs: Array[Dictionary] = []
	var levels: PackedStringArray = []
	var screens: PackedStringArray = []
	for path: String in scenes:
		var packed := load(path) as PackedScene
		if packed == null:
			continue
		var state: SceneState = packed.get_state()
		var root_type: String = state.get_node_type(0) if state.get_node_count() > 0 else ""
		var types: PackedStringArray = []
		var instances: bool = false
		for i: int in state.get_node_count():
			types.append(state.get_node_type(i))
			instances = instances or state.get_node_instance(i) != null
		if ClassDB.is_parent_class(root_type, "Control"):
			screens.append(path)
		if types.has("NavigationRegion3D") or types.has("NavigationRegion2D") or types.has("TileMapLayer") or types.has("GridMap"):
			levels.append(path)
		if not (instances or types.has("CharacterBody3D") or types.has("CharacterBody2D") or types.has("Skeleton3D") or root_type.is_empty()):
			continue
		var node: Node = packed.instantiate()
		if node == null:
			continue
		for found: Node in node.find_children("*", "CharacterBody3D", true, false) + node.find_children("*", "CharacterBody2D", true, false) + ([node] if node is CharacterBody3D or node is CharacterBody2D else []):
			bodies.append(_body(path, node, found))
		for found: Node in node.find_children("*", "Skeleton3D", true, false):
			rigs.append(_rig(path, node, found as Skeleton3D))
		node.free()
	var data: Dictionary = {"bodies": bodies, "rigs": rigs, "levels": levels, "screens": screens,
		"gravity_3d": ProjectSettings.get_setting("physics/3d/default_gravity", 9.8),
		"gravity_2d": ProjectSettings.get_setting("physics/2d/default_gravity", 980.0),
		"physics_fps": ProjectSettings.get_setting("physics/common/physics_ticks_per_second", 60),
		"actions": InputMap.get_actions().filter(func(a: StringName) -> bool: return not str(a).begins_with("ui_"))}
	var lines: PackedStringArray = []
	# The same body placed in several scenes (an enemy in every level) is one line: where it's defined,
	# and how many other places use it.
	var groups: Dictionary = {}
	var order: Array[String] = []
	for b: Dictionary in bodies:
		var key: String = "%s|%s" % [b["size"], b["values"]]
		if not groups.has(key):
			groups[key] = []
			order.append(key)
		(groups[key] as Array).append(b)
	for key: String in order:
		var same: Array = groups[key]
		var b: Dictionary = same[0]
		for other: Variant in same:
			if str((other as Dictionary)["node"]) == ".":
				b = other as Dictionary  # its own scene first
				break
		lines.append("body   %s %s%s: %s; values %s" % [b["scene"], b["node"] if str(b["node"]) != "." else "(root)",
			" (and %d more place(s))" % (same.size() - 1) if same.size() > 1 else "", b["size"], b["values"]])
	# The same rig placed several times in a scene (enemies) is one line, with a count.
	var seen: Dictionary = {}
	for r: Dictionary in rigs:
		var key: String = "%s|%d|%.2f|%s" % [r["scene"], r["bones"], r["height"], r["feet"]]
		seen[key] = int(seen.get(key, 0)) + 1
	for r: Dictionary in rigs:
		var key: String = "%s|%d|%.2f|%s" % [r["scene"], r["bones"], r["height"], r["feet"]]
		if not seen.has(key):
			continue
		var times: int = int(seen[key])
		seen.erase(key)
		lines.append("rig    %s%s: %d bones, %.2f m tall, feet %s, hands %s, %d clips" % [r["scene"], " (x%d)" % times if times > 1 else "", r["bones"], r["height"], r["feet"], r["hands"], (r["clips"] as Array).size()])
	lines.append("levels %d, screens %d, input actions %s" % [levels.size(), screens.size(), data["actions"]])
	return {"count": scenes.size(), "findings": [] as Array[GVFinding], "lines": lines, "data": data,
		"looked_at": "Looked at %d scene(s)." % scenes.size()}


func _body(scene: String, root: Node, body: Node) -> Dictionary:
	var size: Dictionary = {}
	for shape_node: Node in body.get_children():
		var shape: Resource = shape_node.get("shape") as Resource if shape_node is CollisionShape3D or shape_node is CollisionShape2D else null
		if shape is CapsuleShape3D:
			size = {"kind": "capsule", "height": (shape as CapsuleShape3D).height, "radius": (shape as CapsuleShape3D).radius}
		elif shape is CylinderShape3D:
			size = {"kind": "cylinder", "height": (shape as CylinderShape3D).height, "radius": (shape as CylinderShape3D).radius}
		elif shape is BoxShape3D:
			var b: Vector3 = (shape as BoxShape3D).size
			size = {"kind": "box", "height": b.y, "radius": maxf(b.x, b.z) / 2.0}
		elif shape is CapsuleShape2D:
			size = {"kind": "capsule", "height": (shape as CapsuleShape2D).height, "radius": (shape as CapsuleShape2D).radius}
		elif shape is RectangleShape2D:
			var r: Vector2 = (shape as RectangleShape2D).size
			size = {"kind": "rect", "height": r.y, "radius": r.x / 2.0}
		elif shape is CircleShape2D:
			size = {"kind": "circle", "height": (shape as CircleShape2D).radius * 2.0, "radius": (shape as CircleShape2D).radius}
	var values: Dictionary = {}
	for prop: Dictionary in body.get_property_list():
		var n: String = str(prop["name"]).to_lower()
		if int(prop["usage"]) & PROPERTY_USAGE_SCRIPT_VARIABLE == 0:
			continue
		for word: String in SPEEDISH:
			if n.contains(word) and (body.get(prop["name"]) is float or body.get(prop["name"]) is int):
				values[str(prop["name"])] = body.get(prop["name"])
	for k: Variant in size:
		if size[k] is float:
			size[k] = snappedf(float(size[k]), 0.001)
	# Constants too (BULLET_SPEED, JUMP_VELOCITY): the physics check's tunnel speed comes from these.
	var script := body.get_script() as Script
	if script != null:
		var consts: Dictionary = script.get_script_constant_map()
		for k: Variant in consts:
			for word: String in SPEEDISH:
				if str(k).to_lower().contains(word) and (consts[k] is float or consts[k] is int):
					values[str(k)] = consts[k]
	return {"scene": scene, "node": str(root.get_path_to(body)), "size": size, "values": values}



func _rig(scene: String, root: Node, sk: Skeleton3D) -> Dictionary:
	var feet: PackedStringArray = []
	var hands: PackedStringArray = []
	var low := INF
	var high := -INF
	for i: int in sk.get_bone_count():
		var n: String = sk.get_bone_name(i)
		var l: String = n.to_lower()
		if l.ends_with("foot") or l.ends_with("_foot") or l.ends_with("foot_l") or l.ends_with("foot_r") or l.ends_with("foot.l") or l.ends_with("foot.r"):
			feet.append(n)
		if l.ends_with("hand") or l.ends_with("hand_l") or l.ends_with("hand_r") or l.ends_with("hand.l") or l.ends_with("hand.r"):
			hands.append(n)
		var y: float = (sk.get_bone_global_rest(i)).origin.y
		low = minf(low, y)
		high = maxf(high, y)
	# The clips of the AnimationPlayer nearest the rig, not of every player in the scene.
	var clips: PackedStringArray = []
	var around: Node = sk.get_parent()
	while around != null:
		var players: Array[Node] = around.find_children("*", "AnimationPlayer", true, false)
		if not players.is_empty():
			for c: StringName in (players[0] as AnimationPlayer).get_animation_list():
				clips.append(str(c))
			break
		around = around.get_parent() if around != root else null
	var scale: float = (sk.global_transform.basis.get_scale().y if sk.is_inside_tree() else _scale_to(root, sk))
	return {"scene": scene, "skeleton": str(root.get_path_to(sk)), "bones": sk.get_bone_count(),
		"height": snappedf((high - low) * scale, 0.01), "feet": feet, "hands": hands, "clips": clips}


static func _scale_to(root: Node, node: Node3D) -> float:
	var s: float = 1.0
	var n: Node = node
	while n != null and n != root:
		if n is Node3D:
			s *= (n as Node3D).scale.y
		n = n.get_parent()
	return s
