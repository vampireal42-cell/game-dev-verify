class_name GVAnimCheck
extends RefCounted
## Checks a character's animations by sampling every clip frame by frame (or, for animation done in
## code, by letting the scene run): held items, feet, loops, pops, the AnimationTree and the rig.
## Works on any Skeleton3D + AnimationPlayer, whatever made the clips. Config for one character:
##   "scene": "res://char.tscn", "player": "AnimationPlayer", "skeleton": "Skeleton3D", "tree": "AnimationTree"
##                                   (paths are optional: the first of each type is used)
##   "clips": ["*"], "skip_clips": ["RESET"], "fps": 30, "floor_y": 0.0, "forward": "+z"
##   "feet": [{"bone": "LeftFoot", "sole": 0.05}]   sole = height of the bone above the sole at rest
##   "speeds": {"walk": 1.0}                         m/s the character moves while a clip plays (in-place clips)
##   "airborne": ["jump*"]                           clips allowed to leave the floor
##   "footstep_method": "footstep"                   method-track calls that should land on touchdowns
##   "held": [{"item": "Skeleton3D/HandAttachment/Gun", "grip": "Grip", "hand": "RightHand",
##             "max_gap": 0.04, "ignore_bones": ["RightHand", "RightForeArm", "RightArm"],
##             "support": {"hand": "LeftHand", "point": "Foregrip", "max_gap": 0.05},   second hand on the item
##             "support_clips": ["aim*"],          clips where the second hand should be on it (default all)
##             "barrel": "+z", "aim_clips": ["aim*"], "max_aim_deg": 10,  item axis that should point forward
##             "frame": "Child"   measure the item's axes on this child instead (a correction node)
##             "up": "+y", "max_roll_deg": 20,     item axis that should point up while aiming (not on its side)
##             "fit": {...}}]                     options for the grip-fit solver (see GVGripFit)
##   "limb_clip": {"min_segment": 0.05, "skip_hops": 1, "skip_pairs": [["LeftHand", "Spine"]], "bones": ["*"],
##                 "baseline_clips": ["Idle", "Walk"]}
##                                   limbs through the body: capsules along bones, measured beyond the rest pose
##                                   and beyond the most each pair overlaps in the baseline clips (clips the
##                                   user has looked at and accepted: flesh squashes at joints, tubes don't)
##   "body_radius": 0.07, "radii": {"Spine": 0.15}  capsules along each bone to its child, for "through the body"
##   "body": "mesh" | "capsules"     what "into the body" is measured against: the skinned mesh itself
##                                   (default when the character has one; capsules still cover the deep core)
##                                   or capsules along bones only. Also used by limb_clip: where two limbs
##                                   come within 15 cm, their skins say how deep they really go.
##   "radii": "auto", "radius_scale": 1.0, "radius_quantile": 0.5   or measure each bone's radius from the
##                                   skinned mesh (that quantile of the distances of the vertices it moves most
##                                   from its bone line; lower = the limb's core)
##   held "palm": {"toward": "RightHandMiddle1", "fraction": 0.6}  the grip point in the hand: part way from
##                                   the hand bone toward a knuckle bone (default: the hand bone itself);
##                                   the support hand takes the same "palm" inside "support"
##   bone names in ignore_bones, skip_pairs and limb_clip.bones may use * and ? (mixamorig_*Hand*)
##   "rig": {"bones": ["Hips", ...], "height": [1.4, 2.0], "left": "LeftFoot", "right": "RightFoot"}
##   "runtime": {"seconds": 3}                       also sample the scene running on its own (code animation)
##   "limits": {"stance": 0.25 (share of a moving clip each foot is planted), "contact": 0.02, "sink": 0.02, "float": 0.05, "slide": 0.05, "loop_m": 0.02,
##              "loop_deg": 5, "pop_deg": 45, "event_window": 0.1, "body_depth": 0.01, "floor_item": 0.0,
##              "limb_depth": 0.02}

const DEFAULT_LIMITS: Dictionary = {"stance": 0.25, "contact": 0.02, "sink": 0.02, "float": 0.05, "slide": 0.05, "loop_m": 0.02,
	"loop_deg": 5.0, "pop_deg": 45.0, "event_window": 0.1, "body_depth": 0.01, "floor_item": 0.0, "limb_depth": 0.02}

var config: Dictionary
var host: Node
var limits: Dictionary = {}
var findings: Array[GVFinding] = []
## Per clip: {"clip", "frames", "worst": {"check", "t", "amount"}}.
var clips_seen: Array[Dictionary] = []

var _root: Node3D
var _player: AnimationPlayer
var _skeleton: Skeleton3D
var _tree: AnimationTree
## Limb capsules: {"bone", "child", "radius"} and the pairs checked against each other: {"a", "b", "rest"}.
var _segments: Array[Dictionary] = []
## Capsule radius per bone name, from "radii" (a table or "auto") and "body_radius".
var radii: Dictionary = {}
## The worst value each held check saw over all clips: {"held_support": 0.03, ...} (metres or degrees).
var worst: Dictionary = {}
## The skinned body per held item (its own ignored bones left out), when "body" isn't "capsules".
var _bodies: Dictionary = {}
## The whole skin (nothing ignored) and its vertices per bone, for limb clipping against the skin.
var _limb_body: GVBodyMesh = null
var _limb_groups: Dictionary = {}
const SKIN_MARGIN: float = 0.15
var _pairs: Array[Dictionary] = []


func _init(character_config: Dictionary, host_node: Node) -> void:
	config = character_config
	host = host_node
	limits = DEFAULT_LIMITS.duplicate()
	limits.merge(config.get("limits", {}) as Dictionary, true)


func _lim(key: String) -> float:
	return float(limits[key])


func _add(check: String, level: String, text: String, clip: String = "", t: float = -1.0, amount: float = 0.0) -> void:
	var where: String = ""
	if not clip.is_empty():
		where = "%s%s: " % [clip, (" @ %.2f s" % t) if t >= 0.0 else ""]
	findings.append(GVFinding.new(check, level, "animation" if check != "rig" else "rig", where + text))
	if clip.is_empty():
		return
	for row: Dictionary in clips_seen:
		if row["clip"] == clip and (row["worst"] as Dictionary).is_empty() or row["clip"] == clip and amount > float((row["worst"] as Dictionary).get("amount", 0.0)):
			row["worst"] = {"check": check, "t": t, "amount": amount}


## Instantiates the character under host and checks it. Returns the findings.
func check_scene(scene: PackedScene) -> Array[GVFinding]:
	var root := scene.instantiate() as Node3D
	if root == null:
		findings.append(GVFinding.new("setup", GVFinding.FAIL, "", "the scene's root is not a Node3D"))
		return findings
	host.add_child(root)
	await check(root)
	root.queue_free()
	return findings


func check(root: Node3D) -> Array[GVFinding]:
	_root = root
	_player = _find(root, str(config.get("player", "")), "AnimationPlayer") as AnimationPlayer
	_skeleton = _find(root, str(config.get("skeleton", "")), "Skeleton3D") as Skeleton3D
	_tree = _find(root, str(config.get("tree", "")), "AnimationTree") as AnimationTree
	if _skeleton == null:
		findings.append(GVFinding.new("setup", GVFinding.FAIL, "", "no Skeleton3D found"))
		return findings
	radii = radii_for(config, _skeleton)
	for foot: Variant in config.get("feet", []) as Array:  # a foot the skeleton lacks would never be measured
		var foot_bone: String = str((foot as Dictionary).get("bone", ""))
		if _skeleton.find_bone(foot_bone) < 0:
			findings.append(GVFinding.new("setup", GVFinding.FAIL, "", "feet: no bone '%s' in the skeleton: its feet aren't checked" % foot_bone))
	if str(config.get("body", "mesh")) != "capsules":
		var held_list: Array = config.get("held", []) as Array
		for h: int in held_list.size():
			var hs: Dictionary = held_list[h] as Dictionary
			var body: GVBodyMesh = GVBodyMesh.build(_skeleton, hs.get("ignore_bones", [hs.get("hand", "")]) as Array)
			if body != null:
				_bodies[str(hs.get("item", ""))] = body
	check_rig()
	if config.has("limb_clip"):
		build_limbs()
	if _tree != null:
		check_tree()
	if _player != null:
		if _tree != null:
			_tree.active = false
		var mode: int = _player.callback_mode_process
		_player.callback_mode_process = AnimationMixer.ANIMATION_CALLBACK_MODE_PROCESS_MANUAL
		for clip: String in clip_names():
			await check_clip(clip)
		_player.stop()
		_player.callback_mode_process = mode as AnimationMixer.AnimationCallbackModeProcess
	if config.has("runtime"):
		await check_runtime(float((config["runtime"] as Dictionary).get("seconds", 3.0)))
	return findings


static func _find(root: Node, path: String, type: String) -> Node:
	if not path.is_empty():
		return root.get_node_or_null(path)
	var all: Array[Node] = root.find_children("*", type, true, false)
	return all[0] if not all.is_empty() else null


## Baseline clips (limb_clip.baseline_clips) come first: they set the allowances the others are judged by.
func clip_names() -> PackedStringArray:
	var out: PackedStringArray = []
	var base: Array = (config.get("limb_clip", {}) as Dictionary).get("baseline_clips", []) as Array
	var want: Array = config.get("clips", ["*"]) as Array
	var skip: Array = config.get("skip_clips", ["RESET"]) as Array
	for clip: StringName in _player.get_animation_list():
		var name: String = str(clip)
		if _any_match(name, want) and not _any_match(name, skip):
			out.append(name)
	if not base.is_empty():
		var first: PackedStringArray = []
		var rest: PackedStringArray = []
		for name: String in out:
			(first if _any_match(name, base) else rest).append(name)
		first.append_array(rest)
		return first
	return out


static func _any_match(text: String, globs: Array) -> bool:
	for g: Variant in globs:
		if text.match(str(g)):
			return true
	return false


# --- sampling --------------------------------------------------------------------------------------

## One frame's measurements: bone globals, feet soles, held item state.
func _sample() -> Dictionary:
	var bones: Array[Transform3D] = []
	var to_world: Transform3D = _skeleton.global_transform
	for i: int in _skeleton.get_bone_count():
		bones.append(to_world * _skeleton.get_bone_global_pose(i))
	var locals: Array[Transform3D] = []
	for i: int in _skeleton.get_bone_count():
		locals.append(_skeleton.get_bone_pose(i))
	var soles: Array[Vector3] = []
	for foot: Variant in config.get("feet", []) as Array:
		var spec: Dictionary = foot as Dictionary
		var idx: int = _skeleton.find_bone(str(spec.get("bone", "")))
		soles.append(bones[idx].origin - Vector3(0, float(spec.get("sole", 0.0)), 0) if idx >= 0 else Vector3(INF, INF, INF))
	var held: Array[Dictionary] = []
	for item_spec: Variant in config.get("held", []) as Array:
		held.append(_held_sample(item_spec as Dictionary, bones))
	return {"bones": bones, "locals": locals, "soles": soles, "held": held}


func _held_sample(spec: Dictionary, bones: Array[Transform3D]) -> Dictionary:
	var item := _root.get_node_or_null(str(spec.get("item", ""))) as Node3D
	if item == null:
		return {"missing": true}
	var out: Dictionary = {"missing": false}
	var grip_path: String = str(spec.get("grip", ""))
	var grip: Node3D = item.get_node_or_null(grip_path) as Node3D if not grip_path.is_empty() else item
	var hand: int = _skeleton.find_bone(str(spec.get("hand", "")))
	out["gap"] = grip.global_position.distance_to(palm_point(_skeleton, bones, hand, spec.get("palm", {}) as Dictionary)) if grip != null and hand >= 0 else 0.0
	var support: Dictionary = spec.get("support", {}) as Dictionary
	if not support.is_empty():
		var point := item.get_node_or_null(str(support.get("point", ""))) as Node3D
		var other: int = _skeleton.find_bone(str(support.get("hand", "")))
		out["support_gap"] = point.global_position.distance_to(palm_point(_skeleton, bones, other, support.get("palm", {}) as Dictionary)) if point != null and other >= 0 else INF
	# "frame": a child whose axes are the item's (a correction node under an item placed by code).
	var frame := item.get_node_or_null(str(spec.get("frame", ""))) as Node3D if spec.has("frame") else null
	var axes: Basis = (frame if frame != null else item).global_basis
	out["barrel"] = axes * axis(str(spec.get("barrel", "+z")))
	out["up"] = axes * axis(str(spec.get("up", "+y")))
	var points: PackedVector3Array = item_points(item)
	var lowest: float = INF
	for p: Vector3 in points:
		lowest = minf(lowest, p.y)
	out["lowest"] = lowest
	var ignore: Array = spec.get("ignore_bones", [spec.get("hand", "")]) as Array
	var depth: float = 0.0
	var bone_hit: String = ""
	for i: int in _skeleton.get_bone_count():
		var name: String = _skeleton.get_bone_name(i)
		if _any_match(name, ignore):
			continue
		for child: int in _skeleton.get_bone_children(i):
			var radius: float = float(radii.get(name, config.get("body_radius", 0.07)))
			var a: Vector3 = bones[i].origin
			var b: Vector3 = bones[child].origin
			for p: Vector3 in points:
				var d: float = radius - p.distance_to(Geometry3D.get_closest_point_to_segment(p, a, b))
				if d > depth:
					depth = d
					bone_hit = name
	var body: GVBodyMesh = _bodies.get(str(spec.get("item", ""))) as GVBodyMesh
	if body != null:
		var skin: Dictionary = body.pose(bones)
		for k: int in range(0, points.size(), 2):
			var hit: Array = GVBodyMesh.depth_in(skin, points[k])
			if float(hit[0]) > depth:
				depth = float(hit[0])
				bone_hit = _skeleton.get_bone_name(int(hit[1])) + " (skin)"
	out["depth"] = depth
	out["bone"] = bone_hit
	return out


## How far an item is turned on its side about its own barrel: the angle between its up axis and the
## world's up, both seen along the barrel (pitching the barrel up or down doesn't count).
static func roll_deg(barrel: Vector3, up: Vector3) -> float:
	var b: Vector3 = barrel.normalized()
	var want: Vector3 = Vector3.UP - b * Vector3.UP.dot(b)
	var have: Vector3 = up - b * up.dot(b)
	if want.length() < 0.001 or have.length() < 0.001:
		return 0.0
	return rad_to_deg(want.angle_to(have))


## The point a hand holds with: the hand bone, or part way toward a knuckle bone ("palm").
static func palm_point(skeleton: Skeleton3D, bones: Array[Transform3D], hand: int, palm: Dictionary) -> Vector3:
	var toward: int = skeleton.find_bone(str(palm.get("toward", ""))) if not palm.is_empty() else -1
	if toward < 0:
		return bones[hand].origin
	return bones[hand].origin.lerp(bones[toward].origin, float(palm.get("fraction", 0.6)))


## Radius per bone name: a "radii" table, or "auto" (measured from the skinned meshes), scaled by
## "radius_scale"; bones with nothing measured get "body_radius".
static func radii_for(cfg: Dictionary, skeleton: Skeleton3D) -> Dictionary:
	var raw: Variant = cfg.get("radii", {})
	var out: Dictionary = measure_radii(skeleton, float(cfg.get("radius_quantile", 0.5))) if str(raw) == "auto" else (raw as Dictionary).duplicate() if raw is Dictionary else {}
	var scale: float = float(cfg.get("radius_scale", 1.0))
	for k: Variant in out:
		out[k] = float(out[k]) * scale
	return out


## For every bone: the median distance from its bone line (to its nearest child) of the vertices it
## moves most, at the rest pose. A limb is roughly a tube around its bone, so that's its thickness.
static func measure_radii(skeleton: Skeleton3D, quantile: float = 0.5, max_vertices: int = 30000) -> Dictionary:
	var rest: Array[Transform3D] = []
	for i: int in skeleton.get_bone_count():
		rest.append(skeleton.global_transform * skeleton.get_bone_global_rest(i))
	var dists: Dictionary = {}  # bone -> Array of float (an Array, not a packed one: those are copied out of a Dictionary)
	var owner_node: Node = skeleton.owner if skeleton.owner != null else skeleton.get_parent()
	for found: Node in owner_node.find_children("*", "MeshInstance3D", true, false):
		var mi := found as MeshInstance3D
		if mi.mesh == null or mi.skin == null or mi.get_node_or_null(mi.skeleton) != skeleton:
			continue
		var bind_bone: PackedInt32Array = []
		for b: int in mi.skin.get_bind_count():
			var bb: int = mi.skin.get_bind_bone(b)
			bind_bone.append(bb if bb >= 0 else skeleton.find_bone(mi.skin.get_bind_name(b)))
		for s: int in mi.mesh.get_surface_count():
			var arrays: Array = mi.mesh.surface_get_arrays(s)
			var verts: PackedVector3Array = arrays[Mesh.ARRAY_VERTEX] as PackedVector3Array
			if arrays[Mesh.ARRAY_BONES] == null or arrays[Mesh.ARRAY_WEIGHTS] == null:
				continue
			var vb: PackedInt32Array = arrays[Mesh.ARRAY_BONES] as PackedInt32Array
			var vw: PackedFloat32Array = arrays[Mesh.ARRAY_WEIGHTS] as PackedFloat32Array
			var per: int = vb.size() / maxi(verts.size(), 1)
			var step: int = maxi(1, verts.size() / max_vertices)
			for v: int in range(0, verts.size(), step):
				var top: int = 0
				for k: int in per:
					if vw[v * per + k] > vw[v * per + top]:
						top = k
				var bind: int = vb[v * per + top]
				if bind < 0 or bind >= bind_bone.size() or bind_bone[bind] < 0:
					continue
				var bone: int = bind_bone[bind]
				var p: Vector3 = rest[bone] * (mi.skin.get_bind_pose(bind) * verts[v])
				var d: float = INF
				var kids: PackedInt32Array = skeleton.get_bone_children(bone)
				if kids.is_empty():
					d = p.distance_to(rest[bone].origin)
				for c: int in kids:
					d = minf(d, p.distance_to(Geometry3D.get_closest_point_to_segment(p, rest[bone].origin, rest[c].origin)))
				if not dists.has(bone):
					dists[bone] = []
				(dists[bone] as Array).append(d)
	var out: Dictionary = {}
	for bone: Variant in dists:
		var list: Array = dists[bone]
		if list.size() < 8:
			continue
		list.sort()
		out[skeleton.get_bone_name(int(bone))] = snappedf(float(list[clampi(int(list.size() * quantile), 0, list.size() - 1)]), 0.001)
	if out.is_empty():
		return out
	# Auto-rigged bodies often have bones no vertex follows most (an upper chest, a neck): those take
	# the mean of their parent's and children's radii, so the body has no hollow parts. Root first.
	for i: int in skeleton.get_bone_count():
		var name: String = skeleton.get_bone_name(i)
		if out.has(name):
			continue
		var near: Array[float] = []
		var parent: int = skeleton.get_bone_parent(i)
		if parent >= 0 and out.has(skeleton.get_bone_name(parent)):
			near.append(float(out[skeleton.get_bone_name(parent)]))
		var kids: Array[float] = []
		for c: int in skeleton.get_bone_children(i):
			if dists.has(c) and (dists[c] as Array).size() >= 8:
				kids.append(float(out[skeleton.get_bone_name(c)]))
		if not kids.is_empty():
			var sum: float = 0.0
			for k: float in kids:
				sum += k
			near.append(sum / kids.size())
		if not near.is_empty():
			out[name] = snappedf((near[0] + near[near.size() - 1]) / 2.0, 0.001)
	return out


## A unit axis from "+x", "-y", "+z"...
static func axis(name: String) -> Vector3:
	var v: Vector3 = {"x": Vector3.RIGHT, "y": Vector3.UP, "z": Vector3.BACK}.get(name.right(1), Vector3.BACK)
	return -v if name.begins_with("-") else v


## World-space points spread over the item's mesh surfaces, about `spacing` apart (at most `cap`).
## Vertices alone miss a long, plain part (a barrel is 8 corners) passing through the body between them.
static func item_points(item: Node3D, spacing: float = 0.03, cap: int = 800) -> PackedVector3Array:
	var out := PackedVector3Array()
	var meshes: Array[Node] = item.find_children("*", "MeshInstance3D", true, false)
	if item is MeshInstance3D:
		meshes.append(item)
	for found: Node in meshes:
		var mi := found as MeshInstance3D
		if mi.mesh == null or not mi.visible:
			continue
		for tri: PackedVector3Array in _triangles(mi.mesh):
			var a: Vector3 = mi.global_transform * tri[0]
			var b: Vector3 = mi.global_transform * tri[1]
			var c: Vector3 = mi.global_transform * tri[2]
			var n: int = clampi(ceili(maxf(a.distance_to(b), maxf(b.distance_to(c), c.distance_to(a))) / spacing), 1, 40)
			for i: int in n + 1:
				for j: int in n + 1 - i:
					var u: float = float(i) / n
					var v: float = float(j) / n
					out.append(a + (b - a) * u + (c - a) * v)
	if out.size() <= cap:
		return out
	var thin := PackedVector3Array()
	var step: float = float(out.size()) / cap
	for k: int in cap:
		thin.append(out[int(k * step)])
	return thin


static func _triangles(mesh: Mesh) -> Array[PackedVector3Array]:
	var tris: Array[PackedVector3Array] = []
	for s: int in mesh.get_surface_count():
		var arrays: Array = mesh.surface_get_arrays(s)
		var verts: PackedVector3Array = arrays[Mesh.ARRAY_VERTEX] as PackedVector3Array
		var index: PackedInt32Array = arrays[Mesh.ARRAY_INDEX] as PackedInt32Array if arrays[Mesh.ARRAY_INDEX] != null else PackedInt32Array()
		var count: int = index.size() if not index.is_empty() else verts.size()
		for t: int in range(0, count - 2, 3):
			if index.is_empty():
				tris.append(PackedVector3Array([verts[t], verts[t + 1], verts[t + 2]]))
			else:
				tris.append(PackedVector3Array([verts[index[t]], verts[index[t + 1]], verts[index[t + 2]]]))
	return tris


## One frame's measurements as the game shows them. Skeleton modifiers (IK, look-at, springs) change
## the pose only during the skeleton's update and put it back afterwards, so a pose read at any other
## time is the animation without them. Read inside skeleton_updated, after moving the bone attachments.
func _capture() -> Dictionary:
	# The second update after a seek: modifiers (an IK on a marker of a held item) aim at targets that
	# bone attachments move during the first, so the first is aimed at the previous sample's spot.
	var got: Array[Dictionary] = []
	var seen: Array[int] = [0]
	var grab := func() -> void:
		seen[0] += 1
		if seen[0] >= 2 and got.is_empty():
			for a: Node in _skeleton.find_children("*", "BoneAttachment3D", true, false):
				(a as BoneAttachment3D).on_skeleton_update()
			got.append(_sample())
	_skeleton.skeleton_updated.connect(grab)
	for k: int in 5:
		await host.get_tree().process_frame
		if not got.is_empty():
			break
	_skeleton.skeleton_updated.disconnect(grab)
	return got[0] if not got.is_empty() else _sample()


## Bone poses in world space as the game shows them (see _capture).
static func capture_poses(skeleton: Skeleton3D, tree: SceneTree) -> Array[Transform3D]:
	# The second update: modifiers aim at targets (an IK at a marker on a held item) that a bone
	# attachment moves only after the first one, so after a seek the first update aims at the old spot.
	var got: Array[Transform3D] = []
	var seen: Array[int] = [0]
	var grab := func() -> void:
		seen[0] += 1
		if seen[0] >= 2 and got.is_empty():
			for i: int in skeleton.get_bone_count():
				got.append(skeleton.global_transform * skeleton.get_bone_global_pose(i))
	skeleton.skeleton_updated.connect(grab)
	for k: int in 5:
		await tree.process_frame
		if not got.is_empty():
			break
	skeleton.skeleton_updated.disconnect(grab)
	if got.is_empty():
		for i: int in skeleton.get_bone_count():
			got.append(skeleton.global_transform * skeleton.get_bone_global_pose(i))
	return got


func _settle() -> void:
	await host.get_tree().process_frame
	await host.get_tree().process_frame


func check_clip(clip: String) -> void:
	var anim: Animation = _player.get_animation(clip)
	var fps: float = float(config.get("fps", 30.0))
	var count: int = maxi(2, ceili(anim.length * fps) + 1)
	var row: Dictionary = {"clip": clip, "frames": count, "worst": {}}
	clips_seen.append(row)
	_skeleton.reset_bone_poses()
	_player.play(clip)
	var samples: Array[Dictionary] = []
	var times: PackedFloat32Array = []
	var loops: bool = anim.loop_mode != Animation.LOOP_NONE
	# Seeking a looping clip to its length wraps to 0, so its last sample is taken just before the end.
	var last: float = anim.length - (0.0005 if loops else 0.0)
	for i: int in count:
		var t: float = minf(last, i / fps)
		_player.seek(t, true)
		samples.append(await _capture())
		times.append(t)
	_check_feet(clip, samples, times, loops, anim)
	_check_held(clip, samples, times)
	_check_pops(clip, samples, times)
	_check_limbs(clip, samples, times)
	if loops:
		_check_loop(clip, samples)


func check_runtime(seconds: float) -> void:
	if _tree != null and config.get("runtime_tree", true):
		_tree.active = true
	if _player != null:
		_player.callback_mode_process = AnimationMixer.ANIMATION_CALLBACK_MODE_PROCESS_IDLE
	var clip: String = "(running)"
	clips_seen.append({"clip": clip, "frames": 0, "worst": {}})
	var samples: Array[Dictionary] = []
	var times: PackedFloat32Array = []
	var started: int = Time.get_ticks_msec()
	while (Time.get_ticks_msec() - started) / 1000.0 < seconds:
		samples.append(await _capture())
		times.append((Time.get_ticks_msec() - started) / 1000.0)
	clips_seen[clips_seen.size() - 1]["frames"] = samples.size()
	_check_feet(clip, samples, times, false, null)
	_check_held(clip, samples, times)
	_check_pops(clip, samples, times)
	_check_limbs(clip, samples, times)


# --- checks ----------------------------------------------------------------------------------------

func _forward() -> Vector3:
	match str(config.get("forward", "+z")):
		"-z":
			return Vector3.FORWARD
		"+x":
			return Vector3.RIGHT
		"-x":
			return Vector3.LEFT
	return Vector3.BACK


func _check_feet(clip: String, samples: Array[Dictionary], times: PackedFloat32Array, loops: bool, anim: Animation) -> void:
	var feet: Array = config.get("feet", []) as Array
	if feet.is_empty():
		return
	var floor_y: float = float(config.get("floor_y", 0.0))
	var contact: float = floor_y + _lim("contact")
	var speed: float = float((config.get("speeds", {}) as Dictionary).get(clip, 0.0))
	var expected_v: Vector3 = -_forward() * speed
	var airborne: bool = _any_match(clip, config.get("airborne", []) as Array)
	var lowest_all: float = INF
	var touchdowns: Array[float] = []
	for f: int in feet.size():
		var foot_name: String = str((feet[f] as Dictionary).get("bone", ""))
		var worst_sink: float = 0.0
		var sink_t: float = 0.0
		var span_start: int = -1
		var worst_slide: float = 0.0
		var slide_t: float = 0.0
		var planted_frames: int = 0
		for i: int in samples.size():
			var sole: Vector3 = (samples[i]["soles"] as Array[Vector3])[f]
			lowest_all = minf(lowest_all, sole.y)
			if floor_y - sole.y > worst_sink:
				worst_sink = floor_y - sole.y
				sink_t = times[i]
			var planted: bool = sole.y <= contact
			planted_frames += 1 if planted else 0
			var was: bool = i > 0 and (samples[i - 1]["soles"] as Array[Vector3])[f].y <= contact
			if planted and not was and i > 0:
				touchdowns.append(times[i])
			if planted and span_start < 0:
				span_start = i
			if span_start >= 0 and (not planted or i == samples.size() - 1):
				var end: int = i if planted else i - 1
				var first: int = span_start + 1  # leave out touchdown and toe-off frames, where a foot still moves
				end -= 1
				var a: Vector3 = (samples[mini(first, samples.size() - 1)]["soles"] as Array[Vector3])[f]
				for k: int in range(first + 1, end + 1):
					var b: Vector3 = (samples[k]["soles"] as Array[Vector3])[f]
					var off: float = (Vector3(b.x - a.x, 0, b.z - a.z) - expected_v * (times[k] - times[first])).length()
					if off > worst_slide:
						worst_slide = off
						slide_t = times[k]
				span_start = -1
		if worst_sink > _lim("sink"):
			_add("foot_sink", GVFinding.FAIL, "%s goes %.2f m into the floor" % [foot_name, worst_sink], clip, sink_t, worst_sink)
		# A moving clip (walk, run) needs each foot on the floor for part of its cycle to push the character on;
		# one that only brushes the floor (the hips held still while the legs swing) can't be checked for
		# sliding either: it never stays planted.
		var share: float = float(planted_frames) / maxf(1.0, float(samples.size()))
		if speed > 0.0 and not airborne and share < _lim("stance"):
			_add("foot_no_stance", GVFinding.FAIL, "%s is on the floor for %d%% of the clip (a walk or run plants each foot for about a third to two thirds): lower the hips as the legs spread" % [foot_name, roundi(share * 100.0)], clip, -1.0, share)
		if worst_slide > _lim("slide") and not airborne:
			_add("foot_slide", GVFinding.FAIL, "%s slides %.2f m while planted (clip speed %.2f m/s; set \"speeds\" if it moves)" % [foot_name, worst_slide, speed], clip, slide_t, worst_slide)
		if loops and samples.size() > 1:
			var first: bool = (samples[0]["soles"] as Array[Vector3])[f].y <= contact
			var last: bool = (samples[samples.size() - 2]["soles"] as Array[Vector3])[f].y <= contact
			if first and not last:
				touchdowns.append(0.0)
	if not airborne and lowest_all - floor_y > _lim("float"):
		_add("foot_float", GVFinding.FAIL, "no foot touches the floor in the whole clip: lowest sole %.2f m above it" % (lowest_all - floor_y), clip, -1.0, lowest_all - floor_y)
	if anim == null or str(config.get("footstep_method", "")).is_empty():
		return
	var events: Array[float] = []
	for tr: int in anim.get_track_count():
		if anim.track_get_type(tr) != Animation.TYPE_METHOD:
			continue
		for k: int in anim.track_get_key_count(tr):
			if str(anim.method_track_get_name(tr, k)) == str(config["footstep_method"]):
				events.append(anim.track_get_key_time(tr, k))
	if events.is_empty():
		return
	var window: float = _lim("event_window")
	for e: float in events:
		if not _near(e, touchdowns, window, anim.length):
			_add("footstep_event", GVFinding.WARN, "footstep event at %.2f s with no foot landing within %.2f s" % [e, window], clip, e, 1.0)
	for td: float in touchdowns:
		if not _near(td, events, window, anim.length):
			_add("footstep_event", GVFinding.WARN, "a foot lands at %.2f s with no footstep event" % td, clip, td, 0.5)


static func _near(t: float, list: Array[float], window: float, length: float) -> bool:
	for other: float in list:
		var d: float = absf(t - other)
		if d <= window or (length > 0.0 and absf(d - length) <= window):
			return true
	return false


func _check_held(clip: String, samples: Array[Dictionary], times: PackedFloat32Array) -> void:
	var specs: Array = config.get("held", []) as Array
	var floor_y: float = float(config.get("floor_y", 0.0))
	for h: int in specs.size():
		var spec: Dictionary = specs[h] as Dictionary
		var item: String = str(spec.get("item", ""))
		var gap: float = 0.0
		var gap_t: float = 0.0
		var depth: float = 0.0
		var depth_t: float = 0.0
		var bone: String = ""
		var under: float = 0.0
		var under_t: float = 0.0
		var support: float = 0.0
		var support_t: float = 0.0
		var aim: float = 0.0
		var aim_t: float = 0.0
		var roll: float = 0.0
		var roll_t: float = 0.0
		var aiming: bool = _any_match(clip, spec.get("aim_clips", []) as Array)
		for i: int in samples.size():
			var s: Dictionary = (samples[i]["held"] as Array[Dictionary])[h]
			if bool(s.get("missing", false)):
				_add("held_item", GVFinding.FAIL, "held item '%s' not found" % item, clip)
				return
			if float(s["gap"]) > gap:
				gap = float(s["gap"])
				gap_t = times[i]
			if float(s["depth"]) > depth:
				depth = float(s["depth"])
				depth_t = times[i]
				bone = str(s["bone"])
			if floor_y - float(s["lowest"]) > under:
				under = floor_y - float(s["lowest"])
				under_t = times[i]
			if _any_match(clip, spec.get("support_clips", ["*"]) as Array) and float(s.get("support_gap", 0.0)) > support:
				support = float(s["support_gap"])
				support_t = times[i]
			if aiming:
				var deg: float = rad_to_deg((s["barrel"] as Vector3).angle_to(_root.global_basis * _forward()))
				if deg > aim:
					aim = deg
					aim_t = times[i]
				var tilt: float = roll_deg(s["barrel"] as Vector3, s["up"] as Vector3)
				if tilt > roll:
					roll = tilt
					roll_t = times[i]
		if gap > float(spec.get("max_gap", 0.04)):
			_add("held_grip", GVFinding.FAIL, "%s's grip is %.2f m from the hand" % [item.get_file(), gap], clip, gap_t, gap)
		if depth > _lim("body_depth"):
			_add("held_through_body", GVFinding.FAIL, "%s goes %.2f m into the body at %s" % [item.get_file(), depth, bone], clip, depth_t, depth)
		if under > _lim("floor_item"):
			_add("held_in_floor", GVFinding.FAIL, "%s goes %.2f m into the floor" % [item.get_file(), under], clip, under_t, under)
		for key: String in ["held_grip", "held_through_body", "held_support", "held_aim", "held_roll"]:
			var v: float = {"held_grip": gap, "held_through_body": depth, "held_support": support, "held_aim": aim, "held_roll": roll}[key]
			worst[key] = maxf(float(worst.get(key, 0.0)), v if v < INF else 99.0)
		var sup: Dictionary = spec.get("support", {}) as Dictionary
		if not sup.is_empty() and support > float(sup.get("max_gap", 0.05)):
			_add("held_support", GVFinding.FAIL, "%s's %s is %s from %s" % [item.get_file(), sup.get("point", "?"), "%.2f m" % support if support < INF else "not found", sup.get("hand", "?")], clip, support_t, minf(support, 10.0))
		if aiming and roll > float(spec.get("max_roll_deg", 20.0)):
			_add("held_roll", GVFinding.WARN, "%s is turned %.0f° on its side (its %s isn't up)" % [item.get_file(), roll, spec.get("up", "+y")], clip, roll_t, roll / 360.0)
		if aiming and aim > float(spec.get("max_aim_deg", 10.0)):
			_add("held_aim", GVFinding.WARN, "%s points %.0f° away from where the character faces (barrel %s)" % [item.get_file(), aim, spec.get("barrel", "+z")], clip, aim_t, aim / 360.0)


func _check_pops(clip: String, samples: Array[Dictionary], times: PackedFloat32Array) -> void:
	var limit: float = _lim("pop_deg") * (30.0 / maxf(float(config.get("fps", 30.0)), 1.0))
	var worst: float = 0.0
	var worst_t: float = 0.0
	var worst_bone: String = ""
	for i: int in range(1, samples.size()):
		var a: Array[Transform3D] = samples[i - 1]["locals"] as Array[Transform3D]
		var b: Array[Transform3D] = samples[i]["locals"] as Array[Transform3D]
		for bi: int in a.size():
			var deg: float = rad_to_deg(a[bi].basis.get_rotation_quaternion().angle_to(b[bi].basis.get_rotation_quaternion()))
			if deg > worst:
				worst = deg
				worst_t = times[i]
				worst_bone = _skeleton.get_bone_name(bi)
	if worst > limit:
		_add("pop", GVFinding.WARN, "%s turns %.0f° in one frame (limit %.0f°): a snap" % [worst_bone, worst, limit], clip, worst_t, worst / 360.0)


func _check_loop(clip: String, samples: Array[Dictionary]) -> void:
	var a: Array[Transform3D] = samples[0]["locals"] as Array[Transform3D]
	var b: Array[Transform3D] = samples[samples.size() - 1]["locals"] as Array[Transform3D]
	var moved: Array[Array] = []
	var worst: float = 0.0
	for i: int in a.size():
		var m: float = a[i].origin.distance_to(b[i].origin)
		var deg: float = rad_to_deg(a[i].basis.get_rotation_quaternion().angle_to(b[i].basis.get_rotation_quaternion()))
		if m > _lim("loop_m") or deg > _lim("loop_deg"):
			moved.append([maxf(m / _lim("loop_m"), deg / _lim("loop_deg")), "%s %s" % [_skeleton.get_bone_name(i), ("%.2f m" % m) if m > _lim("loop_m") else ("%.0f°" % deg)]])
			worst = maxf(worst, m + deg / 360.0)
	if moved.is_empty():
		return
	moved.sort_custom(func(x: Array, y: Array) -> bool: return float(x[0]) > float(y[0]))
	var parts: PackedStringArray = []
	for row: Array in moved.slice(0, 4):
		parts.append(str(row[1]))
	_add("loop", GVFinding.WARN, "loops with a jump: the last frame is off from the first by %s" % ", ".join(parts), clip, -1.0, worst)


## Capsules along every bone long enough to matter, and which pairs to test: not neighbours within
## skip_hops in the bone tree, not in skip_pairs. Each pair's overlap at rest is its allowance (a
## shoulder always overlaps the chest a little), so only overlap beyond the rest pose counts.
func build_limbs() -> void:
	var spec: Dictionary = config["limb_clip"] as Dictionary
	var min_len: float = float(spec.get("min_segment", 0.05))
	var globs: Array = spec.get("bones", ["*"]) as Array
	var rest: Array[Transform3D] = []
	for i: int in _skeleton.get_bone_count():
		# World space, like the samples: imported rigs often sit under a scaled root (0.01 for cm rigs).
		rest.append(_skeleton.global_transform * _skeleton.get_bone_global_rest(i))
	_segments.clear()
	for i: int in _skeleton.get_bone_count():
		var name: String = _skeleton.get_bone_name(i)
		if not _any_match(name, globs):
			continue
		for child: int in _skeleton.get_bone_children(i):
			if rest[i].origin.distance_to(rest[child].origin) >= min_len:
				_segments.append({"bone": i, "child": child, "radius": float(radii.get(name, config.get("body_radius", 0.07)))})
	var hops: int = int(spec.get("skip_hops", 1))
	var skip: Array = spec.get("skip_pairs", []) as Array
	_pairs.clear()
	for a: int in _segments.size():
		for b: int in range(a + 1, _segments.size()):
			var sa: Dictionary = _segments[a]
			var sb: Dictionary = _segments[b]
			if bone_hops(_skeleton, int(sa["bone"]), int(sb["bone"])) <= hops:
				continue
			var na: String = _skeleton.get_bone_name(int(sa["bone"]))
			var nb: String = _skeleton.get_bone_name(int(sb["bone"]))
			var skipped: bool = false
			for pair: Variant in skip:
				var pr: Array = pair as Array
				skipped = skipped or (_any_match(na, [pr[0]]) and _any_match(nb, [pr[1]])) or (_any_match(na, [pr[1]]) and _any_match(nb, [pr[0]]))
			if skipped:
				continue
			_pairs.append({"a": a, "b": b, "rest": _overlap(sa, sb, rest), "rest_skin": 0.0})
	# The skin: tubes are the fast first pass; where two limbs come within SKIN_MARGIN of each other,
	# the skin says how deep they really go (a belly, a coat, a big forearm).
	if str(spec.get("body", config.get("body", "mesh"))) != "capsules":
		_limb_body = GVBodyMesh.build(_skeleton, [], 6000)
		if _limb_body != null:
			_limb_groups = _limb_body.by_bone(40)
			var skin: Dictionary = _limb_body.pose(rest)
			for pair: Dictionary in _pairs:
				pair["rest_skin"] = _skin_overlap(pair, rest, skin)


## Steps between two bones in the bone tree.
static func bone_hops(skeleton: Skeleton3D, a: int, b: int) -> int:
	var up: Dictionary = {}
	var steps: int = 0
	var i: int = a
	while i >= 0:
		up[i] = steps
		steps += 1
		i = skeleton.get_bone_parent(i)
	steps = 0
	i = b
	while i >= 0:
		if up.has(i):
			return steps + int(up[i])
		steps += 1
		i = skeleton.get_bone_parent(i)
	return 999


## How deep two limbs' skins go into each other, where their capsules come close; 0 elsewhere.
func _skin_overlap(pair: Dictionary, bones: Array[Transform3D], skin: Dictionary) -> float:
	var sa: Dictionary = _segments[int(pair["a"])]
	var sb: Dictionary = _segments[int(pair["b"])]
	if skin.is_empty() or _overlap(sa, sb, bones) < -SKIN_MARGIN:
		return 0.0
	return GVBodyMesh.depth_between(skin, _limb_groups, int(sa["bone"]), int(sb["bone"]))


## How deep two capsules overlap (negative: the gap between them).
static func _overlap(sa: Dictionary, sb: Dictionary, bones: Array[Transform3D]) -> float:
	var close: PackedVector3Array = Geometry3D.get_closest_points_between_segments(
		bones[int(sa["bone"])].origin, bones[int(sa["child"])].origin, bones[int(sb["bone"])].origin, bones[int(sb["child"])].origin)
	return float(sa["radius"]) + float(sb["radius"]) - close[0].distance_to(close[1])


func _check_limbs(clip: String, samples: Array[Dictionary], times: PackedFloat32Array) -> void:
	if _pairs.is_empty():
		return
	if _any_match(clip, (config["limb_clip"] as Dictionary).get("baseline_clips", []) as Array):
		# An accepted clip: what it overlaps becomes allowed, for the clips checked after it.
		for s: Dictionary in samples:
			var bones: Array[Transform3D] = s["bones"] as Array[Transform3D]
			var skin: Dictionary = _limb_body.pose(bones) if _limb_body != null else {}
			for pair: Dictionary in _pairs:
				pair["rest"] = maxf(float(pair["rest"]), _overlap(_segments[int(pair["a"])], _segments[int(pair["b"])], bones))
				pair["rest_skin"] = maxf(float(pair["rest_skin"]), _skin_overlap(pair, bones, skin))
		return
	var worst: Dictionary = {}  # pair index -> [excess, t]
	for i: int in samples.size():
		var bones: Array[Transform3D] = samples[i]["bones"] as Array[Transform3D]
		var skin: Dictionary = _limb_body.pose(bones) if _limb_body != null else {}
		for p: int in _pairs.size():
			var pair: Dictionary = _pairs[p]
			var excess: float = _overlap(_segments[int(pair["a"])], _segments[int(pair["b"])], bones) - maxf(float(pair["rest"]), 0.0)
			if not skin.is_empty():
				excess = maxf(excess, _skin_overlap(pair, bones, skin) - float(pair["rest_skin"]))
			if excess > _lim("limb_depth") and excess > float((worst.get(p, [0.0, 0.0]) as Array)[0]):
				worst[p] = [excess, times[i]]
	if worst.is_empty():
		return
	# One line per pair of bones (a bone with several children has several capsules), limb first.
	var by_names: Dictionary = {}
	for p: Variant in worst:
		var pair: Dictionary = _pairs[int(p)]
		var a: int = int(_segments[int(pair["a"])]["bone"])
		var b: int = int(_segments[int(pair["b"])]["bone"])
		if _depth(b) > _depth(a):
			var swap: int = a
			a = b
			b = swap
		var key: String = "%s against %s" % [_skeleton.get_bone_name(a), _skeleton.get_bone_name(b)]
		if float((worst[p] as Array)[0]) > float((by_names.get(key, [0.0, 0.0]) as Array)[0]):
			by_names[key] = worst[p]
	var rows: Array = by_names.keys()
	rows.sort_custom(func(x: String, y: String) -> bool: return float((by_names[x] as Array)[0]) > float((by_names[y] as Array)[0]))
	var parts: PackedStringArray = []
	for key: Variant in rows.slice(0, 3):
		parts.append("%s %.2f m deep @ %.2f s" % [key, float((by_names[key] as Array)[0]), float((by_names[key] as Array)[1])])
	var top: Array = by_names[rows[0]] as Array
	_add("limb_clip", GVFinding.FAIL, "limbs pass through each other: %s%s" % [", ".join(parts), " (+%d more)" % (rows.size() - 3) if rows.size() > 3 else ""], clip, float(top[1]), float(top[0]))


func _depth(bone: int) -> int:
	var d: int = 0
	while _skeleton.get_bone_parent(bone) >= 0:
		bone = _skeleton.get_bone_parent(bone)
		d += 1
	return d


## The AnimationTree's state machines: states that can't be reached from Start, dead ends, cuts with
## no cross-fade, and clips that don't exist.
func check_tree() -> void:
	var root_node := _tree.tree_root as AnimationNodeStateMachine
	if root_node == null:
		return
	_check_machine(root_node, "")


func _check_machine(sm: AnimationNodeStateMachine, prefix: String) -> void:
	var states: PackedStringArray = []
	for prop: Dictionary in sm.get_property_list():
		var n: String = str(prop["name"])
		if n.begins_with("states/") and n.ends_with("/node"):
			states.append(n.get_slice("/", 1))
	var edges: Dictionary[String, PackedStringArray] = {}
	for i: int in sm.get_transition_count():
		var from: String = str(sm.get_transition_from(i))
		var to: String = str(sm.get_transition_to(i))
		if not edges.has(from):
			edges[from] = PackedStringArray()
		edges[from].append(to)
		var tr: AnimationNodeStateMachineTransition = sm.get_transition(i)
		if from != "Start" and to != "End" and tr.xfade_time <= 0.0 and tr.switch_mode != AnimationNodeStateMachineTransition.SWITCH_MODE_AT_END:
			_add("tree_snap", GVFinding.WARN, "%s%s -> %s cuts with no cross-fade (xfade_time 0)" % [prefix, from, to])
	var seen: Dictionary[String, bool] = {"Start": true}
	var queue: PackedStringArray = ["Start"]
	while not queue.is_empty():
		var s: String = queue[0]
		queue.remove_at(0)
		for to: String in edges.get(s, PackedStringArray()):
			if not seen.has(to):
				seen[to] = true
				queue.append(to)
	for s: String in states:
		if s == "Start" or s == "End":
			continue
		if not seen.has(s):
			_add("tree_unreachable", GVFinding.FAIL, "state %s%s can't be reached from Start" % [prefix, s])
		elif not edges.has(s) and sm.get_state_machine_type() != AnimationNodeStateMachine.STATE_MACHINE_TYPE_NESTED:
			_add("tree_dead_end", GVFinding.WARN, "state %s%s has no way out" % [prefix, s])
		var node: AnimationNode = sm.get_node(s)
		if node is AnimationNodeAnimation and _player != null:
			var clip: String = str((node as AnimationNodeAnimation).animation)
			if not _player.has_animation(clip):
				_add("tree_clip", GVFinding.FAIL, "state %s%s plays '%s', which the AnimationPlayer doesn't have" % [prefix, s, clip])
		elif node is AnimationNodeStateMachine:
			_check_machine(node as AnimationNodeStateMachine, prefix + s + "/")


## The rig at rest: required bones, standing height, facing and scale.
func check_rig() -> void:
	var rig: Dictionary = config.get("rig", {}) as Dictionary
	if rig.is_empty():
		return
	var missing: PackedStringArray = []
	for b: Variant in rig.get("bones", []) as Array:
		if _skeleton.find_bone(str(b)) < 0:
			missing.append(str(b))
	if not missing.is_empty():
		_add("rig", GVFinding.FAIL, "missing bones: %s (retargeted with a different bone map?)" % ", ".join(missing))
	var to_world: Transform3D = _skeleton.global_transform
	var top: float = -INF
	var bottom: float = INF
	for i: int in _skeleton.get_bone_count():
		var y: float = (to_world * _skeleton.get_bone_global_rest(i)).origin.y
		top = maxf(top, y)
		bottom = minf(bottom, y)
	for foot: Variant in config.get("feet", []) as Array:
		var spec: Dictionary = foot as Dictionary
		var idx: int = _skeleton.find_bone(str(spec.get("bone", "")))
		if idx >= 0:
			bottom = minf(bottom, (to_world * _skeleton.get_bone_global_rest(idx)).origin.y - float(spec.get("sole", 0.0)))
	var height: float = top - bottom
	if rig.has("height"):
		var range_h: Array = rig["height"] as Array
		if height < float(range_h[0]) or height > float(range_h[1]):
			_add("rig", GVFinding.FAIL, "stands %.2f m tall at rest (expected %s-%s m): wrong import scale?" % [height, range_h[0], range_h[1]])
	var s: Vector3 = _skeleton.global_transform.basis.get_scale()
	if not s.is_equal_approx(Vector3.ONE):
		_add("rig", GVFinding.NOTE, "the skeleton is scaled %s: clips made for scale 1 move %s times as far" % [GVProbe.vec_text(s), snappedf(s.y, 0.01)])
	var left: int = _skeleton.find_bone(str(rig.get("left", "")))
	var right: int = _skeleton.find_bone(str(rig.get("right", "")))
	if left >= 0 and right >= 0:
		var side: Vector3 = (to_world * _skeleton.get_bone_global_rest(left)).origin - (to_world * _skeleton.get_bone_global_rest(right)).origin
		var fwd: Vector3 = _forward()
		var expected_left: Vector3 = Vector3.UP.cross(fwd)
		if side.dot(expected_left) < 0.0:
			_add("rig", GVFinding.FAIL, "faces the wrong way: its left side is on the right for forward %s (rotate 180° on import)" % str(config.get("forward", "+z")))


## Short text lines: one per clip with its frame count and worst problem.
func lines() -> PackedStringArray:
	var out: PackedStringArray = []
	for row: Dictionary in clips_seen:
		var worst: Dictionary = row["worst"] as Dictionary
		out.append("%-22s %4d frames  %s" % [row["clip"], row["frames"], ("worst: %s%s" % [worst["check"], (" @ %.2f s" % worst["t"]) if float(worst["t"]) >= 0.0 else ""]) if not worst.is_empty() else "ok"])
	return out
