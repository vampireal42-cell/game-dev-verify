class_name GVLevelAudit
extends RefCounted
## Audits a level scene area by area. Each area gets its own navmesh baked from the level's static
## collision, then the checks the config turns on run against it. Every finding names its check, who
## fixes it, a place and the measured numbers; each area gets an A/B/C grade (see GVReport.grade).
##
## Markers are Node3D nodes found by name prefix (config "markers"), e.g. Door_West, Goal_Vault.
## A door marker's local Z axis points through the door.
##
## Config (JSON object):
##   "mask": 1                               physics layers that count as solid
##   "agent": {"radius": 0.3, "height": 2.0, "climb": 0.25, "slope": 45, "cell": 0.15, "cell_height": 0.25}
##   "bodies": {"small": [0.3, 1.0]}         for door_clearance: name -> [capsule radius, full height]
##   "must_fit": ["small"]                   bodies that must get through every door
##   "markers": {"door": "Door_", "goal": "Goal_", "cover": "Cover_", "hide": "Hide_"}
##   "areas": [{"name": "yard", "rect": [x0, z0, x1, z1]}]   default: one area over the whole level
##   "checks": {
##     "reach":          {"from": "door", "to": ["goal"]},
##     "door_clearance": {"markers": "door", "depth": 1.0},
##     "cover_gap":      {"from": "door", "to": ["goal"], "max_run": 12, "height": 1.0, "reach": 2.0,
##                        "step": 0.5, "cover_markers": ["cover", "hide"], "marker_radius": 0.45},
##     "one_way_out":    {"from": "goal", "to": "door", "block_at": 6.0, "block_half": 1.2}}
##   "fixers": {"reach": "layout", ...}      who fixes each check's findings (default "layout")
##   "grading": {"soft": ["cover_gap"], "warns_per_fail": 2, "b_max_fails": 3}

const REACH_SLACK: float = 0.8
## Margin (m) round an area's rect baked into its navmesh, so doors on the edge are included.
const AREA_MARGIN: float = 1.0
## Markers this close (m) outside an area's rect still belong to it (doors on a shared edge).
const MARKER_SLACK: float = 0.25

var config: Dictionary
var host: Node3D
var mask: int
var fixers: Dictionary


func _init(audit_config: Dictionary, host_node: Node3D) -> void:
	config = audit_config
	host = host_node
	mask = int(config.get("mask", 1))
	fixers = config.get("fixers", {}) as Dictionary


## Audits a level already added under the host. Returns one result per area:
## {"name", "rect", "grade", "polygons", "looked_at": {kind: count}, "findings": Array[GVFinding]}.
func audit(level: Node3D) -> Array[Dictionary]:
	await host.get_tree().physics_frame
	await host.get_tree().physics_frame
	var markers: Dictionary[String, Array] = find_markers(level)
	var results: Array[Dictionary] = []
	for area: Dictionary in areas(level):
		results.append(await audit_area(level, area, markers))
	return results


## Marker nodes by kind, from the config's name prefixes.
func find_markers(level: Node3D) -> Dictionary[String, Array]:
	var prefixes: Dictionary = config.get("markers", {"door": "Door_", "goal": "Goal_", "cover": "Cover_", "hide": "Hide_"}) as Dictionary
	var out: Dictionary[String, Array] = {}
	for kind: Variant in prefixes:
		out[str(kind)] = []
	for found: Node in level.find_children("*", "Node3D", true, false):
		for kind: Variant in prefixes:
			if String(found.name).begins_with(str(prefixes[kind])):
				out[str(kind)].append(found)
	return out


## The areas from the config, or one area covering every collision shape in the level.
func areas(level: Node3D) -> Array[Dictionary]:
	var out: Array[Dictionary] = []
	for item: Variant in config.get("areas", []) as Array:
		var d: Dictionary = item as Dictionary
		out.append({"name": str(d.get("name", "area %d" % (out.size() + 1))), "rect": GVConfig.ground_rect(d.get("rect", []))})
	if out.is_empty():
		var box := AABB()
		var first: bool = true
		for found: Node in level.find_children("*", "CollisionShape3D", true, false):
			var shape_node := found as CollisionShape3D
			if shape_node.shape == null:
				continue
			var global: AABB = shape_node.global_transform * GVPieceCheck.shape_box(shape_node.shape)
			box = global if first else box.merge(global)
			first = false
		out.append({"name": "level", "rect": Rect2(box.position.x, box.position.z, box.size.x, box.size.z)})
	return out


func audit_area(level: Node3D, area: Dictionary, markers: Dictionary[String, Array]) -> Dictionary:
	var rect: Rect2 = area["rect"]
	var findings: Array[GVFinding] = []
	var looked: Dictionary = {}
	var mine: Dictionary[String, Array] = {}
	for kind: String in markers:
		mine[kind] = []
		for node: Node3D in markers[kind]:
			if rect.grow(MARKER_SLACK).has_point(Vector2(node.global_position.x, node.global_position.z)):
				mine[kind].append(node)
		looked[kind] = mine[kind].size()
	var source := NavigationMeshSourceGeometryData3D.new()
	var nav: NavigationMesh = nav_mesh(rect)
	NavigationServer3D.parse_source_geometry_data(nav, source, level)
	NavigationServer3D.bake_from_source_geometry_data(nav, source)
	var result: Dictionary = {"name": area["name"], "rect": [rect.position.x, rect.position.y, rect.end.x, rect.end.y],
		"polygons": nav.get_polygon_count(), "looked_at": looked, "findings": findings}
	if nav.get_polygon_count() == 0:
		findings.append(GVFinding.new("navmesh", GVFinding.FAIL, _fixer("navmesh"), "no walkable floor in this area"))
		result["grade"] = GVReport.grade(findings, config.get("grading", {}) as Dictionary)
		return result
	var map: RID = await nav_map(nav)
	var checks: Dictionary = config.get("checks", {}) as Dictionary
	if checks.has("reach"):
		_reach(map, checks["reach"] as Dictionary, mine, findings)
	if checks.has("door_clearance"):
		_door_clearance(checks["door_clearance"] as Dictionary, mine, findings)
	if checks.has("cover_gap"):
		_cover_gap(map, checks["cover_gap"] as Dictionary, mine, findings)
	if checks.has("one_way_out"):
		await _one_way_out(source, rect, map, checks["one_way_out"] as Dictionary, mine, findings)
	free_map(map)
	result["grade"] = GVReport.grade(findings, config.get("grading", {}) as Dictionary)
	return result


# ------------------------------------------------------------------ navmesh

func nav_mesh(rect: Rect2) -> NavigationMesh:
	var agent: Dictionary = config.get("agent", {}) as Dictionary
	var nav := NavigationMesh.new()
	nav.geometry_parsed_geometry_type = NavigationMesh.PARSED_GEOMETRY_STATIC_COLLIDERS
	nav.geometry_collision_mask = mask
	nav.cell_size = float(agent.get("cell", 0.15))
	nav.cell_height = float(agent.get("cell_height", 0.25))
	nav.agent_radius = float(agent.get("radius", 0.3))
	nav.agent_height = float(agent.get("height", 2.0))
	nav.agent_max_climb = float(agent.get("climb", 0.25))
	nav.agent_max_slope = float(agent.get("slope", 45.0))
	var grown: Rect2 = rect.grow(AREA_MARGIN)
	nav.filter_baking_aabb = AABB(Vector3(grown.position.x, -5.0, grown.position.y), Vector3(grown.size.x, 30.0, grown.size.y))
	return nav


func nav_map(nav: NavigationMesh) -> RID:
	var agent: Dictionary = config.get("agent", {}) as Dictionary
	var map: RID = NavigationServer3D.map_create()
	NavigationServer3D.map_set_cell_size(map, float(agent.get("cell", 0.15)))
	NavigationServer3D.map_set_cell_height(map, float(agent.get("cell_height", 0.25)))
	var region: RID = NavigationServer3D.region_create()
	NavigationServer3D.region_set_use_async_iterations(region, false)
	NavigationServer3D.region_set_navigation_mesh(region, nav)
	NavigationServer3D.region_set_map(region, map)
	NavigationServer3D.map_set_active(map, true)
	# The first sync (iteration 1) already holds the region; wait for it, up to 2 s.
	var waited: int = 0
	while NavigationServer3D.map_get_iteration_id(map) < 1 and waited < 120:
		await host.get_tree().physics_frame
		waited += 1
	return map


static func free_map(map: RID) -> void:
	for region: RID in NavigationServer3D.map_get_regions(map):
		NavigationServer3D.free_rid(region)
	NavigationServer3D.free_rid(map)


## A walkable path between two floor points, or [] if either is off the navmesh or they don't join.
static func path(map: RID, from: Vector3, to: Vector3) -> PackedVector3Array:
	var a: Vector3 = NavigationServer3D.map_get_closest_point(map, from)
	var b: Vector3 = NavigationServer3D.map_get_closest_point(map, to)
	if _flat(a).distance_to(_flat(from)) > REACH_SLACK or _flat(b).distance_to(_flat(to)) > REACH_SLACK:
		return PackedVector3Array()
	var found: PackedVector3Array = NavigationServer3D.map_get_path(map, a, b, true)
	# a path that ends on the floor under a ledge has not reached the ledge
	if found.is_empty() or found[found.size() - 1].distance_to(b) > 0.5:
		return PackedVector3Array()
	return found


static func length(points: PackedVector3Array) -> float:
	var total: float = 0.0
	for i: int in range(1, points.size()):
		total += points[i - 1].distance_to(points[i])
	return total


## Points every `step` m along a polyline (the ends included).
static func samples(points: PackedVector3Array, step: float) -> PackedVector3Array:
	var out := PackedVector3Array()
	for i: int in range(1, points.size()):
		var a: Vector3 = points[i - 1]
		var b: Vector3 = points[i]
		var n: int = maxi(ceili(a.distance_to(b) / step), 1)
		for k: int in n:
			out.append(a.lerp(b, float(k) / n))
	if not points.is_empty():
		out.append(points[points.size() - 1])
	return out


# ------------------------------------------------------------------ checks

## reach: every `to` marker can be walked to from the first `from` marker in the area.
func _reach(map: RID, spec: Dictionary, mine: Dictionary[String, Array], findings: Array[GVFinding]) -> void:
	var starts: Array = mine.get(str(spec.get("from", "door")), [])
	if starts.is_empty():
		findings.append(GVFinding.new("reach", GVFinding.NOTE, _fixer("reach"), "no %s marker in this area to walk from" % spec.get("from", "door")))
		return
	var start: Node3D = starts[0]
	for kind: Variant in spec.get("to", ["goal"]) as Array:
		for node: Node3D in mine.get(str(kind), []):
			if path(map, start.global_position, node.global_position).is_empty():
				findings.append(GVFinding.new("reach", GVFinding.FAIL, _fixer("reach"),
					"%s can't be walked to from %s" % [node.name, start.name]).at(node.global_position))


## door_clearance: which bodies get through each door (along the marker's local Z); a must_fit body
## that can't is a fail.
func _door_clearance(spec: Dictionary, mine: Dictionary[String, Array], findings: Array[GVFinding]) -> void:
	var space: PhysicsDirectSpaceState3D = host.get_world_3d().direct_space_state
	var depth: float = float(spec.get("depth", 1.0))
	var bodies: Dictionary = config.get("bodies", {"default": [0.3, 1.0]}) as Dictionary
	var must_fit: Array = config.get("must_fit", []) as Array
	for door: Node3D in mine.get(str(spec.get("markers", "door")), []):
		var from: Vector3 = door.global_transform * Vector3(0.0, 0.0, depth)
		var to: Vector3 = door.global_transform * Vector3(0.0, 0.0, -depth)
		var stuck: PackedStringArray = []
		for body_name: Variant in bodies:
			var pair: Array = bodies[body_name] as Array
			var body := Vector2(float(pair[0]), float(pair[1]))
			if not (GVProbe.body_passes(space, from, to, body, mask) and GVProbe.body_passes(space, to, from, body, mask)):
				stuck.append(str(body_name))
		for body_name: String in stuck:
			if must_fit.has(body_name):
				findings.append(GVFinding.new("door_clearance", GVFinding.FAIL, _fixer("door_clearance"),
					"%s doesn't fit through %s" % [body_name, door.name]).at(door.global_position))
		if not stuck.is_empty():
			findings.append(GVFinding.new("door_clearance", GVFinding.NOTE, _fixer("door_clearance"),
				"%s: too big to get through: %s" % [door.name, ", ".join(stuck)]).at(door.global_position))


## cover_gap: along every walked route from a `from` marker to a `to` marker, the longest stretch with
## nothing solid at `height` within `reach` m (a cover or hide marker within reach + marker_radius
## counts as cover too). A stretch longer than max_run fails.
func _cover_gap(map: RID, spec: Dictionary, mine: Dictionary[String, Array], findings: Array[GVFinding]) -> void:
	var space: PhysicsDirectSpaceState3D = host.get_world_3d().direct_space_state
	var limit: float = float(spec.get("max_run", 12.0))
	var height: float = float(spec.get("height", 1.0))
	var reach: float = float(spec.get("reach", 2.0))
	var step: float = float(spec.get("step", 0.5))
	var near: float = reach + float(spec.get("marker_radius", 0.45))
	var cover_points: Array[Vector3] = []
	for kind: Variant in spec.get("cover_markers", ["cover", "hide"]) as Array:
		for node: Node3D in mine.get(str(kind), []):
			cover_points.append(node.global_position)
	var worst: float = 0.0
	var worst_at: Vector3 = Vector3.ZERO
	var worst_route: String = ""
	var routes: int = 0
	for start: Node3D in mine.get(str(spec.get("from", "door")), []):
		for kind: Variant in spec.get("to", ["goal"]) as Array:
			for goal: Node3D in mine.get(str(kind), []):
				var route: PackedVector3Array = path(map, start.global_position, goal.global_position)
				if route.is_empty():
					continue
				routes += 1
				var run: float = 0.0
				for p: Vector3 in samples(route, step):
					var covered: bool = false
					for c: Vector3 in cover_points:
						covered = covered or Vector2(c.x - p.x, c.z - p.z).length() <= near
					var eye: Vector3 = p + Vector3.UP * height
					for k: int in (0 if covered else 8):
						var dir: Vector3 = Vector3.FORWARD.rotated(Vector3.UP, TAU * k / 8.0)
						if not space.intersect_ray(PhysicsRayQueryParameters3D.create(eye, eye + dir * reach, mask)).is_empty():
							covered = true
							break
					run = 0.0 if covered else run + step
					if run > worst:
						worst = run
						worst_at = p
						worst_route = "%s to %s" % [start.name, goal.name]
	if routes == 0:
		findings.append(GVFinding.new("cover_gap", GVFinding.NOTE, _fixer("cover_gap"), "no walkable route to measure"))
	elif worst > limit:
		findings.append(GVFinding.new("cover_gap", GVFinding.FAIL, _fixer("cover_gap"),
			"%.1f m without cover on the route %s near (%.0f, %.0f), limit %.0f m" % [worst, worst_route, worst_at.x, worst_at.z, limit]).at(worst_at))


## one_way_out: from each `from` marker take the shortest route to a `to` marker, block it block_at m
## along (a square of 2 x block_half), re-bake, and check some `to` marker can still be reached.
func _one_way_out(source: NavigationMeshSourceGeometryData3D, rect: Rect2, map: RID, spec: Dictionary,
		mine: Dictionary[String, Array], findings: Array[GVFinding]) -> void:
	var block_at: float = float(spec.get("block_at", 6.0))
	var half: float = float(spec.get("block_half", 1.2))
	var exits: Array = mine.get(str(spec.get("to", "door")), [])
	for start: Node3D in mine.get(str(spec.get("from", "goal")), []):
		var best := PackedVector3Array()
		for exit: Node3D in exits:
			var route: PackedVector3Array = path(map, start.global_position, exit.global_position)
			if not route.is_empty() and (best.is_empty() or length(route) < length(best)):
				best = route
		if best.is_empty():
			continue  # unreachable: the reach check reports it
		if length(best) < block_at + 1.0:
			findings.append(GVFinding.new("one_way_out", GVFinding.NOTE, _fixer("one_way_out"),
				"%s is %.0f m from the nearest exit: too close to test" % [start.name, length(best)]).at(start.global_position))
			continue
		var along: PackedVector3Array = samples(best, 0.25)
		var cut: Vector3 = along[mini(roundi(block_at / 0.25), along.size() - 1)]
		var blocked := NavigationMeshSourceGeometryData3D.new()
		blocked.merge(source)
		var corners := PackedVector3Array()
		for c: Vector2 in [Vector2(-1, -1), Vector2(1, -1), Vector2(1, 1), Vector2(-1, 1)]:
			corners.append(cut + Vector3(c.x, 0.0, c.y) * half)
		blocked.add_projected_obstruction(corners, cut.y - 0.5, 4.0, true)
		var nav: NavigationMesh = nav_mesh(rect)
		NavigationServer3D.bake_from_source_geometry_data(nav, blocked)
		var cut_map: RID = await nav_map(nav)
		var out: bool = false
		for exit: Node3D in exits:
			out = out or not path(cut_map, start.global_position, exit.global_position).is_empty()
		free_map(cut_map)
		if not out:
			findings.append(GVFinding.new("one_way_out", GVFinding.FAIL, _fixer("one_way_out"),
				"%s has one way out: block it at (%.0f, %.0f) and nothing gets out" % [start.name, cut.x, cut.z]).at(cut))


func _fixer(check: String) -> String:
	return str(fixers.get(check, "layout"))


static func _flat(v: Vector3) -> Vector2:
	return Vector2(v.x, v.z)
