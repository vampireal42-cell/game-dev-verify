class_name GVLevelChecks
extends RefCounted
## The level audit's checks that read the level's pieces, meshes and physics (no navmesh needed),
## plus sightlines. Called by GVLevelAudit for each area; each appends GVFinding objects.
##
## A "piece" is an instanced scene placed in the level (a node with a scene file), taken at its top:
## the pieces inside a placed scene are part of it. The level root itself is not a piece.
##
## Config keys under "checks" (all optional; a check runs only when its key is present):
##   "floating":  {"ground_y": 0.0, "touch": 0.05, "skip": ["*lamp*"], "allow_platforms": false}
##                pickups (an Area3D and no physics body: coins, keys) float by design and are skipped;
##                "allow_platforms" lets solid pieces float too (a platformer's floating platforms)
##   "doubled":   {"slack": 0.05}
##   "grid":      {"step": 2.0, "slack": 0.02, "quarter_turns": true, "skip": ["*leaf*"]}
##   "budget":    {"tris": 250000, "meshes": 450, "lights": 6, "shadow_lights": 2, "shapes": 450}
##   "z_fight":   {"min_area": 0.25, "min_floor_area": 0.5, "max_tris": 20000}
##                smaller overlaps (m²) are slivers at joints, too small to notice; flat faces need more
##   "sightlines": {"eye": 1.6, "rays": 16, "open_share": 0.6, "tight_median": 9.0}
##                areas say which they are: {"name": .., "rect": .., "kind": "open" | "tight"}
##   "collision_vs_looks": {"heights": [0.4, 1.0, 1.7], "spacing": 1.0, "min_hits": 8,
##                "drawn_only": ["*water*"], "invisible_ok": ["*blocker*", "*trigger*"]}

## A placed piece: its node, scene, world box (merged meshes) and transform.
class Piece:
	var node: Node3D
	var scene: String
	var box: AABB
	var has_mesh: bool

	func _init(piece_node: Node3D, piece_box: AABB, meshed: bool) -> void:
		node = piece_node
		scene = piece_node.scene_file_path
		box = piece_box
		has_mesh = meshed


## Every placed piece in the level.
static func pieces_of(level: Node) -> Array[Piece]:
	var out: Array[Piece] = []
	_scan(level, level, out)
	return out


static func _scan(node: Node, level: Node, out: Array[Piece]) -> void:
	for child: Node in node.get_children():
		var spatial := child as Node3D
		if spatial != null and not child.scene_file_path.is_empty():
			var box := AABB()
			var first: bool = true
			for found: Node in [child] + child.find_children("*", "MeshInstance3D", true, false):
				var visual := found as MeshInstance3D
				if visual == null or visual.mesh == null:
					continue
				var global: AABB = visual.global_transform * visual.get_aabb()
				box = global if first else box.merge(global)
				first = false
			out.append(Piece.new(spatial, box, not first))
			continue
		_scan(child, level, out)


## Pieces whose position (or box centre, if they have meshes) is in the area's rect.
static func in_area(pieces: Array[Piece], rect: Rect2) -> Array[Piece]:
	var out: Array[Piece] = []
	for piece: Piece in pieces:
		var at: Vector3 = piece.box.get_center() if piece.has_mesh else piece.node.global_position
		if rect.has_point(Vector2(at.x, at.z)):
			out.append(piece)
	return out


static func named_like(node_name: String, patterns: Variant) -> bool:
	var lowered: String = node_name.to_lower()
	for pattern: Variant in patterns as Array if patterns is Array else []:
		if lowered.match(str(pattern).to_lower()):
			return true
	return false


# ------------------------------------------------------------------ placement

## floating: every piece touches the ground or another piece.
static func floating(pieces: Array[Piece], everything: Array[Piece], spec: Dictionary, fixer: String, out: Array[GVFinding]) -> void:
	var ground: float = float(spec.get("ground_y", 0.0))
	var touch: float = float(spec.get("touch", 0.05))
	var allow_platforms: bool = bool(spec.get("allow_platforms", false))
	var floaters: int = 0
	for piece: Piece in pieces:
		if not piece.has_mesh or named_like(piece.node.name, spec.get("skip", [])):
			continue
		if piece.box.position.y <= ground + touch:
			continue
		var solid: bool = piece.node is PhysicsBody3D or not piece.node.find_children("*", "PhysicsBody3D", true, false).is_empty()
		var pickup: bool = not solid and (piece.node is Area3D or not piece.node.find_children("*", "Area3D", true, false).is_empty())
		if pickup or (solid and allow_platforms):
			continue
		var held: bool = false
		for other: Piece in everything:
			if other != piece and other.has_mesh and other.box.grow(touch).intersects(piece.box):
				held = true
				break
		if not held:
			floaters += 1
			out.append(GVFinding.new("floating", GVFinding.FAIL, fixer, "%s floats %.2f m above the ground, touching nothing" % [
				piece.node.name, piece.box.position.y - ground]).at(piece.box.get_center()))
	if floaters >= 8 and not allow_platforms:
		out.append(GVFinding.new("floating", GVFinding.NOTE, fixer, "%d pieces float: if floating platforms are the design (a platformer), set \"allow_platforms\": true in the floating check" % floaters))


## doubled: two copies of one scene at the same place and turn (they flicker and cost twice).
static func doubled(pieces: Array[Piece], spec: Dictionary, fixer: String, out: Array[GVFinding]) -> void:
	var slack: float = float(spec.get("slack", 0.05))
	for i: int in pieces.size():
		for j: int in range(i + 1, pieces.size()):
			var a: Piece = pieces[i]
			var b: Piece = pieces[j]
			if a.scene != b.scene:
				continue
			var ta: Transform3D = a.node.global_transform
			var tb: Transform3D = b.node.global_transform
			if ta.origin.distance_to(tb.origin) <= slack and ta.basis.is_equal_approx(tb.basis):
				out.append(GVFinding.new("doubled", GVFinding.FAIL, fixer, "%s and %s are the same piece in the same place" % [
					a.node.name, b.node.name]).at(ta.origin))


## grid: pieces stand on the grid step and are turned in quarter turns about Y only.
static func grid(pieces: Array[Piece], spec: Dictionary, fixer: String, out: Array[GVFinding]) -> void:
	var step: float = float(spec.get("step", 2.0))
	var slack: float = float(spec.get("slack", 0.02))
	var quarter: bool = bool(spec.get("quarter_turns", true))
	for piece: Piece in pieces:
		if named_like(piece.node.name, spec.get("skip", [])):
			continue
		var at: Vector3 = piece.node.global_position
		if not (on_step(at.x, step, slack) and on_step(at.z, step, slack)):
			out.append(GVFinding.new("grid", GVFinding.FAIL, fixer, "%s at (%.2f, %.2f) is off the %.1f m grid" % [
				piece.node.name, at.x, at.z, step]).at(at))
		if quarter:
			var euler: Vector3 = piece.node.global_basis.get_euler()
			var yaw_ok: bool = on_step(rad_to_deg(euler.y), 90.0, 0.5)
			var flat: bool = absf(euler.x) < 0.01 and absf(euler.z) < 0.01
			if not (yaw_ok and flat):
				out.append(GVFinding.new("grid", GVFinding.FAIL, fixer, "%s is turned %.1f° (wants quarter turns about Y)" % [
					piece.node.name, rad_to_deg(euler.y)]).at(at))


static func on_step(value: float, step: float, slack: float) -> bool:
	var off: float = fposmod(value, step)
	return off <= slack or step - off <= slack


# ------------------------------------------------------------------ cost

## budget: draw and physics cost of everything whose box centre is in the area.
static func budget(level: Node, rect: Rect2, spec: Dictionary, fixer: String, out: Array[GVFinding]) -> Dictionary:
	var numbers: Dictionary = {"tris": 0, "meshes": 0, "lights": 0, "shadow_lights": 0, "shapes": 0}
	for found: Node in level.find_children("*", "VisualInstance3D", true, false):
		var spatial := found as Node3D
		var at: Vector3 = spatial.global_position
		if not rect.has_point(Vector2(at.x, at.z)) or not spatial.is_visible_in_tree():
			continue
		var visual := found as MeshInstance3D
		if visual != null and visual.mesh != null:
			numbers["meshes"] = int(numbers["meshes"]) + 1
			numbers["tris"] = int(numbers["tris"]) + triangle_count(visual.mesh)
		var light := found as Light3D
		if light != null:
			numbers["lights"] = int(numbers["lights"]) + 1
			if light.shadow_enabled:
				numbers["shadow_lights"] = int(numbers["shadow_lights"]) + 1
	for found: Node in level.find_children("*", "CollisionShape3D", true, false):
		var shape_node := found as CollisionShape3D
		if shape_node.shape != null and rect.has_point(Vector2(shape_node.global_position.x, shape_node.global_position.z)):
			numbers["shapes"] = int(numbers["shapes"]) + 1
	for key: String in numbers:
		if spec.has(key) and int(numbers[key]) > int(spec[key]):
			out.append(GVFinding.new("budget", GVFinding.FAIL, fixer, "%d %s, budget %d" % [numbers[key], key.replace("_", " "), int(spec[key])]))
	return numbers


static func triangle_count(mesh: Mesh) -> int:
	var total: int = 0
	for s: int in mesh.get_surface_count():
		var arrays: Array = mesh.surface_get_arrays(s)
		var index: Variant = arrays[Mesh.ARRAY_INDEX]
		total += ((index as PackedInt32Array).size() if index != null else (arrays[Mesh.ARRAY_VERTEX] as PackedVector3Array).size()) / 3
	return total


# ------------------------------------------------------------------ z-fighting between pieces

## z_fight: faces of two different pieces (or plain meshes) in one plane, facing the same way, that
## overlap by at least min_area m² (min_floor_area for flat faces), and aren't buried in another solid.
static func z_fight(level: Node, rect: Rect2, spec: Dictionary, fixer: String, out: Array[GVFinding]) -> void:
	var min_area: float = float(spec.get("min_area", 0.25))
	var min_floor_area: float = float(spec.get("min_floor_area", 0.5))
	var max_tris: int = int(spec.get("max_tris", 20000))
	var tris: Array[Dictionary] = []
	var owners: Dictionary[Node, int] = {}
	for found: Node in level.find_children("*", "MeshInstance3D", true, false):
		var visual := found as MeshInstance3D
		if visual.mesh == null or not visual.is_visible_in_tree() or visual.visibility_range_begin > 0.0:
			continue
		var box: AABB = visual.global_transform * visual.get_aabb()
		if not Rect2(box.position.x, box.position.z, box.size.x, box.size.z).intersects(rect, true):
			continue
		var owner_node: Node = _top_piece(visual, level)
		if not owners.has(owner_node):
			owners[owner_node] = owners.size()
		var mesh_tris: Array[Dictionary] = mesh_triangles(visual)
		for tri: Dictionary in mesh_tris:
			tri["owner"] = owners[owner_node]
		tris.append_array(mesh_tris)
		if tris.size() > max_tris:
			out.append(GVFinding.new("z_fight", GVFinding.NOTE, fixer, "more than %d triangles: z-fighting checked on the first ones only" % max_tris))
			break
	var planes: Dictionary[String, Array] = {}
	for tri: Dictionary in tris:
		var n: Vector3 = tri["n"]
		var d: float = n.dot(tri["a"] as Vector3)
		var key: String = "%d,%d,%d,%d" % [roundi(n.x * 200.0), roundi(n.y * 200.0), roundi(n.z * 200.0), roundi(d * 250.0)]
		if not planes.has(key):
			planes[key] = []
		planes[key].append(tri)
	var reported: Dictionary[String, bool] = {}
	var names: Array = owners.keys()
	for key: String in planes:
		var group: Array = planes[key]
		for i: int in group.size():
			for j: int in range(i + 1, group.size()):
				var p: Dictionary = group[i]
				var q: Dictionary = group[j]
				if p["owner"] == q["owner"]:
					continue
				var pair: String = "%d-%d" % [mini(int(p["owner"]), int(q["owner"])), maxi(int(p["owner"]), int(q["owner"]))]
				if reported.has(pair):
					continue
				var spot: Vector3 = GVPieceCheck.overlap(p, q)
				var limit: float = min_floor_area if absf((p["n"] as Vector3).y) > 0.9 else min_area
				if spot.x == INF or _overlap_area(p, q) < limit:
					continue
				if GVPieceCheck.covered(spot, p["n"] as Vector3, tris):
					continue
				reported[pair] = true
				out.append(GVFinding.new("z_fight", GVFinding.FAIL, fixer, "%s and %s have overlapping faces in one plane at %s (z-fighting)" % [
					(names[int(p["owner"])] as Node).name, (names[int(q["owner"])] as Node).name, GVProbe.vec_text(spot)]).at(spot))


## The top placed piece a node belongs to. Outside placed scenes: the physics body holding it (a mesh
## under a StaticBody3D is named after the body), or the node itself.
static func _top_piece(node: Node, level: Node) -> Node:
	var top: Node = null
	var current: Node = node
	while current != null and current != level:
		if not current.scene_file_path.is_empty():
			top = current
		current = current.get_parent()
	if top != null:
		return top
	if node is CollisionObject3D:
		return node
	var parent: Node = node.get_parent()
	return parent if parent is CollisionObject3D else node


## A mesh instance's triangles in world space: {"a", "b", "c", "n"}.
static func mesh_triangles(visual: MeshInstance3D) -> Array[Dictionary]:
	var tris: Array[Dictionary] = []
	var xform: Transform3D = visual.global_transform
	for s: int in visual.mesh.get_surface_count():
		var arrays: Array = visual.mesh.surface_get_arrays(s)
		var verts: PackedVector3Array = arrays[Mesh.ARRAY_VERTEX]
		var index: PackedInt32Array = arrays[Mesh.ARRAY_INDEX] if arrays[Mesh.ARRAY_INDEX] != null else PackedInt32Array()
		var count: int = index.size() if not index.is_empty() else verts.size()
		for t: int in range(0, count - 2, 3):
			var a: Vector3 = xform * verts[index[t] if not index.is_empty() else t]
			var b: Vector3 = xform * verts[index[t + 1] if not index.is_empty() else t + 1]
			var c: Vector3 = xform * verts[index[t + 2] if not index.is_empty() else t + 2]
			var normal: Vector3 = (c - a).cross(b - a)
			if normal.length() < 1e-8:
				continue
			tris.append({"a": a, "b": b, "c": c, "n": normal.normalized()})
	return tris


static func _overlap_area(p: Dictionary, q: Dictionary) -> float:
	var n: Vector3 = p["n"]
	var u: Vector3 = n.cross(Vector3.UP if absf(n.y) < 0.9 else Vector3.RIGHT).normalized()
	var v: Vector3 = n.cross(u)
	var first := PackedVector2Array()
	var second := PackedVector2Array()
	for key: String in ["a", "b", "c"]:
		first.append(Vector2((p[key] as Vector3).dot(u), (p[key] as Vector3).dot(v)))
		second.append(Vector2((q[key] as Vector3).dot(u), (q[key] as Vector3).dot(v)))
	var area: float = 0.0
	for shape: PackedVector2Array in Geometry2D.intersect_polygons(first, second):
		area += absf(GVPieceCheck._area(shape))
	return area


# ------------------------------------------------------------------ sightlines

## sightlines: from a 3 x 3 grid of walkable points at eye height, rays all round to the area's edge.
## An "open" area must see at least open_share of its span somewhere; a "tight" one must have a
## median view under tight_median m. Areas without a "kind" are skipped.
static func sightlines(space: PhysicsDirectSpaceState3D, map: RID, rect: Rect2, kind: String, spec: Dictionary,
		mask: int, fixer: String, out: Array[GVFinding]) -> Dictionary:
	if kind != "open" and kind != "tight":
		return {}
	var eye: float = float(spec.get("eye", 1.6))
	var rays: int = int(spec.get("rays", 16))
	var lengths: Array[float] = []
	var centre: Vector2 = rect.get_center()
	for gx: int in [-1, 0, 1]:
		for gz: int in [-1, 0, 1]:
			var guess := Vector3(centre.x + gx * rect.size.x * 0.25, 0.3, centre.y + gz * rect.size.y * 0.25)
			var from: Vector3 = NavigationServer3D.map_get_closest_point(map, guess) + Vector3.UP * eye
			if not rect.has_point(Vector2(from.x, from.z)):
				continue
			for k: int in rays:
				var dir: Vector3 = Vector3.FORWARD.rotated(Vector3.UP, TAU * k / rays)
				var reach: float = _to_edge(from, dir, rect)
				var hit: Dictionary = space.intersect_ray(PhysicsRayQueryParameters3D.create(from, from + dir * reach, mask))
				lengths.append(reach if hit.is_empty() else from.distance_to(hit["position"] as Vector3))
	if lengths.is_empty():
		return {}
	lengths.sort()
	var longest: float = lengths[lengths.size() - 1]
	var median: float = lengths[lengths.size() / 2]
	var span: float = maxf(rect.size.x, rect.size.y)
	var open_share: float = float(spec.get("open_share", 0.6))
	var tight_median: float = float(spec.get("tight_median", 9.0))
	if kind == "open" and longest < span * open_share:
		out.append(GVFinding.new("sightlines", GVFinding.WARN, fixer, "open area, but the longest view is %.0f m of %.0f m (wants %.0f%%)" % [longest, span, open_share * 100.0]))
	if kind == "tight" and median > tight_median:
		out.append(GVFinding.new("sightlines", GVFinding.WARN, fixer, "tight area, but a typical view runs %.0f m (wants under %.0f m)" % [median, tight_median]))
	return {"longest": snappedf(longest, 0.1), "median": snappedf(median, 0.1)}


static func _to_edge(from: Vector3, dir: Vector3, rect: Rect2) -> float:
	var t: float = 1000.0
	if absf(dir.x) > 0.001:
		t = minf(t, ((rect.end.x if dir.x > 0.0 else rect.position.x) - from.x) / dir.x)
	if absf(dir.z) > 0.001:
		t = minf(t, ((rect.end.y if dir.z > 0.0 else rect.position.y) - from.z) / dir.z)
	return maxf(t, 0.0)
