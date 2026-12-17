class_name GVPieceCheck
extends RefCounted
## Checks one modular kit piece (a scene) against the rules in a config. Per piece:
##   - structure: the root type, collision shapes on the world layer, two-sided trimesh collision;
##   - the collision box matches the mesh box (never short of it, not far past it);
##   - z-fighting: overlapping faces in one plane facing the same way, inside the piece and, for pieces
##     that join in runs, against a copy of itself butted on;
## and, when its rule asks:
##   - passes: which bodies get through (doorways, gates, tunnels); a must_fit body that can't is a fault;
##   - blocks: a wall or fence must stop the blocking body from both sides;
##   - top: a walkable top with no holes, no steep spots and the expected height;
##   - climb: a real CharacterBody3D walks from A to B and must arrive.
##
## Config (JSON object; everything optional but "rules" is where your game's knowledge goes):
##   "mask": 1                          physics layers that count as solid world
##   "bodies": {"small": [0.3, 1.0]}    body name -> [capsule radius, full height] in m
##   "must_fit": ["small"]              bodies that must get through every "passes" piece
##   "blocker": "small"                 body a "blocks" piece must stop (default: first must_fit)
##   "climber": "small"                 body that walks "climb" tests (default: first must_fit)
##   "max_slope": 40                    degrees, for "top"
##   "root_type": "StaticBody3D"        required root class ("" = any)
##   "skip_meshes": ["Fx*"]             mesh node name globs that are effects, not geometry
##   "ignore_near_only": false          leave drawn-only detail (meshes with a visibility_range_end and
##                                      no far stand-in in the piece) out of the collision-box compare
##   "rules": {"<piece name or glob>": {
##       "passes": [[x, y, z], [x, y, z]],      floor points either side, in the piece's space
##       "blocks": [[x, y, z], [x, y, z]],
##       "top": {"rect": [x0, z0, x1, z1], "low": 0.0, "high": 0.0},
##       "climb": {"from": [x, y, z], "to": [x, y, z], "grounds": [{"min": [..], "max": [..]}]},
##       "run": 4.0,                             spacing along +X when butted in a run (0 = stacked)
##       "no_collision": true }}                 drawn-only piece (water surface, decal...)

## Collision may stop at most this short of the mesh (m), and reach at most this far past it.
const SHORT_SLACK: float = 0.02
const LONG_SLACK: float = 0.35
## Z-fight: overlaps under this area (m²) are ignored; plane keys are rounded to these steps.
const MIN_OVERLAP: float = 0.0004
const NORMAL_STEPS: float = 200.0
const DISTANCE_STEPS: float = 500.0
## Z-fight: stop after this many tested pairs or found pairs per test (keeps big pieces fast).
const MAX_TESTED: int = 150
const MAX_FOUND: int = 12
## Top probes: an n x n grid (+1) of rays.
const TOP_GRID: int = 8
## A climb that ends further than this (m) from its goal fails.
const CLIMB_MISS: float = 0.3
const DEFAULT_BODY := Vector2(0.3, 1.0)

var config: Dictionary
var host: Node3D
var mask: int
var bodies: Dictionary[String, Vector2] = {}
var must_fit: PackedStringArray = []


func _init(piece_config: Dictionary, host_node: Node3D) -> void:
	config = piece_config
	host = host_node
	mask = int(config.get("mask", 1))
	var raw: Dictionary = config.get("bodies", {}) as Dictionary
	for key: Variant in raw:
		var pair: Array = raw[key] as Array
		bodies[str(key)] = Vector2(float(pair[0]), float(pair[1])) if pair.size() >= 2 else DEFAULT_BODY
	if bodies.is_empty():
		bodies["default"] = DEFAULT_BODY
	for item: Variant in config.get("must_fit", []) as Array:
		must_fit.append(str(item))
	if must_fit.is_empty():
		must_fit.append(bodies.keys()[0] as String)


## Checks the scene at `path`. Returns {"name", "path", "rule": bool, "faults": PackedStringArray,
## "notes": PackedStringArray}. The piece stands at the host's origin for the duration.
func check(path: String) -> Dictionary:
	var piece_name: String = path.get_file().get_basename()
	var rule: Dictionary = GVConfig.rule_for(config.get("rules", {}) as Dictionary, piece_name)
	var faults: PackedStringArray = []
	var notes: PackedStringArray = []
	var result: Dictionary = {"name": piece_name, "path": path, "rule": not rule.is_empty(), "faults": faults, "notes": notes}
	var scene := load(path) as PackedScene
	if scene == null:
		faults.append("does not load")
		return result
	var piece := scene.instantiate() as Node3D
	if piece == null:
		faults.append("root is not a Node3D")
		return result
	host.add_child(piece)
	var run: float = float(rule.get("run", -1.0))
	await host.get_tree().physics_frame
	await host.get_tree().physics_frame
	structure(piece, rule, faults)
	var own: Array[Dictionary] = triangles(piece, Transform3D.IDENTITY)
	if rule.has("run"):
		var along := Vector3(run, 0.0, 0.0) if run > 0.0 else Vector3(0.0, 2.0, 0.0)
		var after: Array[Dictionary] = triangles(piece, Transform3D(Basis.IDENTITY, along))
		var before: Array[Dictionary] = triangles(piece, Transform3D(Basis.IDENTITY, -along))
		var both: Array[Dictionary] = after.duplicate()
		both.append_array(before)
		z_fight(own, [], faults, "inside", both)
		z_fight(own, after, faults, "against the next piece in a run", before)
	else:
		z_fight(own, [], faults, "inside")
	var far: Array[Dictionary] = triangles(piece, Transform3D.IDENTITY, true)
	if not far.is_empty():
		z_fight(far, [], faults, "inside the far stand-in")
	var space: PhysicsDirectSpaceState3D = host.get_world_3d().direct_space_state
	if rule.has("passes"):
		_passes(space, rule["passes"] as Array, faults, notes)
	if rule.has("blocks"):
		_blocks(space, rule["blocks"] as Array, faults)
	if rule.has("top"):
		_top(space, rule["top"] as Dictionary, faults)
	if rule.has("climb"):
		await _climb(rule["climb"] as Dictionary, faults)
	if rule.is_empty():
		notes.append("no rule: structure and z-fighting only")
	piece.queue_free()
	await host.get_tree().physics_frame
	return result


# ------------------------------------------------------------------ structure and collision

func structure(piece: Node3D, rule: Dictionary, faults: PackedStringArray) -> void:
	var root_type: String = str(config.get("root_type", "StaticBody3D"))
	if not root_type.is_empty() and not piece.is_class(root_type):
		faults.append("root is a %s, not a %s" % [piece.get_class(), root_type])
	var shapes: Array[CollisionShape3D] = []
	for found: Node in piece.find_children("*", "CollisionShape3D", true, false):
		var shape_node := found as CollisionShape3D
		if shape_node.shape != null and not shape_node.disabled:
			shapes.append(shape_node)
	if piece is CollisionShape3D:
		shapes.append(piece as CollisionShape3D)
	if bool(rule.get("no_collision", false)):
		if not shapes.is_empty():
			faults.append("marked no_collision but has %d collision shape(s)" % shapes.size())
		return
	if shapes.is_empty():
		faults.append("no collision shape")
		return
	var box := AABB()
	var first: bool = true
	for shape_node: CollisionShape3D in shapes:
		var owner_body := shape_node.get_parent() as CollisionObject3D
		if owner_body == null:
			faults.append("collision shape %s has no physics body parent" % shape_node.name)
		elif owner_body.collision_layer & mask == 0:
			faults.append("%s is not on the world collision layer (mask %d)" % [owner_body.name, mask])
		var concave := shape_node.shape as ConcavePolygonShape3D
		if concave != null and not concave.backface_collision:
			faults.append("collision %s is one-sided (backface_collision off)" % shape_node.name)
		var local: AABB = (piece.global_transform.affine_inverse() * shape_node.global_transform) * shape_box(shape_node.shape)
		box = local if first else box.merge(local)
		first = false
	var visual: AABB = mesh_box(piece)
	if visual.size == Vector3.ZERO:
		return
	var short: bool = box.position.x > visual.position.x + SHORT_SLACK or box.position.y > visual.position.y + SHORT_SLACK \
		or box.position.z > visual.position.z + SHORT_SLACK or box.end.x < visual.end.x - SHORT_SLACK \
		or box.end.y < visual.end.y - SHORT_SLACK or box.end.z < visual.end.z - SHORT_SLACK
	var long: bool = not visual.grow(LONG_SLACK).encloses(box)
	if short or long:
		faults.append("collision box %s doesn't match the mesh box %s (%s)" % [_box_text(box), _box_text(visual),
			"stops short of the mesh" if short else "reaches far past the mesh"])


## The box a collision shape covers in its own space.
static func shape_box(shape: Shape3D) -> AABB:
	var box := shape as BoxShape3D
	if box != null:
		return AABB(-box.size * 0.5, box.size)
	var debug: ArrayMesh = shape.get_debug_mesh()
	return debug.get_aabb() if debug != null else AABB()


## The merged box of the piece's geometry meshes (no effects, no far stand-ins), in the piece's space.
func mesh_box(piece: Node3D) -> AABB:
	var box := AABB()
	var first: bool = true
	var meshes: Array[Node] = piece.find_children("*", "MeshInstance3D", true, false)
	var near_only_is_detail: bool = bool(config.get("ignore_near_only", false))
	for found: Node in meshes:
		if (found as MeshInstance3D).visibility_range_begin > 0.0:
			near_only_is_detail = false  # a piece with a far stand-in ends all its near meshes at the switch
	for found: Node in meshes:
		var visual := found as MeshInstance3D
		if visual.mesh == null or _skipped(visual) or visual.visibility_range_begin > 0.0:
			continue
		if near_only_is_detail and visual.visibility_range_end > 0.0:
			continue
		var local: AABB = (piece.global_transform.affine_inverse() * visual.global_transform) * visual.get_aabb()
		box = local if first else box.merge(local)
		first = false
	return box


func _skipped(visual: MeshInstance3D) -> bool:
	for pattern: Variant in config.get("skip_meshes", []) as Array:
		if str(visual.name).match(str(pattern)):
			return true
	return false


# ------------------------------------------------------------------ bodies

func _passes(space: PhysicsDirectSpaceState3D, ends: Array, faults: PackedStringArray, notes: PackedStringArray) -> void:
	if ends.size() < 2:
		faults.append("rule error: passes needs two points")
		return
	var from: Vector3 = GVConfig.vec3(ends[0])
	var to: Vector3 = GVConfig.vec3(ends[1])
	var fits: PackedStringArray = []
	var stuck: PackedStringArray = []
	for body_name: String in bodies:
		var both_ways: bool = GVProbe.body_passes(space, from, to, bodies[body_name], mask) \
			and GVProbe.body_passes(space, to, from, bodies[body_name], mask)
		if both_ways:
			fits.append(body_name)
		else:
			stuck.append(body_name)
	notes.append("gets through: %s" % (", ".join(fits) if not fits.is_empty() else "nobody"))
	if not stuck.is_empty():
		notes.append("too big: %s" % ", ".join(stuck))
	for body_name: String in must_fit:
		if stuck.has(body_name):
			faults.append("%s can't get through" % body_name)


func _blocks(space: PhysicsDirectSpaceState3D, ends: Array, faults: PackedStringArray) -> void:
	if ends.size() < 2:
		faults.append("rule error: blocks needs two points")
		return
	var a: Vector3 = GVConfig.vec3(ends[0])
	var b: Vector3 = GVConfig.vec3(ends[1])
	var blocker: String = str(config.get("blocker", must_fit[0]))
	var body: Vector2 = bodies.get(blocker, DEFAULT_BODY)
	if GVProbe.body_passes(space, a, b, body, mask):
		faults.append("%s walks through it from %s to %s" % [blocker, GVProbe.vec_text(a), GVProbe.vec_text(b)])
	elif GVProbe.body_passes(space, b, a, body, mask):
		faults.append("%s walks through it from %s to %s" % [blocker, GVProbe.vec_text(b), GVProbe.vec_text(a)])


func _top(space: PhysicsDirectSpaceState3D, spec: Dictionary, faults: PackedStringArray) -> void:
	var area: Rect2 = GVConfig.ground_rect(spec.get("rect", []))
	var low: float = float(spec.get("low", 0.0))
	var high: float = float(spec.get("high", low))
	var max_slope: float = float(config.get("max_slope", 40.0))
	var holes: int = 0
	var steep: int = 0
	var off: int = 0
	for i: int in TOP_GRID + 1:
		for j: int in TOP_GRID + 1:
			var x: float = area.position.x + area.size.x * i / TOP_GRID
			var z: float = area.position.y + area.size.y * j / TOP_GRID
			var ray := PhysicsRayQueryParameters3D.create(Vector3(x, high + 2.0, z), Vector3(x, low - 2.0, z), mask)
			var hit: Dictionary = space.intersect_ray(ray)
			if hit.is_empty():
				holes += 1
				continue
			if rad_to_deg((hit["normal"] as Vector3).angle_to(Vector3.UP)) > max_slope:
				steep += 1
			var y: float = (hit["position"] as Vector3).y
			if y < low - 0.03 or y > high + 0.03:
				off += 1
	var probes: int = (TOP_GRID + 1) * (TOP_GRID + 1)
	if holes > 0:
		faults.append("%d of %d probes on its top fall through" % [holes, probes])
	if steep > 0:
		faults.append("%d of %d probes land on ground steeper than %.0f°" % [steep, probes, max_slope])
	if off > 0:
		faults.append("%d of %d probes land off the expected height %.2f-%.2f m" % [off, probes, low, high])


func _climb(spec: Dictionary, faults: PackedStringArray) -> void:
	var from: Vector3 = GVConfig.vec3(spec.get("from", []))
	var to: Vector3 = GVConfig.vec3(spec.get("to", []))
	var grounds: Array[AABB] = []
	if from.y >= -0.01:
		grounds.append(AABB(Vector3(-30.0, -1.0, -30.0), Vector3(60.0, 1.0, 60.0)))  # the floor it stands on
	for item: Variant in spec.get("grounds", []) as Array:
		grounds.append(GVConfig.aabb(item))
	var climber: String = str(config.get("climber", must_fit[0]))
	var miss: float = await GVProbe.walk(host, from, to, bodies.get(climber, DEFAULT_BODY), grounds, mask)
	if miss > CLIMB_MISS:
		faults.append("%s walking from %s to %s stops %.1f m short" % [climber, GVProbe.vec_text(from), GVProbe.vec_text(to), miss])


# ------------------------------------------------------------------ z-fighting

## Every visible triangle of the piece, in the piece's space moved by `offset`: {"a", "b", "c", "n"}.
## A far stand-in (drawn only from visibility_range_begin on) is never on screen with the full piece,
## so it is read on its own: far = true gives only those meshes.
func triangles(piece: Node3D, offset: Transform3D, far: bool = false) -> Array[Dictionary]:
	var tris: Array[Dictionary] = []
	for found: Node in piece.find_children("*", "MeshInstance3D", true, false):
		var visual := found as MeshInstance3D
		var mesh: Mesh = visual.mesh
		if mesh == null or (visual.visibility_range_begin > 0.0) != far or _skipped(visual):
			continue
		var xform: Transform3D = offset * (piece.global_transform.affine_inverse() * visual.global_transform)
		for s: int in mesh.get_surface_count():
			var arrays: Array = mesh.surface_get_arrays(s)
			var verts: PackedVector3Array = arrays[Mesh.ARRAY_VERTEX]
			var index: PackedInt32Array = arrays[Mesh.ARRAY_INDEX] if arrays[Mesh.ARRAY_INDEX] != null else PackedInt32Array()
			var count: int = index.size() if not index.is_empty() else verts.size()
			for t: int in range(0, count - 2, 3):
				var a: Vector3 = xform * verts[index[t] if not index.is_empty() else t]
				var b: Vector3 = xform * verts[index[t + 1] if not index.is_empty() else t + 1]
				var c: Vector3 = xform * verts[index[t + 2] if not index.is_empty() else t + 2]
				var normal: Vector3 = (c - a).cross(b - a)  # Godot: front faces wind clockwise
				if normal.length() < 1e-8:
					continue
				tris.append({"a": a, "b": b, "c": c, "n": normal.normalized()})
	return tris


## Faces in one plane, facing the same way, that overlap: they flicker. With `others`, only pairs
## across the two lists count (a piece against its neighbour). `cover` adds solids that can hide a
## pair (a face buried inside another solid is never seen).
func z_fight(tris: Array[Dictionary], others: Array[Dictionary], faults: PackedStringArray, where: String,
		cover: Array[Dictionary] = []) -> int:
	var planes: Dictionary[String, Array] = {}
	var everything: Array[Dictionary] = tris.duplicate()
	everything.append_array(others)
	var lowest: float = INF
	for tri: Dictionary in everything:
		lowest = minf(lowest, minf((tri["a"] as Vector3).y, minf((tri["b"] as Vector3).y, (tri["c"] as Vector3).y)))
	for tri: Dictionary in tris:
		if not _resting(tri, lowest):
			_bucket(planes, tri, 0)
	for tri: Dictionary in others:
		if not _resting(tri, lowest):
			_bucket(planes, tri, 1)
	everything.append_array(cover)
	var found: int = 0
	var tested: int = 0
	var example: String = ""
	for key: String in planes:
		var group: Array = planes[key]
		for i: int in group.size():
			for j: int in range(i + 1, group.size()):
				var p: Dictionary = group[i]
				var q: Dictionary = group[j]
				if not others.is_empty() and p["side"] == q["side"]:
					continue
				if tested >= MAX_TESTED or found >= MAX_FOUND:
					continue
				var spot: Vector3 = overlap(p, q)
				if spot.x == INF:
					continue
				tested += 1
				if covered(spot, p["n"] as Vector3, everything):
					continue
				found += 1
				if example.is_empty():
					example = "e.g. at %s facing %s" % [GVProbe.vec_text(spot), GVProbe.vec_text(p["n"] as Vector3)]
	if found > 0:
		faults.append("%d overlapping same-facing face pairs %s (z-fighting, %s)" % [found, where, example])
	return found


func _bucket(planes: Dictionary[String, Array], tri: Dictionary, side: int) -> void:
	var n: Vector3 = tri["n"]
	var d: float = n.dot(tri["a"] as Vector3)
	var key: String = "%d,%d,%d,%d" % [roundi(n.x * NORMAL_STEPS), roundi(n.y * NORMAL_STEPS), roundi(n.z * NORMAL_STEPS), roundi(d * DISTANCE_STEPS)]
	var entry: Dictionary = tri.duplicate()
	entry["side"] = side
	if not planes.has(key):
		planes[key] = []
	planes[key].append(entry)


## A face lying on the ground (or the piece's lowest level), facing down: never seen.
static func _resting(tri: Dictionary, lowest: float) -> bool:
	var n: Vector3 = tri["n"]
	var y: float = (tri["a"] as Vector3).y
	return n.y < -0.99 and (y <= 0.002 or y <= lowest + 0.002)


## Is the spot just in front of a face inside another solid? Along a ray from there, count the faces
## left (seen from behind) minus the faces entered (seen from the front): inside any closed shape, even
## shapes that overlap, more are left than entered. Two of three directions must agree.
static func covered(spot: Vector3, normal: Vector3, tris: Array[Dictionary]) -> bool:
	var start: Vector3 = spot + normal * 0.002
	var side: Vector3 = normal.cross(Vector3(0.37, 0.81, 0.45)).normalized()
	var inside: int = 0
	for dir: Vector3 in [normal, (normal + side).normalized(), (normal - side * 0.7 + normal.cross(side) * 0.6).normalized()]:
		var depth: int = 0
		for tri: Dictionary in tris:
			var hit: Variant = Geometry3D.ray_intersects_triangle(start, dir, tri["a"] as Vector3, tri["b"] as Vector3, tri["c"] as Vector3)
			if hit == null or ((hit as Vector3) - start).length() < 0.0005:
				continue
			depth += 1 if (tri["n"] as Vector3).dot(dir) > 0.0 else -1
		if depth > 0:
			inside += 1
	return inside >= 2


## Where two coplanar triangles overlap (the overlap's centre), or Vector3(INF, 0, 0) if they overlap
## by less than MIN_OVERLAP.
static func overlap(p: Dictionary, q: Dictionary) -> Vector3:
	var n: Vector3 = p["n"]
	var u: Vector3 = n.cross(Vector3.UP if absf(n.y) < 0.9 else Vector3.RIGHT).normalized()
	var v: Vector3 = n.cross(u)
	var first := PackedVector2Array()
	var second := PackedVector2Array()
	for key: String in ["a", "b", "c"]:
		var a: Vector3 = p[key]
		var b: Vector3 = q[key]
		first.append(Vector2(a.dot(u), a.dot(v)))
		second.append(Vector2(b.dot(u), b.dot(v)))
	if Geometry2D.is_polygon_clockwise(first):
		first.reverse()
	if Geometry2D.is_polygon_clockwise(second):
		second.reverse()
	var area: float = 0.0
	var centre := Vector2.ZERO
	for shape: PackedVector2Array in Geometry2D.intersect_polygons(first, second):
		var part: float = absf(_area(shape))
		var middle := Vector2.ZERO
		for point: Vector2 in shape:
			middle += point / shape.size()
		centre += middle * part
		area += part
	if area <= MIN_OVERLAP:
		return Vector3(INF, 0.0, 0.0)
	centre /= area
	var origin: Vector3 = n * n.dot(p["a"] as Vector3)
	return origin + u * centre.x + v * centre.y


static func _area(points: PackedVector2Array) -> float:
	var sum: float = 0.0
	for i: int in points.size():
		var a: Vector2 = points[i]
		var b: Vector2 = points[(i + 1) % points.size()]
		sum += a.x * b.y - b.x * a.y
	return sum * 0.5


static func _box_text(box: AABB) -> String:
	return "%s..%s" % [GVProbe.vec_text(box.position), GVProbe.vec_text(box.end)]
