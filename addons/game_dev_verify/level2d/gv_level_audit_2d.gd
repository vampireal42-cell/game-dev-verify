class_name GVLevelAudit2D
extends RefCounted
## Audits a 2D level (units are pixels, y points down). Markers are Marker2D/Node2D nodes found by
## name prefix; a door marker's local +X points through the door. Static collision comes from
## CollisionShape2D/CollisionPolygon2D under static bodies and from TileMapLayer tiles.
## Config:
##   "mode": "topdown" | "platformer"
##   "mask": 1                                 physics layers that count as solid
##   "bodies": {"player": [12, 40]}            capsule [radius, full height] in px
##   "must_fit": ["player"]
##   "markers": {"spawn": "Spawn_", "door": "Door_", "goal": "Goal_"}
##   "points": {"goal": [{"name": "Goal_X", "at": [x, y], "rot": 0}]}   markers given as data
##   "checks": {
##     "reach":          {"from": "spawn", "to": ["goal"]}       topdown: navmesh; platformer: jumps
##     "door_clearance": {"markers": "door", "depth": 48}
##     "stuck":          {"markers": ["spawn", "goal"]}            a body placed there isn't inside a wall
##     "jumps":          {"height": 72, "distance": 160, "fall_bonus": 0.5}   platformer: one jump's reach
##     "budget":         {"nodes": 3000, "canvas_items": 2000, "lights": 8, "shadow_lights": 2, "shapes": 1500}}
##   "grading": {...} as in the 3D audit

var config: Dictionary
var host: Node
var findings: Array[GVFinding] = []
var looked_at: Dictionary = {}
## Platformer: platforms found ({"y", "x0", "x1"}) and which were reached.
var platforms: Array[Dictionary] = []
## The level's moving bodies (the player, enemies, crates): the test body ignores them, as only the level's
## own geometry can trap a body (a spawn point is where the player already stands).
var movers: Array[RID] = []


func _init(audit_config: Dictionary, host_node: Node) -> void:
	config = audit_config
	host = host_node


func mask() -> int:
	return int(config.get("mask", 1))


func audit(level: Node2D) -> Array[GVFinding]:
	_add_points(level)
	await host.get_tree().physics_frame
	await host.get_tree().physics_frame
	movers.clear()
	for type: String in ["CharacterBody2D", "RigidBody2D"]:
		for node: Node in level.find_children("*", type, true, false):
			movers.append((node as CollisionObject2D).get_rid())
	var markers: Dictionary[String, Array] = find_markers(level)
	for kind: String in markers:
		looked_at[kind] = (markers[kind] as Array).size()
	var checks: Dictionary = config.get("checks", {}) as Dictionary
	if checks.has("budget"):
		budget(level, checks["budget"] as Dictionary)
	if checks.has("stuck"):
		_stuck(level, checks["stuck"] as Dictionary, markers)
	if checks.has("door_clearance"):
		_doors(level, checks["door_clearance"] as Dictionary, markers)
	if checks.has("reach"):
		if str(config.get("mode", "topdown")) == "platformer":
			_reach_jumps(level, checks["reach"] as Dictionary, checks.get("jumps", {}) as Dictionary, markers)
		else:
			await _reach_nav(level, checks["reach"] as Dictionary, markers)
	return findings


func _add_points(level: Node2D) -> void:
	var points: Dictionary = config.get("points", {}) as Dictionary
	if points.is_empty():
		return
	var parts := Node2D.new()
	parts.name = "GVConfigParts"
	level.add_child(parts)
	for kind: Variant in points:
		for item: Variant in points[kind] as Array:
			var spec: Dictionary = item as Dictionary
			var m := Marker2D.new()
			m.name = str(spec.get("name", "%s_%d" % [kind, parts.get_child_count()]))
			parts.add_child(m)
			var at: Array = spec.get("at", [0, 0]) as Array
			m.global_position = Vector2(float(at[0]), float(at[1]))
			m.rotation_degrees = float(spec.get("rot", 0.0))


func find_markers(level: Node2D) -> Dictionary[String, Array]:
	var prefixes: Dictionary = config.get("markers", {"spawn": "Spawn_", "door": "Door_", "goal": "Goal_"}) as Dictionary
	var out: Dictionary[String, Array] = {}
	for kind: Variant in prefixes:
		out[str(kind)] = []
	for found: Node in level.find_children("*", "Node2D", true, false):
		for kind: Variant in prefixes:
			if str(found.name).begins_with(str(prefixes[kind])):
				(out[str(kind)] as Array).append(found)
	return out


func _body(name: String) -> CapsuleShape2D:
	var size: Array = (config.get("bodies", {}) as Dictionary).get(name, [12, 40]) as Array
	var cap := CapsuleShape2D.new()
	cap.radius = float(size[0])
	cap.height = maxf(float(size[1]), float(size[0]) * 2.0)
	return cap


func _fits() -> PackedStringArray:
	var out: PackedStringArray = []
	for b: Variant in config.get("must_fit", (config.get("bodies", {"player": [12, 40]}) as Dictionary).keys()) as Array:
		out.append(str(b))
	return out


## Would a body of `shape` centred at `at` overlap solid geometry?
func overlaps(space: PhysicsDirectSpaceState2D, shape: Shape2D, at: Vector2) -> bool:
	var q := PhysicsShapeQueryParameters2D.new()
	q.shape = shape
	q.transform = Transform2D(0.0, at)
	q.collision_mask = mask()
	q.exclude = movers
	return not space.intersect_shape(q, 1).is_empty()


## The share (0..1) of the way from `from` to `to` a body gets before it hits something.
func passes(space: PhysicsDirectSpaceState2D, shape: Shape2D, from: Vector2, to: Vector2) -> float:
	var q := PhysicsShapeQueryParameters2D.new()
	q.shape = shape
	q.transform = Transform2D(0.0, from)
	q.motion = to - from
	q.collision_mask = mask()
	q.exclude = movers
	var hit: PackedFloat32Array = space.cast_motion(q)
	return hit[0] if not hit.is_empty() else 1.0


func _stuck(level: Node2D, spec: Dictionary, markers: Dictionary[String, Array]) -> void:
	var space: PhysicsDirectSpaceState2D = level.get_world_2d().direct_space_state
	for kind: Variant in spec.get("markers", ["spawn"]) as Array:
		for m: Variant in markers.get(str(kind), []) as Array:
			var node := m as Node2D
			for body: String in _fits():
				var shape: CapsuleShape2D = _body(body)
				# The marker is where the feet are: lift the capsule so it stands on the point.
				var centre: Vector2 = node.global_position - Vector2(0, shape.height / 2.0 + 1.0)
				if overlaps(space, shape, centre):
					findings.append(GVFinding.new("stuck", GVFinding.FAIL, "layout", "%s: a %s placed there is inside solid geometry" % [node.name, body]).on(str(level.get_path_to(node))))


func _doors(level: Node2D, spec: Dictionary, markers: Dictionary[String, Array]) -> void:
	var space: PhysicsDirectSpaceState2D = level.get_world_2d().direct_space_state
	var depth: float = float(spec.get("depth", 48.0))
	for m: Variant in markers.get(str(spec.get("markers", "door")), []) as Array:
		var door := m as Node2D
		var dir: Vector2 = door.global_transform.x.normalized()
		for body: String in _fits():
			var shape: CapsuleShape2D = _body(body)
			var from: Vector2 = door.global_position - dir * depth
			var to: Vector2 = door.global_position + dir * depth
			if overlaps(space, shape, from):
				findings.append(GVFinding.new("door_clearance", GVFinding.WARN, "layout", "%s: a %s can't even stand %.0f px before it" % [door.name, body, depth]).on(str(level.get_path_to(door))))
				continue
			var share: float = passes(space, shape, from, to)
			if share < 0.999:
				findings.append(GVFinding.new("door_clearance", GVFinding.FAIL, "layout", "%s: a %s (radius %.0f, height %.0f px) stops %.0f px into a %.0f px pass" % [door.name, body, shape.radius, shape.height, share * depth * 2.0, depth * 2.0]).on(str(level.get_path_to(door))))


# --- topdown reach ----------------------------------------------------------------------------------

func _reach_nav(level: Node2D, spec: Dictionary, markers: Dictionary[String, Array]) -> void:
	var froms: Array = markers.get(str(spec.get("from", "spawn")), []) as Array
	if froms.is_empty():
		findings.append(GVFinding.new("reach", GVFinding.WARN, "layout", "no '%s' markers to start from" % spec.get("from", "spawn")))
		return
	var radius: float = float(_body(_fits()[0] if not _fits().is_empty() else "player").radius)
	var bounds: Rect2 = solid_bounds(level).grow(radius * 4.0 + 64.0)
	var nav := NavigationPolygon.new()
	nav.agent_radius = radius
	nav.parsed_geometry_type = NavigationPolygon.PARSED_GEOMETRY_STATIC_COLLIDERS
	nav.parsed_collision_mask = mask()
	nav.add_outline(PackedVector2Array([bounds.position, Vector2(bounds.end.x, bounds.position.y), bounds.end, Vector2(bounds.position.x, bounds.end.y)]))
	var source := NavigationMeshSourceGeometryData2D.new()
	NavigationServer2D.parse_source_geometry_data(nav, source, level)
	NavigationServer2D.bake_from_source_geometry_data(nav, source)
	looked_at["nav_polygons"] = nav.get_polygon_count()
	var map: RID = NavigationServer2D.map_create()
	var region: RID = NavigationServer2D.region_create()
	NavigationServer2D.region_set_use_async_iterations(region, false)
	NavigationServer2D.region_set_navigation_polygon(region, nav)
	NavigationServer2D.region_set_map(region, map)
	NavigationServer2D.map_set_active(map, true)
	var waited: int = 0
	while NavigationServer2D.map_get_iteration_id(map) < 1 and waited < 120:
		await host.get_tree().physics_frame
		waited += 1
	var start := (froms[0] as Node2D).global_position
	for kind: Variant in spec.get("to", ["goal"]) as Array:
		for m: Variant in markers.get(str(kind), []) as Array:
			var goal := m as Node2D
			var a: Vector2 = NavigationServer2D.map_get_closest_point(map, start)
			var b: Vector2 = NavigationServer2D.map_get_closest_point(map, goal.global_position)
			var route: PackedVector2Array = NavigationServer2D.map_get_path(map, a, b, true)
			var ends_at: Vector2 = route[route.size() - 1] if not route.is_empty() else a
			if route.is_empty() or ends_at.distance_to(goal.global_position) > radius * 2.0 + 8.0:
				findings.append(GVFinding.new("reach", GVFinding.FAIL, "layout", "%s can't be reached from %s: the nearest a %s-px body gets is %.0f px away" % [goal.name, (froms[0] as Node).name, radius, ends_at.distance_to(goal.global_position)]).on(str(level.get_path_to(goal))))
	NavigationServer2D.free_rid(region)
	NavigationServer2D.free_rid(map)


## The rectangle covering every solid shape and tile.
func solid_bounds(level: Node2D) -> Rect2:
	var box := Rect2()
	var first: bool = true
	for r: Rect2 in solid_rects(level):
		box = r if first else box.merge(r)
		first = false
	return box


## World-space bounding rects of the level's static collision (shapes, polygons, tile cells).
func solid_rects(level: Node2D) -> Array[Rect2]:
	var out: Array[Rect2] = []
	for found: Node in level.find_children("*", "CollisionShape2D", true, false):
		var cs := found as CollisionShape2D
		if cs.disabled or cs.shape == null or not (cs.get_parent() is StaticBody2D) or (cs.get_parent() as CollisionObject2D).collision_layer & mask() == 0:
			continue
		out.append(cs.global_transform * cs.shape.get_rect())
	for found: Node in level.find_children("*", "CollisionPolygon2D", true, false):
		var cp := found as CollisionPolygon2D
		if cp.disabled or not (cp.get_parent() is StaticBody2D):
			continue
		var pts: PackedVector2Array = cp.global_transform * cp.polygon
		var r := Rect2(pts[0], Vector2.ZERO)
		for p: Vector2 in pts:
			r = r.expand(p)
		out.append(r)
	for found: Node in level.find_children("*", "TileMapLayer", true, false):
		var layer := found as TileMapLayer
		if layer.tile_set == null or layer.tile_set.get_physics_layers_count() == 0:
			continue
		var size: Vector2 = Vector2(layer.tile_set.tile_size)
		for cell: Vector2i in layer.get_used_cells():
			var data: TileData = layer.get_cell_tile_data(cell)
			if data != null and data.get_collision_polygons_count(0) > 0:
				var centre: Vector2 = layer.to_global(layer.map_to_local(cell))
				out.append(Rect2(centre - size * layer.global_scale / 2.0, size * layer.global_scale))
	return out


# --- platformer reach -------------------------------------------------------------------------------

## Platform tops: the top edge of every solid rect whose top isn't covered by another solid rect.
func find_platforms(level: Node2D) -> Array[Dictionary]:
	var rects: Array[Rect2] = solid_rects(level)
	var tops: Array[Dictionary] = []
	for r: Rect2 in rects:
		var covered: bool = false
		for other: Rect2 in rects:
			if other != r and absf(other.end.y - r.position.y) < 1.0 and other.position.x <= r.position.x + 1.0 and other.end.x >= r.end.x - 1.0:
				covered = true
		if not covered:
			tops.append({"y": r.position.y, "x0": r.position.x, "x1": r.end.x})
	# Join touching tops at one height (tile runs) into one platform.
	tops.sort_custom(func(a: Dictionary, b: Dictionary) -> bool: return float(a["y"]) < float(b["y"]) or (is_equal_approx(float(a["y"]), float(b["y"])) and float(a["x0"]) < float(b["x0"])))
	var merged: Array[Dictionary] = []
	for t: Dictionary in tops:
		if not merged.is_empty():
			var last: Dictionary = merged[merged.size() - 1]
			if is_equal_approx(float(last["y"]), float(t["y"])) and float(t["x0"]) <= float(last["x1"]) + 1.0:
				last["x1"] = maxf(float(last["x1"]), float(t["x1"]))
				continue
		merged.append(t.duplicate())
	return merged


## The platform a point stands on: the nearest top at or below it (within `reach` px) under its x.
static func platform_under(plats: Array[Dictionary], at: Vector2, reach: float) -> int:
	var best: int = -1
	var best_dy: float = INF
	for i: int in plats.size():
		var p: Dictionary = plats[i]
		var dy: float = float(p["y"]) - at.y
		if at.x >= float(p["x0"]) - 2.0 and at.x <= float(p["x1"]) + 2.0 and dy >= -4.0 and dy <= reach and dy < best_dy:
			best = i
			best_dy = dy
	return best


## Can a jump of `jump` get from platform a to platform b? Returns how far over the limit it is (<= 0: yes).
static func jump_excess(a: Dictionary, b: Dictionary, jump: Dictionary) -> float:
	var gap: float = maxf(0.0, maxf(float(b["x0"]) - float(a["x1"]), float(a["x0"]) - float(b["x1"])))
	var rise: float = float(a["y"]) - float(b["y"])  # y points down: b higher means a positive rise
	var height: float = float(jump.get("height", 72.0))
	var distance: float = float(jump.get("distance", 160.0))
	var allowed: float = distance
	if rise < 0.0:
		allowed += minf(-rise / maxf(height, 1.0), 2.0) * distance * float(jump.get("fall_bonus", 0.5))
	elif rise > 0.0 and rise <= height:
		# Landing higher up happens on the way down: the arc (a parabola, its top `height` at half `distance`)
		# is still `rise` up only until distance/2 × (1 + √(1 − rise/height)) along.
		allowed = distance / 2.0 * (1.0 + sqrt(1.0 - rise / maxf(height, 1.0)))
	return maxf(rise - height, gap - allowed)


## Can a jump from platform `p` pass through `at` (a pickup in the air), for a body `body_height` tall? Taking
## off anywhere on the platform, the feet get `height` up within distance/2 of its edge, then come down along
## the arc; past the far end of the arc a fall reaches lower points. Returns how far it misses (<= 0: it can).
static func air_excess(p: Dictionary, at: Vector2, jump: Dictionary, body_height: float) -> float:
	var height: float = float(jump.get("height", 72.0))
	var distance: float = maxf(float(jump.get("distance", 160.0)), 1.0)
	var d: float = maxf(0.0, maxf(float(p["x0"]) - at.x, at.x - float(p["x1"])))
	var up: float = float(p["y"]) - at.y - body_height  # how high the feet must get for the body to touch it
	if up <= 0.0:
		var below: float = -(float(p["y"]) - at.y)
		var reach: float = distance + (minf(maxf(below, 0.0) / maxf(height, 1.0), 2.0) * distance * float(jump.get("fall_bonus", 0.5)) if below > 0.0 else 0.0)
		return d - reach
	var top: float = height if d <= distance / 2.0 else (4.0 * height * (d / distance) * (1.0 - d / distance) if d <= distance else -INF)
	return up - top


func _reach_jumps(level: Node2D, spec: Dictionary, jump: Dictionary, markers: Dictionary[String, Array]) -> void:
	platforms = find_platforms(level)
	looked_at["platforms"] = platforms.size()
	var froms: Array = markers.get(str(spec.get("from", "spawn")), []) as Array
	if froms.is_empty() or platforms.is_empty():
		findings.append(GVFinding.new("reach", GVFinding.WARN, "layout", "nothing to check: %d start markers, %d platforms" % [froms.size(), platforms.size()]))
		return
	var stand: float = float(_body(_fits()[0] if not _fits().is_empty() else "player").height) * 2.0
	var start: int = platform_under(platforms, (froms[0] as Node2D).global_position, stand)
	if start < 0:
		findings.append(GVFinding.new("reach", GVFinding.FAIL, "layout", "%s isn't above any platform" % (froms[0] as Node).name))
		return
	var solids: Array[Rect2] = solid_rects(level)
	var seen: Dictionary = {start: true}
	var queue: Array[int] = [start]
	while not queue.is_empty():
		var at: int = queue.pop_front()
		for j: int in platforms.size():
			if not seen.has(j) and jump_excess(platforms[at], platforms[j], jump) <= 0.0:
				seen[j] = true
				queue.append(j)
	for i: int in platforms.size():
		platforms[i]["reached"] = seen.has(i)
	for kind: Variant in spec.get("to", ["goal"]) as Array:
		for m: Variant in markers.get(str(kind), []) as Array:
			var goal := m as Node2D
			var target: int = platform_under(platforms, goal.global_position, stand)
			if target < 0:
				# In the air (a coin over a gap): reachable if a jump from a reached platform passes through it.
				var miss: float = INF
				var inside: bool = solids.any(func(r: Rect2) -> bool: return r.has_point(goal.global_position))
				for i: int in seen if not inside else {}:
					miss = minf(miss, air_excess(platforms[i], goal.global_position, jump, stand / 2.0))
				if miss > 0.0:
					findings.append(GVFinding.new("reach", GVFinding.FAIL, "layout", ("%s is in the air and no jump from a reachable platform passes through it (the closest misses by %.0f px)" % [goal.name, miss]) if miss < INF else ("%s isn't above any platform" % goal.name)).on(str(level.get_path_to(goal))))
			elif not seen.has(target):
				var best: float = INF
				for i: int in seen:
					best = minf(best, jump_excess(platforms[i], platforms[target], jump))
				findings.append(GVFinding.new("reach", GVFinding.FAIL, "layout", "%s can't be reached by jumping from %s: the closest jump to its platform (y %.0f) is %.0f px too far or too high" % [goal.name, (froms[0] as Node).name, platforms[target]["y"], best]).on(str(level.get_path_to(goal))))


# --- budget -----------------------------------------------------------------------------------------

func budget(level: Node2D, spec: Dictionary) -> void:
	var all: Array[Node] = level.find_children("*", "", true, false)
	var counts: Dictionary = {"nodes": all.size(), "canvas_items": 0, "lights": 0, "shadow_lights": 0, "shapes": 0}
	for n: Node in all:
		if n is CanvasItem:
			counts["canvas_items"] = int(counts["canvas_items"]) + 1
		if n is Light2D:
			counts["lights"] = int(counts["lights"]) + 1
			if (n as Light2D).shadow_enabled:
				counts["shadow_lights"] = int(counts["shadow_lights"]) + 1
		if n is CollisionShape2D or n is CollisionPolygon2D:
			counts["shapes"] = int(counts["shapes"]) + 1
	looked_at.merge(counts)
	for key: String in counts:
		if spec.has(key) and int(counts[key]) > int(spec[key]):
			findings.append(GVFinding.new("budget", GVFinding.WARN, "layout", "%d %s, budget %d" % [int(counts[key]), key.replace("_", " "), int(spec[key])]))
