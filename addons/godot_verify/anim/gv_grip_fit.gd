class_name GVGripFit
extends RefCounted
## Finds where a held item should sit in the hand: the position and rotation, relative to the hand bone,
## that keep it out of the body and the floor across every sampled frame of the fit clips, with its grip
## in the hand, its support point (a foregrip) at the other hand, and its barrel along the way the
## character faces in aim clips. The poses are sampled once; the search then runs on numbers only, so a
## try costs microseconds, not a frame. The result is applied and checked again with the real held
## check (GVAnimCheck) before it is reported, so a "fixed" is measured, not assumed.
## Uses the character config of GVAnimCheck; per held item, optional "fit":
##   {"clips": ["aim*"], "frames": 12, "points": 120, "max_evals": 2500}
## and "support_ik": true, or {"root": "LeftArm", "middle": "LeftForeArm", "end": "LeftHand", "slack": 0.97}
## (bones default to the support hand, its parent and grandparent): the other hand needn't already be on
## the foregrip, only able to reach it, and a TwoBoneIK3D puts it there. The fit then adds that IK
## (palm on the foregrip, elbow down and out) and the held and limb checks run again with it.
## clips default to the item's aim_clips and support_clips, else every clip.

const W_GRIP: float = 4.0

var config: Dictionary
var spec: Dictionary
var host: Node
## Filled by fit(): before/after measurements, the transform found, and what to do with it.
var result: Dictionary = {}

var _skeleton: Skeleton3D
var _player: AnimationPlayer
var _item: Node3D
var _hand: int = -1
var _frames: Array[Dictionary] = []
var _pts: PackedVector3Array = []  # item space, coarse, for the search
var _grip: Vector3
var _fore: Vector3
var _has_fore: bool = false
var _barrel: Vector3
var _up: Vector3
var _evals: int = 0
var _body: GVBodyMesh = null
var _pts_coarse: PackedVector3Array = []
var _use_skin: bool = false
## Support-hand IK: bones [root, middle, end], their reach (upper + lower + palm), the palm length.
var _ik: PackedInt32Array = []
var _reach: float = 0.0
var _palm_len: float = 0.0
var _palm_dir: int = SkeletonModifier3D.BONE_DIRECTION_FROM_PARENT


func _init(character_config: Dictionary, held_spec: Dictionary, host_node: Node) -> void:
	config = character_config
	spec = held_spec
	host = host_node


func fit_clips() -> Array:
	var f: Dictionary = spec.get("fit", {}) as Dictionary
	if f.has("clips"):
		return f["clips"] as Array
	var out: Array = (spec.get("aim_clips", []) as Array).duplicate()
	for c: Variant in spec.get("support_clips", []) as Array:
		if not out.has(c):
			out.append(c)
	return out if not out.is_empty() else ["*"]


func fit(root: Node3D) -> Dictionary:
	_skeleton = GVAnimCheck._find(root, str(config.get("skeleton", "")), "Skeleton3D") as Skeleton3D
	_player = GVAnimCheck._find(root, str(config.get("player", "")), "AnimationPlayer") as AnimationPlayer
	_item = root.get_node_or_null(str(spec.get("item", ""))) as Node3D
	_hand = _skeleton.find_bone(str(spec.get("hand", ""))) if _skeleton != null else -1
	if _skeleton == null or _player == null or _item == null or _hand < 0:
		result = {"error": "need a Skeleton3D, an AnimationPlayer, the item '%s' and the hand bone '%s'" % [spec.get("item", ""), spec.get("hand", "")]}
		return result
	var grip_node := _item.get_node_or_null(str(spec.get("grip", ""))) as Node3D
	var to_item: Transform3D = _item.global_transform.affine_inverse()
	_grip = to_item * grip_node.global_position if grip_node != null else Vector3.ZERO
	var support: Dictionary = spec.get("support", {}) as Dictionary
	var fore_node := _item.get_node_or_null(str(support.get("point", ""))) as Node3D if not support.is_empty() else null
	_has_fore = fore_node != null and _skeleton.find_bone(str(support.get("hand", ""))) >= 0
	_fore = to_item * fore_node.global_position if fore_node != null else Vector3.ZERO
	_barrel = GVAnimCheck.axis(str(spec.get("barrel", "+z")))
	_up = GVAnimCheck.axis(str(spec.get("up", "+y")))
	if _has_fore and spec.has("support_ik"):
		_setup_ik(support)
	var opts: Dictionary = spec.get("fit", {}) as Dictionary
	var world_pts: PackedVector3Array = GVAnimCheck.item_points(_item, 0.04, int(opts.get("points", 120)))
	_pts = PackedVector3Array()
	for p: Vector3 in world_pts:
		_pts.append(to_item * p)
	if str(config.get("body", "mesh")) != "capsules":
		_body = GVBodyMesh.build(_skeleton, spec.get("ignore_bones", [spec.get("hand", "")]) as Array, 3000)
	for k: int in range(0, _pts.size(), maxi(1, _pts.size() / 60)):
		_pts_coarse.append(_pts[k])
	await _sample(root, int(opts.get("frames", 12)))
	if _frames.is_empty():
		result = {"error": "no clip matches %s" % [fit_clips()]}
		return result
	var t0: Transform3D = _hand_world(_skeleton).affine_inverse() * _item.global_transform
	_use_skin = _body != null
	var before: Dictionary = measure(t0)
	_use_skin = false
	var best: Transform3D = search(t0, int(opts.get("max_evals", 2500)))
	if _body != null:
		# The search ran on capsules (fast); refine against the real skin, with fewer points.
		_use_skin = true
		var full: PackedVector3Array = _pts
		_pts = _pts_coarse
		best = search(best, _evals + int(opts.get("max_evals_skin", 400)), true)
		_pts = full
	var after: Dictionary = measure(best)
	_use_skin = false
	result = {"before": before, "after": after, "hand_space": best, "evals": _evals, "frames": _frames.size(),
		"per_clip": each_clip(best, int(opts.get("max_evals_per_clip", 800)))}
	_apply(best)
	if not _ik.is_empty():
		result["ik"] = add_ik(root)
		(result["ik"] as Dictionary).merge(reachable_span(best))
		(result["ik"] as Dictionary).merge(await aim_ik(root, result["ik"] as Dictionary))
	return result


## The IK can extend the hand only along one of its bone's axes, and the palm sits off that axis, so
## the palm misses its point by a few cm. Like a hand finding the grip, move the IK's target by the
## miss it leaves (measured in the item's space over the hold frames, where the arm can reach), twice.
func aim_ik(root: Node3D, ik: Dictionary) -> Dictionary:
	var target := _item.get_node_or_null("SupportIKTarget") as Marker3D
	if target == null:
		return {}
	var support: Dictionary = spec.get("support", {}) as Dictionary
	var bone: int = _skeleton.find_bone(str(support.get("hand", "")))
	var palm_cfg: Dictionary = support.get("palm", {}) as Dictionary
	var first: float = -1.0
	var last: float = 0.0
	var first_mean: float = -1.0
	var best_mean: float = INF
	var best_pos: Vector3 = target.position
	var mode: int = _player.callback_mode_process
	_player.callback_mode_process = AnimationMixer.ANIMATION_CALLBACK_MODE_PROCESS_MANUAL
	for round: int in 3:
		var miss := Vector3.ZERO
		var worst: float = 0.0
		var total: float = 0.0
		var n: int = 0
		for name: StringName in _player.get_animation_list():
			var clip: String = str(name)
			if not GVAnimCheck._any_match(clip, fit_clips()) or not GVAnimCheck._any_match(clip, spec.get("support_clips", ["*"]) as Array):
				continue
			var anim: Animation = _player.get_animation(name)
			_player.play(name)
			for k: int in 4:
				_player.seek(anim.length * (k + 0.5) / 4.0, true)
				var poses: Array[Transform3D] = await GVAnimCheck.capture_poses(_skeleton, host.get_tree())
				if poses[_ik[0]].origin.distance_to(target.global_position) > _reach * 0.97:
					continue  # out of reach: aiming better won't help, the span report covers it
				var palm: Vector3 = GVAnimCheck.palm_point(_skeleton, poses, bone, palm_cfg)
				var off: Vector3 = _item.global_transform.affine_inverse() * palm - _fore
				miss += off
				worst = maxf(worst, off.length())
				total += off.length()
				n += 1
		if n == 0:
			break
		if first < 0.0:
			first = worst
			first_mean = total / n
		# Keep the target only while it helps on average: the hand's twist comes from the clip, so the
		# miss can point a different way in every frame, and one shift can't take all of it away.
		if total / n < best_mean:
			best_mean = total / n
			best_pos = target.position
			last = worst
		if round == 2:
			break
		target.position -= miss / n
	target.position = best_pos
	_player.stop()
	_player.callback_mode_process = mode as AnimationMixer.AnimationCallbackModeProcess
	ik["tscn"] = str(ik["tscn"]).replace("@TARGET@", "%s, %s, %s" % [snappedf(target.position.x, 0.0001), snappedf(target.position.y, 0.0001), snappedf(target.position.z, 0.0001)])
	return {"palm_miss_before": maxf(first, 0.0), "palm_miss_after": last, "palm_mean_before": maxf(first_mean, 0.0),
		"palm_mean_after": best_mean if best_mean != INF else 0.0, "target": target.position}


## For items the game places in code every frame (no BoneAttachment3D): watches the scene run for
## `seconds`, then searches the correction C in the item's own space (item_world * C) that best puts the
## grip in the palm, keeps it out of the body, reaches the other hand and aims it. C goes on a node
## holding the item's meshes and markers, or into the holding code. Returns like fit(), plus
## "runtime": true; "hand_space" is C.
func fit_runtime(root: Node3D, seconds: float) -> Dictionary:
	_skeleton = GVAnimCheck._find(root, str(config.get("skeleton", "")), "Skeleton3D") as Skeleton3D
	_item = root.get_node_or_null(str(spec.get("item", ""))) as Node3D
	_hand = _skeleton.find_bone(str(spec.get("hand", ""))) if _skeleton != null else -1
	if _skeleton == null or _item == null or _hand < 0:
		result = {"error": "need a Skeleton3D, the item '%s' and the hand bone '%s'" % [spec.get("item", ""), spec.get("hand", "")]}
		return result
	await host.get_tree().process_frame  # let the scene's own code place the item once
	var grip_node := _item.get_node_or_null(str(spec.get("grip", ""))) as Node3D
	var to_item: Transform3D = _item.global_transform.affine_inverse()
	_grip = to_item * grip_node.global_position if grip_node != null else Vector3.ZERO
	var support: Dictionary = spec.get("support", {}) as Dictionary
	var fore_node := _item.get_node_or_null(str(support.get("point", ""))) as Node3D if not support.is_empty() else null
	var support_bone: int = _skeleton.find_bone(str(support.get("hand", "")))
	_has_fore = fore_node != null and support_bone >= 0
	_fore = to_item * fore_node.global_position if fore_node != null else Vector3.ZERO
	_barrel = GVAnimCheck.axis(str(spec.get("barrel", "+z")))
	_up = GVAnimCheck.axis(str(spec.get("up", "+y")))
	var opts: Dictionary = spec.get("fit", {}) as Dictionary
	_pts = PackedVector3Array()
	for p: Vector3 in GVAnimCheck.item_points(_item, 0.04, int(opts.get("points", 120))):
		_pts.append(to_item * p)
	var ignore: Array = spec.get("ignore_bones", [spec.get("hand", "")]) as Array
	var radii: Dictionary = GVAnimCheck.radii_for(config, _skeleton)
	var forward: Vector3 = (root.global_basis * _facing()).normalized()
	var started: int = Time.get_ticks_msec()
	var every: int = 0
	while (Time.get_ticks_msec() - started) / 1000.0 < seconds:
		var poses: Array[Transform3D] = await GVAnimCheck.capture_poses(_skeleton, host.get_tree())
		every += 1
		if every % 3 != 0:
			continue
		var segs: Array[Array] = []
		for i: int in _skeleton.get_bone_count():
			if GVAnimCheck._any_match(_skeleton.get_bone_name(i), ignore):
				continue
			for child: int in _skeleton.get_bone_children(i):
				segs.append([poses[i].origin, poses[child].origin, float(radii.get(_skeleton.get_bone_name(i), config.get("body_radius", 0.07))), _skeleton.get_bone_name(i)])
		# "hand" is the item's own frame here: the search moves the item relative to where the code put it.
		_frames.append({"clip": "(running)", "t": (Time.get_ticks_msec() - started) / 1000.0, "hand": _item.global_transform,
			"poses": poses, "segs": segs, "shoulder": Vector3.ZERO, "skin": {},
			"support": GVAnimCheck.palm_point(_skeleton, poses, support_bone, support.get("palm", {}) as Dictionary) if support_bone >= 0 else Vector3.INF,
			"palm": GVAnimCheck.palm_point(_skeleton, poses, _hand, spec.get("palm", {}) as Dictionary),
			"aim": GVAnimCheck._any_match("(running)", spec.get("aim_clips", []) as Array),
			"hold": GVAnimCheck._any_match("(running)", spec.get("support_clips", ["*"]) as Array), "forward": forward})
	if _frames.is_empty():
		result = {"error": "no frames sampled in %.1f s" % seconds}
		return result
	var before: Dictionary = measure(Transform3D.IDENTITY)
	# A correction can be anything, so start from the same spread of turns as a fresh fit.
	var best: Transform3D = search(Transform3D.IDENTITY, int(opts.get("max_evals", 2500)))
	var after: Dictionary = measure(best)
	result = {"before": before, "after": after, "hand_space": best, "evals": _evals, "frames": _frames.size(), "per_clip": [], "runtime": true}
	return result


## How far from the grip, along the grip-to-foregrip line, the support arm can reach in every hold
## frame with the item placed at `t`: where a foregrip could be. 0 if not even next to the grip.
func reachable_span(t: Transform3D) -> Dictionary:
	var dir: Vector3 = (_fore - _grip).normalized()
	var slack: float = float((spec["support_ik"] as Dictionary).get("slack", 0.97)) if spec["support_ik"] is Dictionary else 0.97
	var span: float = _fore.distance_to(_grip)
	var lo: float = INF
	var hi: float = -INF
	var blocker: String = ""
	var blocker_gap: float = -INF
	var frame_gap: Dictionary = {}
	var s: float = 0.0
	while s <= span + 0.3:
		var all_ok: bool = true
		for i: int in _frames.size():
			var f: Dictionary = _frames[i]
			if not bool(f["hold"]):
				continue
			var gap: float = ((f["hand"] as Transform3D) * t * (_grip + dir * s)).distance_to(f["shoulder"] as Vector3) - _reach * slack
			frame_gap[i] = minf(float(frame_gap.get(i, INF)), gap)
			if gap > 0.0:
				all_ok = false
		if all_ok:
			lo = minf(lo, s)
			hi = maxf(hi, s)
		s += 0.01
	for i: Variant in frame_gap:
		if float(frame_gap[i]) > blocker_gap:
			blocker_gap = float(frame_gap[i])
			var f: Dictionary = _frames[int(i)]
			blocker = "%s @ %.2f s" % [f["clip"], f["t"]]
	return {"span": span, "lo": lo if lo != INF else -1.0, "hi": hi if hi != -INF else -1.0,
		"blocker": blocker, "blocker_gap": maxf(blocker_gap, 0.0)}


## The support arm's bones (from "support_ik" or the support hand and its two parents), its reach and
## the palm: how far past the wrist the holding point is, and along which of the hand's axes.
func _setup_ik(support: Dictionary) -> void:
	var cfg: Dictionary = spec["support_ik"] as Dictionary if spec["support_ik"] is Dictionary else {}
	var end: int = _skeleton.find_bone(str(cfg.get("end", support.get("hand", ""))))
	var middle: int = _skeleton.find_bone(str(cfg["middle"])) if cfg.has("middle") else (_skeleton.get_bone_parent(end) if end >= 0 else -1)
	var top: int = _skeleton.find_bone(str(cfg["root"])) if cfg.has("root") else (_skeleton.get_bone_parent(middle) if middle >= 0 else -1)
	if end < 0 or middle < 0 or top < 0:
		return
	_ik = PackedInt32Array([top, middle, end])
	var rest: Array[Transform3D] = []
	for i: int in _skeleton.get_bone_count():
		rest.append(_skeleton.global_transform * _skeleton.get_bone_global_rest(i))
	var palm: Vector3 = GVAnimCheck.palm_point(_skeleton, rest, end, support.get("palm", {}) as Dictionary)
	_palm_len = rest[end].origin.distance_to(palm)
	_reach = rest[top].origin.distance_to(rest[middle].origin) + rest[middle].origin.distance_to(rest[end].origin) + _palm_len
	if _palm_len > 0.001:
		# The hand axis that points at the palm, as TwoBoneIK3D names it.
		var local: Vector3 = (rest[end].basis.inverse() * (palm - rest[end].origin)).normalized()
		var axes: Array[Vector3] = [Vector3.RIGHT, Vector3.LEFT, Vector3.UP, Vector3.DOWN, Vector3.BACK, Vector3.FORWARD]
		var best: int = 0
		for k: int in axes.size():
			if local.dot(axes[k]) > local.dot(axes[best]):
				best = k
		_palm_dir = [SkeletonModifier3D.BONE_DIRECTION_PLUS_X, SkeletonModifier3D.BONE_DIRECTION_MINUS_X, SkeletonModifier3D.BONE_DIRECTION_PLUS_Y,
			SkeletonModifier3D.BONE_DIRECTION_MINUS_Y, SkeletonModifier3D.BONE_DIRECTION_PLUS_Z, SkeletonModifier3D.BONE_DIRECTION_MINUS_Z][best]


## Adds a TwoBoneIK3D for the support arm with the foregrip as its target and a pole below and outside
## the shoulder (elbow down and out), to the live scene. Returns the nodes and the .tscn text for them.
func add_ik(root: Node3D) -> Dictionary:
	var shoulder: Vector3 = root.to_local((_skeleton.global_transform * _skeleton.get_bone_global_rest(_ik[0])).origin)
	var side: float = signf(shoulder.x) if absf(shoulder.x) > 0.001 else 1.0
	var arm: float = _reach - _palm_len
	var pole := Marker3D.new()
	pole.name = "SupportIKPole"
	root.add_child(pole)
	pole.position = shoulder + Vector3(side * 0.6 * arm, -1.0 * arm, 0.0)
	# The IK aims at its own marker on the item (aim_ik moves it to where the palm lands on the point).
	var target := Marker3D.new()
	target.name = "SupportIKTarget"
	_item.add_child(target)
	target.position = _fore
	var ik := TwoBoneIK3D.new()
	ik.name = "SupportIK"
	_skeleton.add_child(ik)
	ik.setting_count = 1
	ik.set_root_bone(0, _ik[0])
	ik.set_middle_bone(0, _ik[1])
	ik.set_end_bone(0, _ik[2])
	ik.set_target_node(0, ik.get_path_to(target))
	ik.set_pole_node(0, ik.get_path_to(pole))
	if _palm_len > 0.001:
		ik.set_extend_end_bone(0, true)
		ik.set_end_bone_direction(0, _palm_dir)
		ik.set_end_bone_length(0, _palm_len)
	var sk_path: String = str(root.get_path_to(_skeleton))
	var target_path: String = str(ik.get_path_to(target))
	var text: PackedStringArray = [
		'[node name="SupportIKTarget" type="Marker3D" parent="%s"]' % str(root.get_path_to(_item)),
		"transform = Transform3D(1, 0, 0, 0, 1, 0, 0, 0, 1, @TARGET@)",
		"",
		'[node name="SupportIKPole" type="Marker3D" parent="."]',
		"transform = Transform3D(1, 0, 0, 0, 1, 0, 0, 0, 1, %s, %s, %s)" % [snappedf(pole.position.x, 0.0001), snappedf(pole.position.y, 0.0001), snappedf(pole.position.z, 0.0001)],
		"",
		'[node name="SupportIK" type="TwoBoneIK3D" parent="%s"]' % sk_path,
		"setting_count = 1",
		'settings/0/target_node = NodePath("%s")' % target_path,
		'settings/0/pole_node = NodePath("%s")' % str(ik.get_path_to(pole)),
		'settings/0/root_bone_name = "%s"' % _skeleton.get_bone_name(_ik[0]),
		'settings/0/middle_bone_name = "%s"' % _skeleton.get_bone_name(_ik[1]),
		'settings/0/end_bone_name = "%s"' % _skeleton.get_bone_name(_ik[2]),
	]
	if _palm_len > 0.001:
		text.append_array(["settings/0/extend_end_bone = true", "settings/0/end_bone/direction = %d" % _palm_dir, "settings/0/end_bone/length = %s" % snappedf(_palm_len, 0.0001)])
	return {"bones": [_skeleton.get_bone_name(_ik[0]), _skeleton.get_bone_name(_ik[1]), _skeleton.get_bone_name(_ik[2])],
		"pole": pole.position, "palm_length": _palm_len, "reach": _reach, "tscn": "\n".join(text)}


## Each fit clip on its own, starting from the joint answer: if every clip fits alone but not
## together, the clips hold the item differently and one fixed placement can't suit them all; if a
## clip doesn't fit even alone, its pose can't (the other hand can't reach, the arm folds in).
func each_clip(joint: Transform3D, evals: int) -> Array[Dictionary]:
	var out: Array[Dictionary] = []
	var all: Array[Dictionary] = _frames
	var names: PackedStringArray = []
	for f: Dictionary in all:
		if not names.has(str(f["clip"])):
			names.append(str(f["clip"]))
	if names.size() < 2:
		return out
	for clip: String in names:
		_frames = all.filter(func(f: Dictionary) -> bool: return str(f["clip"]) == clip)
		var limit: int = _evals + evals
		var alone: Transform3D = search(joint, limit)
		out.append({"clip": clip, "alone": measure(alone), "joint": measure(joint), "hand_space": alone,
			"turn_deg": rad_to_deg(alone.basis.get_rotation_quaternion().angle_to(joint.basis.get_rotation_quaternion()))})
	_frames = all
	return out


func _hand_world(sk: Skeleton3D) -> Transform3D:
	return sk.global_transform * sk.get_bone_global_pose(_hand)


## Hand, body capsules, support hand and facing, at evenly spread frames of the fit clips.
func _sample(root: Node3D, per_clip: int) -> void:
	var ignore: Array = spec.get("ignore_bones", [spec.get("hand", "")]) as Array
	var radii: Dictionary = GVAnimCheck.radii_for(config, _skeleton)
	var palm: Dictionary = spec.get("palm", {}) as Dictionary
	var support_palm: Dictionary = (spec.get("support", {}) as Dictionary).get("palm", {}) as Dictionary
	var support_bone: int = _skeleton.find_bone(str((spec.get("support", {}) as Dictionary).get("hand", "")))
	var forward: Vector3 = (root.global_basis * _facing()).normalized()
	var mode: int = _player.callback_mode_process
	_player.callback_mode_process = AnimationMixer.ANIMATION_CALLBACK_MODE_PROCESS_MANUAL
	for name: StringName in _player.get_animation_list():
		var clip: String = str(name)
		if not GVAnimCheck._any_match(clip, fit_clips()) or GVAnimCheck._any_match(clip, config.get("skip_clips", ["RESET"]) as Array):
			continue
		var anim: Animation = _player.get_animation(name)
		var loops: bool = anim.loop_mode != Animation.LOOP_NONE
		_skeleton.reset_bone_poses()
		_player.play(name)
		for k: int in per_clip:
			var t: float = anim.length * k / maxf(per_clip - (0 if loops else 1), 1)
			_player.seek(minf(t, anim.length - (0.0005 if loops else 0.0)), true)
			var poses: Array[Transform3D] = await GVAnimCheck.capture_poses(_skeleton, host.get_tree())
			var bones: Array[Vector3] = []
			for p: Transform3D in poses:
				bones.append(p.origin)
			var segs: Array[Array] = []
			for i: int in _skeleton.get_bone_count():
				if GVAnimCheck._any_match(_skeleton.get_bone_name(i), ignore):
					continue
				for child: int in _skeleton.get_bone_children(i):
					segs.append([bones[i], bones[child], float(radii.get(_skeleton.get_bone_name(i), config.get("body_radius", 0.07))), _skeleton.get_bone_name(i)])
			_frames.append({"clip": clip, "t": t, "hand": poses[_hand], "poses": poses, "segs": segs,
				"shoulder": poses[_ik[0]].origin if not _ik.is_empty() else Vector3.ZERO,
				"skin": _body.pose(poses) if _body != null else {},
				"support": GVAnimCheck.palm_point(_skeleton, poses, support_bone, support_palm) if support_bone >= 0 else Vector3.INF,
				"palm": GVAnimCheck.palm_point(_skeleton, poses, _hand, palm),
				"aim": GVAnimCheck._any_match(clip, spec.get("aim_clips", []) as Array),
				"hold": GVAnimCheck._any_match(clip, spec.get("support_clips", ["*"]) as Array), "forward": forward})
	_player.stop()
	_player.callback_mode_process = mode as AnimationMixer.AnimationCallbackModeProcess


func _facing() -> Vector3:
	return GVAnimCheck.axis(str(config.get("forward", "+z")))


## Every measure for one placement `t` (item in hand space), over all sampled frames.
func measure(t: Transform3D, pts: PackedVector3Array = PackedVector3Array()) -> Dictionary:
	if pts.is_empty():
		pts = _pts
	var floor_y: float = float(config.get("floor_y", 0.0))
	var gap: float = 0.0
	var depth: float = 0.0
	var depth_sum: float = 0.0
	var depth_bone: String = ""
	var depth_at: String = ""
	var under: float = 0.0
	var support: float = 0.0
	var support_n: int = 0
	var aim: float = 0.0
	var roll: float = 0.0
	var reach: float = 0.0
	for f: Dictionary in _frames:
		var w: Transform3D = (f["hand"] as Transform3D) * t
		gap = maxf(gap, (w * _grip).distance_to(f["palm"] as Vector3))
		var deepest: float = 0.0
		var segs: Array[Array] = f["segs"] as Array[Array]
		for p: Vector3 in pts:
			var wp: Vector3 = w * p
			under = maxf(under, floor_y - wp.y)
			for s: Array in segs:
				var d: float = float(s[2]) - wp.distance_to(Geometry3D.get_closest_point_to_segment(wp, s[0] as Vector3, s[1] as Vector3))
				if d > deepest:
					deepest = d
					if d > depth:
						depth_bone = str(s[3])
						depth_at = "%s @ %.2f s" % [f["clip"], f["t"]]
		if _use_skin and not (f["skin"] as Dictionary).is_empty():
			for p: Vector3 in pts:
				var hit: Array = GVBodyMesh.depth_in(f["skin"] as Dictionary, w * p)
				if float(hit[0]) > deepest:
					deepest = float(hit[0])
					if deepest > depth:
						depth_bone = _skeleton.get_bone_name(int(hit[1])) + " (skin)"
						depth_at = "%s @ %.2f s" % [f["clip"], f["t"]]
		depth = maxf(depth, deepest)
		depth_sum += deepest
		if _has_fore and bool(f["hold"]):
			support += (w * _fore).distance_to(f["support"] as Vector3)
			support_n += 1
			if not _ik.is_empty():
				# Can the arm reach? Too far (past a slightly bent elbow) or folded tight both count.
				var d: float = (w * _fore).distance_to(f["shoulder"] as Vector3)
				var slack: float = float((spec["support_ik"] as Dictionary).get("slack", 0.97)) if spec["support_ik"] is Dictionary else 0.97
				reach = maxf(reach, maxf(d - _reach * slack, _reach * 0.3 - d))
		if bool(f["aim"]):
			aim = maxf(aim, rad_to_deg((w.basis * _barrel).angle_to(f["forward"] as Vector3)))
		if bool(f["aim"]) or (_has_fore and bool(f["hold"])):
			roll = maxf(roll, GVAnimCheck.roll_deg(w.basis * _barrel, w.basis * _up))
	return {"grip": gap, "depth": depth, "depth_mean": depth_sum / _frames.size(), "bone": depth_bone, "at": depth_at,
		"floor": under, "support": support / support_n if support_n > 0 else 0.0, "aim": aim, "roll": roll, "reach": maxf(reach, 0.0)}


func cost(m: Dictionary) -> float:
	_evals += 1
	var limits: Dictionary = config.get("limits", {}) as Dictionary
	var body: float = maxf(float(limits.get("body_depth", 0.01)), 0.005)
	var sup: Dictionary = spec.get("support", {}) as Dictionary
	var c: float = W_GRIP * pow(float(m["grip"]) / float(spec.get("max_gap", 0.04)), 2)
	c += pow(float(m["depth"]) / body, 2) + pow(float(m["depth_mean"]) / body, 2) + pow(float(m["floor"]) / body, 2)
	if _has_fore and not _ik.is_empty():
		# IK will move the hand: it only has to be reachable; staying near the clip's hand is a mild wish.
		c += pow(float(m["reach"]) / float(sup.get("max_gap", 0.05)), 2) + pow(float(m["support"]) / 0.3, 2) * 0.1
	elif _has_fore:
		c += pow(float(m["support"]) / float(sup.get("max_gap", 0.05)), 2)
	c += pow(float(m["aim"]) / float(spec.get("max_aim_deg", 10.0)), 2)
	c += pow(float(m["roll"]) / float(spec.get("max_roll_deg", 20.0)), 2)
	return c


## Placements worth starting from: where the item is now, one aimed from the poses (grip to foregrip
## along hand to support hand, or the barrel along the facing; its up kept up), and the 24 turns of the
## item that line its axes up with the hand's, each with the grip put back in the hand.
func starts(t0: Transform3D) -> Array[Transform3D]:
	var out: Array[Transform3D] = [t0]
	var mid: Dictionary = _frames[_frames.size() / 2]
	for f: Dictionary in _frames:
		if bool(f["aim"]) or (_has_fore and bool(f["hold"])):
			mid = f
			break
	var along_item: Vector3 = (_fore - _grip).normalized() if _has_fore else _barrel
	var along_world: Vector3 = ((mid["support"] as Vector3) - (mid["palm"] as Vector3)).normalized() if _has_fore and bool(mid["hold"]) else mid["forward"] as Vector3
	var world_basis: Basis = _frame(along_world, Vector3.UP) * _frame(along_item, _up).inverse()
	var aimed: Basis = (mid["hand"] as Transform3D).basis.inverse() * world_basis
	var palm_local: Vector3 = (mid["hand"] as Transform3D).affine_inverse() * (mid["palm"] as Vector3)
	out.append(Transform3D(aimed, palm_local - aimed * _grip))
	for x: int in 4:
		for y: int in 4:
			for z: int in 4:
				var b := Basis.from_euler(Vector3(x, y, z) * PI / 2.0)
				var dup: bool = false
				for o: Transform3D in out.slice(2):
					dup = dup or o.basis.is_equal_approx(b)
				if not dup:
					out.append(Transform3D(b, palm_local - b * _grip))
	return out


static func _frame(forward: Vector3, up: Vector3) -> Basis:
	var f: Vector3 = forward.normalized()
	var u: Vector3 = (up - f * up.dot(f))
	if u.length() < 0.001:
		u = Vector3.RIGHT - f * f.x
	u = u.normalized()
	return Basis(u.cross(f), u, f)  # right-handed: x = y × z


## Pattern search over position (m) and rotation (degrees about the hand's axes) from the best starts.
func search(t0: Transform3D, max_evals: int, from_here: bool = false) -> Transform3D:
	var ranked: Array[Array] = []
	for s: Transform3D in ([t0] as Array[Transform3D] if from_here else starts(t0)):
		ranked.append([cost(measure(s)), s])
	ranked.sort_custom(func(a: Array, b: Array) -> bool: return float(a[0]) < float(b[0]))
	var best: Transform3D = ranked[0][1]
	var best_c: float = ranked[0][0]
	for start: Array in ranked.slice(0, 3):
		var t: Transform3D = start[1]
		var c: float = start[0]
		var step_m: float = 0.03
		var step_deg: float = 12.0
		while (step_m > 0.0005 or step_deg > 0.2) and _evals < max_evals:
			var moved: bool = false
			for dim: int in 6:
				for sign: float in [1.0, -1.0]:
					var trial: Transform3D = _nudge(t, dim, sign * (step_m if dim < 3 else deg_to_rad(step_deg)))
					var tc: float = cost(measure(trial))
					if tc < c - 1e-9:
						t = trial
						c = tc
						moved = true
			if not moved:
				step_m *= 0.5
				step_deg *= 0.5
		if c < best_c:
			best = t
			best_c = c
	return best


## A small move of the item in hand space: along an axis, or a turn about the grip.
func _nudge(t: Transform3D, dim: int, amount: float) -> Transform3D:
	if dim < 3:
		var d := Vector3.ZERO
		d[dim] = amount
		return Transform3D(t.basis, t.origin + d)
	var ax := Vector3.ZERO
	ax[dim - 3] = 1.0
	var pivot: Vector3 = t * _grip
	var r := Basis(ax, amount)
	return Transform3D(r * t.basis, pivot + r * (t.origin - pivot))


## Puts the item where the search found. With a BoneAttachment3D on the hand that is the item's own
## transform; otherwise the parent doesn't follow the hand, so the value only holds for this pose.
func _apply(t: Transform3D) -> void:
	var parent := _item.get_parent() as BoneAttachment3D
	var attached: bool = parent != null and parent.bone_name == _skeleton.get_bone_name(_hand) and not parent.override_pose
	result["attached"] = attached
	if attached:
		_item.transform = t
	else:
		_item.global_transform = _hand_world(_skeleton) * t
	result["local"] = _item.transform


## The value as a .tscn line writes it: the basis row by row, then the origin, 5 decimals.
static func transform_text(t: Transform3D) -> String:
	var b: Basis = t.basis
	var parts: PackedStringArray = []
	for v: float in [b.x.x, b.y.x, b.z.x, b.x.y, b.y.y, b.z.y, b.x.z, b.y.z, b.z.z, t.origin.x, t.origin.y, t.origin.z]:
		var text: String = ("%.5f" % v).rstrip("0").trim_suffix(".")
		parts.append("0" if text == "-0" or text.is_empty() else text)
	return "Transform3D(%s)" % ", ".join(parts)
