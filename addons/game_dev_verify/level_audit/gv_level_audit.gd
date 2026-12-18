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
##   "points": {"door": [{"name": "Door_N", "at": [x, y, z], "yaw": 0}]}   markers given as data, for
##                                           levels whose doors etc. live elsewhere (yaw in degrees)
##   "ground": {"rect": [x0, z0, x1, z1], "top": 0.0}   a temporary ground slab, for a level whose
##                                           floor is laid by something else (a map loader)
##   "checks": {
##     "reach":          {"from": "door", "to": ["goal"]},   (with a top-level "jump": {"height", "distance",
##                       "fall"} in m, floors that don't join by walking are linked where the player can jump)
##     "door_clearance": {"markers": "door", "depth": 1.0},
##     "cover_gap":      {"from": "door", "to": ["goal"], "max_run": 12, "height": 1.0, "reach": 2.0,
##                        "step": 0.5, "cover_markers": ["cover", "hide"], "marker_radius": 0.45},
##     "one_way_out":    {"from": "goal", "to": "door", "block_at": 6.0, "block_half": 1.2}}
##   More checks (floating, doubled, grid, budget, z_fight, sightlines, collision_vs_looks): see
##   GVLevelChecks. Areas may carry "kind": "open" | "tight" for sightlines.
##   "fixers": {"reach": "layout", ...}      who fixes each check's findings (default "layout")
##   "grading": {"soft": ["cover_gap"], "warns_per_fail": 2, "b_max_fails": 3}

const REACH_SLACK: float = 0.8
## Margin (m) round an area's rect baked into its navmesh, so doors on the edge are included.
const AREA_MARGIN: float = 1.0
## Markers this close (m) outside an area's rect still belong to it (doors on a shared edge).
const MARKER_SLACK: float = 0.25
## collision_vs_looks: the physics layer for temporary copies of the meshes (layer 21), and how close
## (m along a ray) a hit of the other kind must be to count as a match.
const VISUAL_LAYER: int = 1 << 20
const MATCH_SOLID: float = 0.35
const MATCH_SEEN: float = 0.25

var config: Dictionary
var host: Node3D
var mask: int
var fixers: Dictionary


var _all_markers: Dictionary[String, Array] = {}

func _init(audit_config: Dictionary, host_node: Node3D) -> void:
	config = audit_config
	host = host_node
	mask = int(config.get("mask", 1))
	fixers = config.get("fixers", {}) as Dictionary


## Audits a level already added under the host. Returns one result per area:
## {"name", "rect", "grade", "polygons", "looked_at": {kind: count}, "findings": Array[GVFinding]}.
func audit(level: Node3D) -> Array[Dictionary]:
	add_config_parts(level)
	await host.get_tree().physics_frame
	await host.get_tree().physics_frame
	var markers: Dictionary[String, Array] = find_markers(level)
	_all_markers = markers
	var results: Array[Dictionary] = []
	for area: Dictionary in areas(level):
		results.append(await audit_area(level, area, markers))
	return results


## Adds the config's "points" (as Marker3D nodes) and "ground" (a static box) to the level, under a
## node named GVConfigParts, so markers and navmesh see them like the level's own.
func add_config_parts(level: Node3D) -> void:
	var points: Dictionary = config.get("points", {}) as Dictionary
	var ground: Dictionary = config.get("ground", {}) as Dictionary
	if points.is_empty() and ground.is_empty():
		return
	var parts := Node3D.new()
	parts.name = "GVConfigParts"
	level.add_child(parts)
	var prefixes: Dictionary = config.get("markers", {"door": "Door_", "goal": "Goal_", "cover": "Cover_", "hide": "Hide_"}) as Dictionary
	for kind: Variant in points:
		var n: int = 0
		for item: Variant in points[kind] as Array:
			var spec: Dictionary = item as Dictionary
			n += 1
			var marker := Marker3D.new()
			marker.name = str(spec.get("name", "%s%d" % [prefixes.get(kind, str(kind) + "_"), n]))
			parts.add_child(marker)
			marker.global_position = GVConfig.vec3(spec.get("at", []))
			marker.rotation.y = deg_to_rad(float(spec.get("yaw", 0.0)))
	if not ground.is_empty():
		var r: Rect2 = GVConfig.ground_rect(ground.get("rect", []))
		var top: float = float(ground.get("top", 0.0))
		var body := GVProbe.add_box(parts, AABB(Vector3(r.position.x, top - 1.0, r.position.y), Vector3(r.size.x, 1.0, r.size.y)), mask)
		body.name = "GVGround"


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
	# A node holding markers of its own kind ("Coins" over Coin1, Coin2) is a group, not a marker.
	for kind: String in out:
		var groups: Array = []
		for node: Node in out[kind]:
			for other: Node in out[kind]:
				if other != node and node.is_ancestor_of(other):
					groups.append(node)
					break
		for g: Node in groups:
			out[kind].erase(g)
	return out


## The areas from the config, or one area covering every collision shape in the level.
func areas(level: Node3D) -> Array[Dictionary]:
	var out: Array[Dictionary] = []
	for item: Variant in config.get("areas", []) as Array:
		var d: Dictionary = item as Dictionary
		out.append({"name": str(d.get("name", "area %d" % (out.size() + 1))), "rect": GVConfig.ground_rect(d.get("rect", [])),
			"kind": str(d.get("kind", ""))})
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
		out.append({"name": "level", "rect": Rect2(box.position.x, box.position.z, box.size.x, box.size.z), "kind": ""})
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
	var checks: Dictionary = config.get("checks", {}) as Dictionary
	var extra: Dictionary = {}
	var everything: Array[GVLevelChecks.Piece] = GVLevelChecks.pieces_of(level)
	var pieces: Array[GVLevelChecks.Piece] = GVLevelChecks.in_area(everything, rect)
	looked["pieces"] = pieces.size()
	if checks.has("floating"):
		GVLevelChecks.floating(pieces, everything, checks["floating"] as Dictionary, _fixer("floating"), findings)
	if checks.has("doubled"):
		GVLevelChecks.doubled(pieces, checks["doubled"] as Dictionary, _fixer("doubled"), findings)
	if checks.has("grid"):
		GVLevelChecks.grid(pieces, checks["grid"] as Dictionary, _fixer("grid"), findings)
	if checks.has("budget"):
		extra["budget"] = GVLevelChecks.budget(level, rect, checks["budget"] as Dictionary, _fixer("budget"), findings)
	if checks.has("z_fight"):
		GVLevelChecks.z_fight(level, rect, checks["z_fight"] as Dictionary, _fixer("z_fight"), findings)
	if checks.has("collision_vs_looks"):
		await collision_vs_looks(level, rect, checks["collision_vs_looks"] as Dictionary, findings)
	var source := NavigationMeshSourceGeometryData3D.new()
	var nav: NavigationMesh = nav_mesh(rect)
	NavigationServer3D.parse_source_geometry_data(nav, source, level)
	NavigationServer3D.bake_from_source_geometry_data(nav, source)
	var result: Dictionary = {"name": area["name"], "rect": [rect.position.x, rect.position.y, rect.end.x, rect.end.y],
		"polygons": nav.get_polygon_count(), "looked_at": looked, "findings": findings}
	result.merge(extra)
	if nav.get_polygon_count() == 0:
		findings.append(GVFinding.new("navmesh", GVFinding.FAIL, _fixer("navmesh"), "no walkable floor in this area"))
		result["grade"] = GVReport.grade(findings, config.get("grading", {}) as Dictionary)
		return result
	var map: RID = await nav_map(nav)
	if checks.has("reach"):
		_reach(map, checks["reach"] as Dictionary, mine, findings)
	if checks.has("door_clearance"):
		_door_clearance(checks["door_clearance"] as Dictionary, mine, findings)
	if checks.has("cover_gap"):
		_cover_gap(map, checks["cover_gap"] as Dictionary, mine, findings)
	if checks.has("one_way_out"):
		await _one_way_out(source, rect, map, checks["one_way_out"] as Dictionary, mine, findings)
	if checks.has("sightlines"):
		var view: Dictionary = GVLevelChecks.sightlines(host.get_world_3d().direct_space_state, map, rect, str(area.get("kind", "")),
			checks["sightlines"] as Dictionary, mask, _fixer("sightlines"), findings)
		if not view.is_empty():
			result["sightlines"] = view
	free_map(map)
	result["grade"] = GVReport.grade(findings, config.get("grading", {}) as Dictionary)
	return result


# ------------------------------------------------------------------ navmesh

## The walker the navmesh is baked for: the first must_fit body's [radius, height], then whatever
## "agent" sets (climb, slope, cell; a radius or height there wins). One size, in one place.
func agent_spec() -> Dictionary:
	var out: Dictionary = {}
	var fit: Array = config.get("must_fit", []) as Array
	var bodies: Dictionary = config.get("bodies", {}) as Dictionary
	if not fit.is_empty() and bodies.get(str(fit[0])) is Array and (bodies[str(fit[0])] as Array).size() >= 2:
		var body: Array = bodies[str(fit[0])] as Array
		out = {"radius": float(body[0]), "height": float(body[1])}
	out.merge(config.get("agent", {}) as Dictionary, true)
	return out


func nav_mesh(rect: Rect2) -> NavigationMesh:
	var agent: Dictionary = agent_spec()
	var nav := NavigationMesh.new()
	nav.geometry_parsed_geometry_type = NavigationMesh.PARSED_GEOMETRY_STATIC_COLLIDERS
	nav.geometry_collision_mask = mask
	nav.cell_size = float(agent.get("cell", 0.15))
	nav.cell_height = float(agent.get("cell_height", 0.25))
	nav.agent_radius = float(agent.get("radius", 0.3))
	# Whole cells, as the bake would round them anyway (it warns when it has to).
	nav.agent_height = ceilf(float(agent.get("height", 2.0)) / nav.cell_height - 0.001) * nav.cell_height
	nav.agent_max_climb = floorf(float(agent.get("climb", 0.25)) / nav.cell_height + 0.001) * nav.cell_height
	nav.agent_max_slope = float(agent.get("slope", 45.0))
	var grown: Rect2 = rect.grow(AREA_MARGIN)
	nav.filter_baking_aabb = AABB(Vector3(grown.position.x, -5.0, grown.position.y), Vector3(grown.size.x, 30.0, grown.size.y))
	return nav


func nav_map(nav: NavigationMesh) -> RID:
	var agent: Dictionary = agent_spec()
	var map: RID = NavigationServer3D.map_create()
	NavigationServer3D.map_set_cell_size(map, float(agent.get("cell", 0.15)))
	NavigationServer3D.map_set_cell_height(map, float(agent.get("cell_height", 0.25)))
	var region: RID = NavigationServer3D.region_create()
	NavigationServer3D.region_set_use_async_iterations(region, false)
	NavigationServer3D.region_set_navigation_mesh(region, nav)
	NavigationServer3D.region_set_map(region, map)
	if config.has("jump"):
		add_jump_links(map, nav, config["jump"] as Dictionary)
	NavigationServer3D.map_set_active(map, true)
	# The first sync (iteration 1) already holds the region; wait for it, up to 2 s.
	var waited: int = 0
	while NavigationServer3D.map_get_iteration_id(map) < 1 and waited < 120:
		await host.get_tree().physics_frame
		waited += 1
	return map


## Jumps, for a level whose floors don't all join by walking (a platformer): the edges of floors that
## aren't joined get one-way links to the nearest edge point of each other floor within the jump: up to
## "height" m higher and "distance" m away flat, or any drop down to "fall" m. Returns the links made.
static func add_jump_links(map: RID, nav: NavigationMesh, jump: Dictionary) -> int:
	var up: float = float(jump.get("height", 1.0))
	var reach: float = float(jump.get("distance", 3.0))
	var fall: float = float(jump.get("fall", 20.0))
	var verts: PackedVector3Array = nav.get_vertices()
	var count: int = nav.get_polygon_count()
	# Floors: polygons joined by a shared edge (union-find); an edge used once is a floor's border.
	var parent: PackedInt32Array = []
	parent.resize(count)
	for i: int in count:
		parent[i] = i
	var edge_owner: Dictionary[String, int] = {}
	var edge_uses: Dictionary[String, int] = {}
	for i: int in count:
		var poly: PackedInt32Array = nav.get_polygon(i)
		for k: int in poly.size():
			var a: int = poly[k]
			var b: int = poly[(k + 1) % poly.size()]
			var key: String = "%d_%d" % [mini(a, b), maxi(a, b)]
			edge_uses[key] = edge_uses.get(key, 0) + 1
			if edge_owner.has(key):
				_union(parent, i, edge_owner[key])
			else:
				edge_owner[key] = i
	var points: Array[Vector3] = []
	var floor_of: PackedInt32Array = []
	for key: String in edge_uses:
		if edge_uses[key] != 1:
			continue
		var ends: PackedStringArray = key.split("_")
		var p: Vector3 = verts[int(ends[0])]
		var q: Vector3 = verts[int(ends[1])]
		var steps: int = maxi(1, ceili(p.distance_to(q) / 0.5))
		for t: int in steps + 1:
			points.append(p.lerp(q, float(t) / steps))
			floor_of.append(_find(parent, edge_owner[key]))
	var made: int = 0
	for i: int in points.size():
		var best: Dictionary[int, int] = {}  # floor -> nearest point on it
		for j: int in points.size():
			if floor_of[i] == floor_of[j]:
				continue
			var flat: float = Vector2(points[i].x, points[i].z).distance_to(Vector2(points[j].x, points[j].z))
			var rise: float = points[j].y - points[i].y
			if flat > reach or rise > up or rise < -fall:
				continue
			var old: int = best.get(floor_of[j], -1)
			if old < 0 or flat < Vector2(points[i].x, points[i].z).distance_to(Vector2(points[old].x, points[old].z)):
				best[floor_of[j]] = j
		for j: int in best.values():
			var link: RID = NavigationServer3D.link_create()
			NavigationServer3D.link_set_map(link, map)
			NavigationServer3D.link_set_bidirectional(link, false)
			NavigationServer3D.link_set_start_position(link, points[i])
			NavigationServer3D.link_set_end_position(link, points[j])
			made += 1
	return made


static func _find(parent: PackedInt32Array, i: int) -> int:
	while parent[i] != i:
		parent[i] = parent[parent[i]]
		i = parent[i]
	return i


static func _union(parent: PackedInt32Array, a: int, b: int) -> void:
	parent[_find(parent, a)] = _find(parent, b)


static func free_map(map: RID) -> void:
	for link: RID in NavigationServer3D.map_get_links(map):
		NavigationServer3D.free_rid(link)
	for region: RID in NavigationServer3D.map_get_regions(map):
		NavigationServer3D.free_rid(region)
	NavigationServer3D.free_rid(map)


## A walkable path between two floor points, or [] if either is off the navmesh or they don't join.
## A walk from `from` to `to`, or empty. `up`: how far above the floor the end may be and still be
## touched (the body's height, plus its jump); below 0, height isn't checked.
## `air`: how far out from a floor's edge the end may be (taken in a jump: a coin over a gap).
static func path(map: RID, from: Vector3, to: Vector3, up: float = -1.0, air: float = 0.0) -> PackedVector3Array:
	var a: Vector3 = NavigationServer3D.map_get_closest_point(map, from)
	var b: Vector3 = NavigationServer3D.map_get_closest_point(map, to)
	if _flat(a).distance_to(_flat(from)) > REACH_SLACK or _flat(b).distance_to(_flat(to)) > REACH_SLACK + air:
		return PackedVector3Array()
	if up >= 0.0 and to.y - b.y > up:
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
		var kind: String = str(spec.get("from", "door"))
		if (_all_markers.get(kind, []) as Array).is_empty():
			# None anywhere: reach checked nothing, which mustn't look like a pass.
			var prefixes: Dictionary = config.get("markers", {"door": "Door_", "goal": "Goal_"}) as Dictionary
			findings.append(GVFinding.new("reach", GVFinding.WARN, _fixer("reach"), "reach checked nothing: no %s marker in the level (%s)" % [
				kind, "nodes named %s..." % prefixes[kind] if prefixes.has(kind) else "add \"%s\" to \"markers\" with the name its nodes start with" % kind]))
		else:
			findings.append(GVFinding.new("reach", GVFinding.NOTE, _fixer("reach"), "no %s marker in this area to walk from" % kind))
		return
	var start: Node3D = starts[0]
	# A goal is touched from the floor below it: up to the body's height, plus a jump if there is one.
	var up: float = float(agent_spec().get("height", 1.8)) + float((config.get("jump", {}) as Dictionary).get("height", 0.0))
	# With jumps, a goal off the floor's edge (over a gap) is taken in the air: half a jump out at most.
	var air: float = float((config.get("jump", {}) as Dictionary).get("distance", 0.0)) / 2.0
	for kind: Variant in spec.get("to", ["goal"]) as Array:
		for node: Node3D in mine.get(str(kind), []):
			if path(map, start.global_position, node.global_position, up, air).is_empty():
				findings.append(GVFinding.new("reach", GVFinding.FAIL, _fixer("reach"),
					"%s can't be %s from %s" % [node.name, "reached (walking and jumping)" if config.has("jump") else "walked to", start.name]).at(node.global_position))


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


# ------------------------------------------------------------------ collision against looks

## collision_vs_looks: horizontal rays across the area at body heights, once against the real
## collision and once against temporary copies of the drawn meshes. A collision hit with no drawn face
## near it is an invisible wall; a drawn face with no collision near it is a ghost (looks solid, walks
## through). A piece needs min_hits such hits to be reported (a stray ray is not a wall).
func collision_vs_looks(level: Node3D, rect: Rect2, spec: Dictionary, findings: Array[GVFinding]) -> void:
	var heights: Array = spec.get("heights", [0.4, 1.0, 1.7]) as Array
	var spacing: float = float(spec.get("spacing", 1.0))
	var min_hits: int = int(spec.get("min_hits", 8))
	var drawn_only: Variant = spec.get("drawn_only", ["*water*"])
	var invisible_ok: Variant = spec.get("invisible_ok", ["*blocker*", "*trigger*", "*invisible_ok*"])
	var copies: Array[StaticBody3D] = []
	for found: Node in level.find_children("*", "MeshInstance3D", true, false):
		var visual := found as MeshInstance3D
		if visual.mesh == null or not visual.is_visible_in_tree() or visual.visibility_range_begin > 0.0:
			continue
		var box: AABB = visual.global_transform * visual.get_aabb()
		if not Rect2(box.position.x, box.position.z, box.size.x, box.size.z).intersects(rect.grow(1.0), true):
			continue
		var owner_node: Node = GVLevelChecks._top_piece(visual, level)
		if GVLevelChecks.named_like(visual.name, drawn_only) or GVLevelChecks.named_like(owner_node.name, drawn_only):
			continue
		var faces: PackedVector3Array = visual.mesh.get_faces()
		if faces.is_empty():
			continue
		var shape := ConcavePolygonShape3D.new()
		shape.set_faces(faces)
		var body := StaticBody3D.new()
		body.collision_layer = VISUAL_LAYER
		body.collision_mask = 0
		body.set_meta("gv_owner", String(owner_node.name))
		var shape_node := CollisionShape3D.new()
		shape_node.shape = shape
		body.add_child(shape_node)
		host.add_child(body)
		body.global_transform = visual.global_transform
		copies.append(body)
	await host.get_tree().physics_frame
	await host.get_tree().physics_frame
	var space: PhysicsDirectSpaceState3D = host.get_world_3d().direct_space_state
	var solid_mask: int = mask & ~VISUAL_LAYER
	var invisible: Dictionary[String, int] = {}
	var ghost: Dictionary[String, int] = {}
	var where: Dictionary[String, Vector3] = {}
	var rays: int = 0
	for h: Variant in heights:
		var y: float = float(h)
		var lines: Array[PackedVector3Array] = []
		var z: float = rect.position.y + spacing * 0.5
		while z < rect.end.y:
			lines.append(PackedVector3Array([Vector3(rect.position.x - 0.5, y, z), Vector3(rect.end.x + 0.5, y, z)]))
			z += spacing
		var x: float = rect.position.x + spacing * 0.5
		while x < rect.end.x:
			lines.append(PackedVector3Array([Vector3(x, y, rect.position.y - 0.5), Vector3(x, y, rect.end.y + 0.5)]))
			x += spacing
		for line: PackedVector3Array in lines:
			for ends: Array in [[line[0], line[1]], [line[1], line[0]]]:
				rays += 1
				var solid: Array[Dictionary] = _hits(space, ends[0] as Vector3, ends[1] as Vector3, solid_mask, level)
				var seen: Array[Dictionary] = _hits(space, ends[0] as Vector3, ends[1] as Vector3, VISUAL_LAYER, level)
				for hit: Dictionary in solid:
					if GVLevelChecks.named_like(str(hit["owner"]), invisible_ok) or GVLevelChecks.named_like(str(hit["name"]), invisible_ok):
						continue
					if not _near(seen, float(hit["d"]), MATCH_SOLID):
						invisible[hit["owner"]] = invisible.get(hit["owner"], 0) + 1
						where[hit["owner"]] = hit["at"]
				for hit: Dictionary in seen:
					if not _near(solid, float(hit["d"]), MATCH_SEEN):
						ghost[hit["owner"]] = ghost.get(hit["owner"], 0) + 1
						where["ghost " + str(hit["owner"])] = hit["at"]
	for body: StaticBody3D in copies:
		body.queue_free()
	for owner_name: String in invisible:
		if invisible[owner_name] >= min_hits:
			findings.append(GVFinding.new("collision_vs_looks", GVFinding.FAIL, _fixer("collision_vs_looks"),
				"invisible wall: %s blocks where nothing is drawn (%d of %d rays)" % [owner_name, invisible[owner_name], rays]).at(where[owner_name]))
	for owner_name: String in ghost:
		if ghost[owner_name] >= min_hits:
			findings.append(GVFinding.new("collision_vs_looks", GVFinding.FAIL, _fixer("collision_vs_looks"),
				"ghost: %s is drawn but has no collision there, so bodies walk through it (%d of %d rays)" % [owner_name, ghost[owner_name], rays]).at(where["ghost " + owner_name]))


## Every front-face hit along a ray: {"d": distance from `from`, "at", "owner", "name"}. Continues just
## past each hit (rays from inside a shape don't hit it), so a body with several shapes is hit at each.
func _hits(space: PhysicsDirectSpaceState3D, from: Vector3, to: Vector3, layers: int, level: Node) -> Array[Dictionary]:
	var out: Array[Dictionary] = []
	var dir: Vector3 = (to - from).normalized()
	var start: Vector3 = from
	for i: int in 64:
		var query := PhysicsRayQueryParameters3D.create(start, to, layers)
		query.hit_back_faces = false
		var hit: Dictionary = space.intersect_ray(query)
		if hit.is_empty():
			break
		var at: Vector3 = hit["position"]
		var collider := hit["collider"] as Node
		var owner_name: String = ""
		if collider != null and collider.has_meta("gv_owner"):
			owner_name = str(collider.get_meta("gv_owner"))
		elif collider != null and level.is_ancestor_of(collider):
			owner_name = String(GVLevelChecks._top_piece(collider, level).name)
		if not owner_name.is_empty():
			out.append({"d": from.distance_to(at), "at": at, "owner": owner_name, "name": String(collider.name)})
		start = at + dir * 0.01
		if from.distance_to(start) >= from.distance_to(to):
			break
	return out


static func _near(hits: Array[Dictionary], d: float, slack: float) -> bool:
	for hit: Dictionary in hits:
		if absf(float(hit["d"]) - d) <= slack:
			return true
	return false
