extends GVTool
## Physics sanity: gv.sh physics CONFIG
## Runs each scene and watches every RigidBody and CharacterBody (2D and 3D):
##   physics_fell       a body ends below kill_y: it fell through the floor or out of the world
##   physics_explosion  a body moves faster than max_speed: usually shapes overlapping at spawn
##   physics_jitter     after settle seconds a body still moves back and forth (long path, no progress)
##   physics_tunnel     (3D) a ball fired at each static collider at tunnel.speed comes out the far side
## Config (verify/physics.json):
##   {"scenes": [{"scene": "res://levels/yard.tscn", "seconds": 4, "settle": 2,
##                "kill_y": -50, "max_speed": 60, "jitter": 0.05 (m of back-and-forth per second at rest),
##                "ignore": ["Player"] (bodies driven by code or input)}],
##    "tunnel": {"speed": 40, "radius": 0.05, "max": 20}}


func tool_name() -> String:
	return "physics"


func run_tool() -> Dictionary:
	await get_tree().process_frame
	var findings: Array[GVFinding] = []
	var lines: PackedStringArray = []
	var count: int = 0
	for spec_v: Variant in config.get("scenes", []) as Array:
		var spec: Dictionary = spec_v as Dictionary
		var packed := load(str(spec.get("scene", ""))) as PackedScene
		if packed == null:
			findings.append(GVFinding.new("physics_scene", GVFinding.FAIL, "", "can't load %s" % spec.get("scene", "")))
			continue
		var root: Node = packed.instantiate()
		add_child(root)
		var bodies: Array[Node] = []
		for type: String in ["RigidBody3D", "CharacterBody3D", "RigidBody2D", "CharacterBody2D"]:
			for b: Node in root.find_children("*", type, true, false):
				if not GVAnimCheck._any_match(str(root.get_path_to(b)), spec.get("ignore", []) as Array):
					bodies.append(b)
		count += bodies.size()
		var res: Array[GVFinding] = await watch(root, bodies, spec, get_tree())
		findings.append_array(res)
		lines.append("%-28s %d bodies, %d finding(s)" % [str(spec.get("scene", "")).get_file(), bodies.size(), res.size()])
		var tunnel: Dictionary = config.get("tunnel", {}) as Dictionary
		if not tunnel.is_empty() and root is Node3D:
			var t: Array[GVFinding] = await tunnels(root as Node3D, tunnel, get_tree())
			findings.append_array(t)
			lines.append("%-28s tunnel probes: %d wall(s) let a %.0f m/s ball through" % ["", t.size(), float(tunnel.get("speed", 40))])
		root.queue_free()
		await get_tree().process_frame
	return {"count": count, "findings": findings, "lines": lines, "looked_at": "Looked at %d body(ies)." % count}


static func _pos(b: Node) -> Vector3:
	if b is Node3D:
		return (b as Node3D).global_position
	var p: Vector2 = (b as Node2D).global_position
	return Vector3(p.x, -p.y, 0.0)  # 2D: y grows downward; "up" is -y


## Watches `bodies` for `seconds`, returns findings.
static func watch(root: Node, bodies: Array[Node], spec: Dictionary, tree: SceneTree) -> Array[GVFinding]:
	var out: Array[GVFinding] = []
	var seconds: float = float(spec.get("seconds", 4.0))
	var settle: float = float(spec.get("settle", 2.0))
	var kill_y: float = float(spec.get("kill_y", -50.0))
	var max_speed: float = float(spec.get("max_speed", 60.0))
	var jitter: float = float(spec.get("jitter", 0.05))
	var is2d: bool = not bodies.is_empty() and bodies[0] is Node2D
	if is2d:
		kill_y = float(spec.get("kill_y", -5000.0))
		max_speed = float(spec.get("max_speed", 6000.0))
		jitter = float(spec.get("jitter", 5.0))
	var last: Dictionary = {}
	var path_len: Dictionary = {}
	var start_rest: Dictionary = {}
	var flagged: Dictionary = {}
	var fps: float = float(Engine.physics_ticks_per_second)
	var frames: int = int(seconds * fps)
	for i: int in frames:
		await tree.physics_frame
		var t: float = i / fps
		for b: Node in bodies:
			if not is_instance_valid(b):
				continue
			var p: Vector3 = _pos(b)
			var name: String = str(root.get_path_to(b))
			if last.has(b):
				var step: float = p.distance_to(last[b] as Vector3)
				if step * fps > max_speed and not flagged.has(name + "x") and not flagged.has(name + "f"):
					flagged[name + "x"] = true
					out.append(GVFinding.new("physics_explosion", GVFinding.FAIL, "level", "%s moves at %.0f per second at %.2f s (limit %.0f): shapes overlapping at spawn, or a force gone wrong" % [name, step * fps, t, max_speed]).on(name))
				if t >= settle:
					path_len[b] = float(path_len.get(b, 0.0)) + step
					if not start_rest.has(b):
						start_rest[b] = p
			last[b] = p
			if p.y < kill_y and not flagged.has(name + "f"):
				flagged[name + "f"] = true
				out.append(GVFinding.new("physics_fell", GVFinding.FAIL, "level", "%s fell below %.0f at %.2f s: through the floor, or out of the world" % [name, kill_y, t]).on(name))
	var rest_time: float = maxf(seconds - settle, 0.001)
	for b: Variant in path_len:
		var node: Node = b as Node
		if not is_instance_valid(node):
			continue
		var name: String = str(root.get_path_to(node))
		var travelled: float = float(path_len[b])
		var net: float = (last[b] as Vector3).distance_to(start_rest[b] as Vector3)
		# Back and forth: a long path with little progress, after it should have settled.
		if travelled / rest_time > jitter and net < travelled * 0.3 and not flagged.has(name + "x") and not flagged.has(name + "f"):
			out.append(GVFinding.new("physics_jitter", GVFinding.WARN, "level", "%s never settles: %.3f of back-and-forth per second after %.1f s, ending %.3f from where it was" % [name, travelled / rest_time, settle, net]).on(name))
	return out


## Fires a ball at the middle of each static collider (from the side the probe can see most of) at
## `speed`; one that ends up past the far side went through.
static func tunnels(root: Node3D, tunnel: Dictionary, tree: SceneTree) -> Array[GVFinding]:
	var out: Array[GVFinding] = []
	var speed: float = float(tunnel.get("speed", 40.0))
	var radius: float = float(tunnel.get("radius", 0.05))
	var statics: Array[Node] = root.find_children("*", "StaticBody3D", true, false)
	for s: Node in statics.slice(0, int(tunnel.get("max", 20))):
		var body := s as StaticBody3D
		var box := AABB()
		var first: bool = true
		for c: Node in body.get_children():
			var cs := c as CollisionShape3D
			if cs == null or cs.shape == null:
				continue
			var mesh: Mesh = cs.shape.get_debug_mesh()
			var aabb: AABB = cs.global_transform * mesh.get_aabb()
			box = aabb if first else box.merge(aabb)
			first = false
		if first:
			continue
		# Through the thinnest horizontal side: that's where a fast object passes.
		var thin: int = 0 if box.size.x <= box.size.z else 2
		var dir := Vector3.ZERO
		dir[thin] = 1.0
		var centre: Vector3 = box.get_center()
		var start: Vector3 = centre - dir * (box.size[thin] / 2.0 + radius * 2.0 + speed / 60.0 * 1.5)
		var ball := RigidBody3D.new()
		var shape := CollisionShape3D.new()
		var sphere := SphereShape3D.new()
		sphere.radius = radius
		shape.shape = sphere
		ball.add_child(shape)
		ball.gravity_scale = 0.0
		ball.continuous_cd = false
		root.add_child(ball)
		ball.global_position = start
		ball.linear_velocity = dir * speed
		for i: int in 12:
			await tree.physics_frame
		var past: float = (ball.global_position - centre).dot(dir)
		if past > box.size[thin] / 2.0:
			var name: String = str(root.get_path_to(body))
			out.append(GVFinding.new("physics_tunnel", GVFinding.WARN, "level", "%s (%.2f thick) lets a %.2f-wide ball at %.0f m/s pass through: fast objects (bullets, thrown props) need a thicker collider or continuous collision detection" % [
				name, box.size[thin], radius * 2.0, speed]).on(name))
		ball.queue_free()
	return out
