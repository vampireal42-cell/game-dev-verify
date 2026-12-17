class_name GVBodyMesh
extends RefCounted
## The character's real skin, for "is this point inside the body?": the skinned meshes bound to a
## skeleton, skinned on the CPU for a given pose (as the GPU would draw them), with their normals.
## A point is inside when it lies behind the nearest skin vertex (against its normal). Capsules along
## bones miss what bodies actually have (a head's shape, a hat, a belly, a coat); this doesn't.
## Vertices that follow ignored bones (the hands holding the item) are left out.

const CELL: float = 0.06
const REACH: float = 0.12

var skeleton: Skeleton3D
## Per kept vertex: rest position, rest normal, up to 4 (bone, bind pose, weight).
var _pos := PackedVector3Array()
var _nrm := PackedVector3Array()
var _bones := PackedInt32Array()
var _binds: Array[Transform3D] = []
var _weights := PackedFloat32Array()
var _top := PackedInt32Array()


## The body of `skeleton`, keeping at most `max_vertices` vertices; null if it has no skinned mesh.
static func build(sk: Skeleton3D, ignore: Array, max_vertices: int = 5000) -> GVBodyMesh:
	var body := GVBodyMesh.new()
	body.skeleton = sk
	var owner_node: Node = sk.owner if sk.owner != null else sk.get_parent()
	var total: int = 0
	var meshes: Array[MeshInstance3D] = []
	for found: Node in owner_node.find_children("*", "MeshInstance3D", true, false):
		var mi := found as MeshInstance3D
		if mi.mesh != null and mi.skin != null and mi.get_node_or_null(mi.skeleton) == sk and mi.is_visible_in_tree():
			meshes.append(mi)
			for s: int in mi.mesh.get_surface_count():
				total += mi.mesh.surface_get_array_len(s)
	if meshes.is_empty():
		return null
	var step: int = maxi(1, total / max_vertices)
	for mi: MeshInstance3D in meshes:
		var bind_bone: PackedInt32Array = []
		for b: int in mi.skin.get_bind_count():
			var bb: int = mi.skin.get_bind_bone(b)
			bind_bone.append(bb if bb >= 0 else sk.find_bone(mi.skin.get_bind_name(b)))
		for s: int in mi.mesh.get_surface_count():
			var arrays: Array = mi.mesh.surface_get_arrays(s)
			if arrays[Mesh.ARRAY_BONES] == null or arrays[Mesh.ARRAY_WEIGHTS] == null or arrays[Mesh.ARRAY_NORMAL] == null:
				continue
			var verts: PackedVector3Array = arrays[Mesh.ARRAY_VERTEX]
			var norms: PackedVector3Array = arrays[Mesh.ARRAY_NORMAL]
			var vb: PackedInt32Array = arrays[Mesh.ARRAY_BONES]
			var vw: PackedFloat32Array = arrays[Mesh.ARRAY_WEIGHTS]
			var per: int = vb.size() / maxi(verts.size(), 1)
			for v: int in range(0, verts.size(), step):
				var top: int = -1
				var top_w: float = -1.0
				var picks: Array[int] = []
				for k: int in mini(per, 4):
					var bind: int = vb[v * per + k]
					var w: float = vw[v * per + k]
					if w <= 0.0 or bind < 0 or bind >= bind_bone.size() or bind_bone[bind] < 0:
						continue
					picks.append(bind)
					if w > top_w:
						top_w = w
						top = bind_bone[bind]
				if picks.is_empty() or GVAnimCheck._any_match(sk.get_bone_name(top), ignore):
					continue
				body._pos.append(verts[v])
				body._nrm.append(norms[v])
				body._top.append(top)
				for k: int in 4:
					var bind: int = picks[k] if k < picks.size() else picks[0]
					body._bones.append(bind_bone[bind])
					body._binds.append(mi.skin.get_bind_pose(bind))
					body._weights.append(vw[v * per + k] if k < picks.size() else 0.0)
	return body if not body._pos.is_empty() else null


func vertex_count() -> int:
	return _pos.size()


## Kept vertices per bone they mostly follow: bone -> Array of vertex indices, at most `per_bone`
## each (evenly spread), for limb-against-limb checks.
func by_bone(per_bone: int = 40) -> Dictionary:
	var all: Dictionary = {}
	for v: int in _top.size():
		if not all.has(_top[v]):
			all[_top[v]] = []
		(all[_top[v]] as Array).append(v)
	var out: Dictionary = {}
	for b: Variant in all:
		var list: Array = all[b] as Array
		var step: int = maxi(1, ceili(list.size() / float(per_bone)))
		var kept: Array = []
		for i: int in range(0, list.size(), step):
			kept.append(list[i])
		out[b] = kept
	return out


## How deep bone `a`'s skin goes into bone `b`'s skin (and b's into a's), in a posed skin: for each
## sampled vertex of one, the nearest vertex of the other and how far behind its normal it lies.
## Vertices more than REACH from the other's skin aren't measured, so a limb sunk deeper reads as at
## least as deep as its shallow side: enough to find it.
static func depth_between(skin: Dictionary, groups: Dictionary, a: int, b: int) -> float:
	return maxf(_one_way(skin, groups, a, b), _one_way(skin, groups, b, a))


static func _one_way(skin: Dictionary, groups: Dictionary, from: int, into: int) -> float:
	var posed: PackedVector3Array = skin["posed"]
	var normals: PackedVector3Array = skin["normals"]
	var grid: Dictionary = skin["grid"]
	var top: PackedInt32Array = skin["top"]
	var deepest: float = 0.0
	for v: Variant in groups.get(from, []) as Array:
		var p: Vector3 = posed[int(v)]
		var key := Vector3i(floori(p.x / CELL), floori(p.y / CELL), floori(p.z / CELL))
		var best: int = -1
		var best_d: float = REACH * REACH
		for x: int in range(-1, 2):
			for y: int in range(-1, 2):
				for z: int in range(-1, 2):
					var cell: Variant = grid.get(key + Vector3i(x, y, z))
					if cell == null:
						continue
					for w: Variant in cell as Array:
						if top[int(w)] != into:
							continue
						var d: float = p.distance_squared_to(posed[int(w)])
						if d < best_d:
							best_d = d
							best = int(w)
		if best >= 0:
			deepest = maxf(deepest, -(p - posed[best]).dot(normals[best]))
	return deepest


## Skins every kept vertex for `poses` (world-space bone poses, as GVAnimCheck.capture_poses gives).
## Returns the posed skin, for depth_in(): {"posed", "normals", "grid", "top"}.
func pose(poses: Array[Transform3D]) -> Dictionary:
	var posed := PackedVector3Array()
	var normals := PackedVector3Array()
	var grid: Dictionary = {}  # Vector3i -> Array of vertex indices (Arrays, not packed: lesson 26)
	posed.resize(_pos.size())
	normals.resize(_pos.size())
	for v: int in _pos.size():
		var p := Vector3.ZERO
		var n := Vector3.ZERO
		var wsum: float = 0.0
		for k: int in 4:
			var w: float = _weights[v * 4 + k]
			if w <= 0.0:
				continue
			var m: Transform3D = poses[_bones[v * 4 + k]] * _binds[v * 4 + k]
			p += (m * _pos[v]) * w
			n += (m.basis * _nrm[v]) * w
			wsum += w
		p /= maxf(wsum, 0.0001)
		posed[v] = p
		normals[v] = n.normalized()
		var key := Vector3i(floori(p.x / CELL), floori(p.y / CELL), floori(p.z / CELL))
		if not grid.has(key):
			grid[key] = []
		(grid[key] as Array).append(v)
	return {"posed": posed, "normals": normals, "grid": grid, "top": _top}


## How far `p` is inside a posed skin (0 when outside or nowhere near it), and the bone that skin follows.
static func depth_in(skin: Dictionary, p: Vector3) -> Array:
	var posed: PackedVector3Array = skin["posed"]
	var normals: PackedVector3Array = skin["normals"]
	var grid: Dictionary = skin["grid"]
	var key := Vector3i(floori(p.x / CELL), floori(p.y / CELL), floori(p.z / CELL))
	var best: int = -1
	var best_d: float = REACH * REACH
	for x: int in range(-1, 2):
		for y: int in range(-1, 2):
			for z: int in range(-1, 2):
				var cell: Variant = grid.get(key + Vector3i(x, y, z))
				if cell == null:
					continue
				for v: Variant in cell as Array:
					var d: float = p.distance_squared_to(posed[int(v)])
					if d < best_d:
						best_d = d
						best = int(v)
	if best < 0:
		return [0.0, -1]
	var behind: float = -(p - posed[best]).dot(normals[best])
	return [maxf(behind, 0.0), (skin["top"] as PackedInt32Array)[best]]
