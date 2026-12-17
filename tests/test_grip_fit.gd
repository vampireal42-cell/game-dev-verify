extends GVTest
## Limb clipping and the grip-fit solver on examples/fit: a figure holding a rifle in two hands, the
## rifle attached pointing back through the chest; clips with an arm through the chest and crossed legs.

## The rifle's right rotation in the right hand's space, from the example's generator (x, y, z, w).
const ANSWER := Quaternion(0.2697, -0.7342, -0.6063, 0.1434)


func _spec(overrides: Dictionary = {}) -> Dictionary:
	var errors: PackedStringArray = []
	var spec: Dictionary = ((GVConfig.load_json("res://examples/fit/fit.json", errors)["characters"] as Array)[0] as Dictionary).duplicate(true)
	spec.merge(overrides, true)
	return spec


func _root() -> Node3D:
	var root := (load("res://examples/fit/holder.tscn") as PackedScene).instantiate() as Node3D
	stage.add_child(root)
	return root


func _texts(findings: Array[GVFinding], check: String) -> PackedStringArray:
	var out: PackedStringArray = []
	for f: GVFinding in findings:
		if f.check == check:
			out.append(f.text)
	return out


func test_limb_clipping() -> void:
	var checker := GVAnimCheck.new(_spec(), stage)
	await checker.check(_root())
	var limbs: PackedStringArray = _texts(checker.findings, "limb_clip")
	assert_any_contains(limbs, "arm_through_chest @ 1.00 s: limbs pass through each other: LeftForeArm against Spine 0.11 m deep")
	assert_any_contains(limbs, "legs_cross @")
	assert_any_contains(limbs, "LeftLeg against RightLeg")
	assert_none_contains(limbs, "hold @", "the two-handed hold touches nothing it shouldn't")
	assert_none_contains(limbs, "idle @")


func test_limb_pairs_skip_neighbours() -> void:
	var checker := GVAnimCheck.new(_spec({"limb_clip": {"skip_pairs": [["LeftForeArm", "Spine"], ["LeftForeArm", "Hips"]]}}), stage)
	await checker.check(_root())
	assert_none_contains(_texts(checker.findings, "limb_clip"), "arm_through_chest")
	var sk := (_root().get_node("Skeleton3D") as Skeleton3D)
	assert_eq(GVAnimCheck.bone_hops(sk, sk.find_bone("LeftHand"), sk.find_bone("Spine")), 3)
	assert_eq(GVAnimCheck.bone_hops(sk, sk.find_bone("LeftUpLeg"), sk.find_bone("RightUpLeg")), 2)


func test_held_checks_see_the_bad_rifle() -> void:
	var checker := GVAnimCheck.new(_spec({"clips": ["hold"]}), stage)
	await checker.check(_root())
	assert_any_contains(_texts(checker.findings, "held_through_body"), "Rifle goes")
	assert_any_contains(_texts(checker.findings, "held_support"), "Rifle's Foregrip is")
	assert_any_contains(_texts(checker.findings, "held_aim"), "Rifle points")


func test_roll() -> void:
	assert_almost(GVAnimCheck.roll_deg(Vector3.BACK, Vector3.UP), 0.0, 0.01)
	assert_almost(GVAnimCheck.roll_deg(Vector3.BACK, Vector3.RIGHT), 90.0, 0.01)
	assert_almost(GVAnimCheck.roll_deg(Vector3(0, 0.5, 1).normalized(), Vector3(0, 1, -0.5).normalized()), 0.0, 0.01, "pitching up isn't a roll")


func test_fit_finds_the_right_placement() -> void:
	var spec: Dictionary = _spec()
	var root: Node3D = _root()
	var fitter := GVGripFit.new(spec, (spec["held"] as Array)[0] as Dictionary, stage)
	var res: Dictionary = await fitter.fit(root)
	var before: Dictionary = res["before"]
	var after: Dictionary = res["after"]
	assert_true(float(before["depth"]) > 0.05, "starts in the body: %s" % before)
	assert_true(float(after["grip"]) < 0.01, "grip in the hand: %s" % after)
	assert_true(float(after["depth"]) < 0.005, "out of the body: %s" % after)
	assert_true(float(after["support"]) < 0.03, "foregrip at the left hand: %s" % after)
	assert_true(float(after["aim"]) < 6.0 and float(after["roll"]) < 5.0, "level and forward: %s" % after)
	var got: Quaternion = (res["local"] as Transform3D).basis.get_rotation_quaternion()
	assert_true(rad_to_deg(got.angle_to(ANSWER)) < 6.0, "within 6° of the known answer, got %.1f°" % rad_to_deg(got.angle_to(ANSWER)))
	assert_true(bool(res["attached"]))
	var checker := GVAnimCheck.new(spec.merged({"clips": ["hold"]}, true), stage)
	await checker.check(root)
	for check: String in ["held_grip", "held_through_body", "held_support", "held_aim", "held_roll"]:
		assert_eq(_texts(checker.findings, check), PackedStringArray(), "%s after the fit" % check)


func test_fit_reports_an_unreachable_support() -> void:
	var spec: Dictionary = _spec()
	var held: Dictionary = ((spec["held"] as Array)[0] as Dictionary).duplicate(true)
	held["support"] = {"hand": "LeftArm", "point": "Foregrip", "max_gap": 0.04}
	var fitter := GVGripFit.new(spec, held, stage)
	var res: Dictionary = await fitter.fit(_root())
	assert_true(float((res["after"] as Dictionary)["support"]) > 0.1, "the shoulder can't hold a foregrip: %s" % res["after"])


func test_transform_text_and_write() -> void:
	var t := Transform3D(Basis(Vector3.UP, 0.7) * Basis(Vector3.RIGHT, -0.3), Vector3(0.01, -0.02, 0.123456))
	var text: String = GVGripFit.transform_text(t)
	var back: Transform3D = str_to_var(text)
	assert_true(back.is_equal_approx(Transform3D(back.basis, back.origin)) and back.basis.x.distance_to(t.basis.x) < 0.0001 and back.origin.distance_to(t.origin) < 0.00001, text)
	var copy: String = "user://tests/holder_copy.tscn"
	DirAccess.make_dir_recursive_absolute(ProjectSettings.globalize_path(copy).get_base_dir())
	var f := FileAccess.open(copy, FileAccess.WRITE)
	f.store_string(FileAccess.get_file_as_string("res://examples/fit/holder.tscn"))
	f.close()
	var GripFit: GDScript = load("res://addons/game_dev_verify/anim/grip_fit.gd")
	assert_true(str(GripFit.call("write_transform", copy, "Skeleton3D/HandAttachment/Rifle", text)).begins_with("wrote"))
	var saved: String = FileAccess.get_file_as_string(copy)
	assert_true(saved.contains('[node name="Rifle" type="Node3D" parent="Skeleton3D/HandAttachment"]\ntransform = ' + text), "replaced in place")
	assert_eq(saved.count("transform = Transform3D("), FileAccess.get_file_as_string("res://examples/fit/holder.tscn").count("transform = Transform3D("))
	assert_true(str(GripFit.call("write_transform", copy, "Skeleton3D/Nope", text)).begins_with("no [node]"))


## A skeleton of two bones with a tube of skin radius 0.1 around the first, built in code.
func _skinned_tube() -> Skeleton3D:
	var sk := Skeleton3D.new()
	sk.add_bone("Root")
	sk.add_bone("Tip")
	sk.set_bone_parent(1, 0)
	sk.set_bone_rest(1, Transform3D(Basis.IDENTITY, Vector3(0, 1, 0)))
	sk.reset_bone_poses()
	var verts := PackedVector3Array()
	var normals := PackedVector3Array()
	var bones := PackedInt32Array()
	var weights := PackedFloat32Array()
	for ring: int in 11:
		for k: int in 12:
			var a: float = TAU * k / 12.0
			verts.append(Vector3(cos(a) * 0.1, ring * 0.1, sin(a) * 0.1))
			normals.append(Vector3(cos(a), 0, sin(a)))
			bones.append_array([0, 1, 0, 0])
			weights.append_array([0.9, 0.1, 0.0, 0.0])
	var arrays: Array = []
	arrays.resize(Mesh.ARRAY_MAX)
	arrays[Mesh.ARRAY_VERTEX] = verts
	arrays[Mesh.ARRAY_NORMAL] = normals
	arrays[Mesh.ARRAY_BONES] = bones
	arrays[Mesh.ARRAY_WEIGHTS] = weights
	var mesh := ArrayMesh.new()
	mesh.add_surface_from_arrays(Mesh.PRIMITIVE_POINTS, arrays)
	var skin := Skin.new()
	skin.add_named_bind("Root", Transform3D.IDENTITY)
	skin.add_named_bind("Tip", Transform3D(Basis.IDENTITY, Vector3(0, -1, 0)))
	var holder := Node3D.new()
	stage.add_child(holder)
	holder.add_child(sk)
	sk.owner = holder
	var mi := MeshInstance3D.new()
	mi.mesh = mesh
	mi.skin = skin
	sk.add_child(mi)
	mi.owner = holder
	mi.skeleton = NodePath("..")
	return sk


func test_radii_from_the_mesh() -> void:
	var sk: Skeleton3D = _skinned_tube()
	var r: Dictionary = GVAnimCheck.measure_radii(sk)
	assert_almost(float(r["Root"]), 0.1, 0.002, "the tube's radius")
	assert_almost(float(r["Tip"]), 0.1, 0.002, "a bone no vertex follows takes its neighbours'")
	var scaled: Dictionary = GVAnimCheck.radii_for({"radii": "auto", "radius_scale": 0.5}, sk)
	assert_almost(float(scaled["Root"]), 0.05, 0.002)
	assert_eq(GVAnimCheck.radii_for({"radii": {"Root": 0.2}}, sk), {"Root": 0.2})


func test_palm_point() -> void:
	var sk: Skeleton3D = _skinned_tube()
	var poses: Array[Transform3D] = [Transform3D.IDENTITY, Transform3D(Basis.IDENTITY, Vector3(0, 1, 0))]
	assert_eq(GVAnimCheck.palm_point(sk, poses, 0, {}), Vector3.ZERO)
	assert_almost(GVAnimCheck.palm_point(sk, poses, 0, {"toward": "Tip", "fraction": 0.6}).y, 0.6, 0.0001)


func test_baseline_clips_set_the_allowance() -> void:
	var checker := GVAnimCheck.new(_spec({"limb_clip": {"min_segment": 0.05, "skip_hops": 1, "baseline_clips": ["arm_through_chest"]}}), stage)
	await checker.check(_root())
	var limbs: PackedStringArray = _texts(checker.findings, "limb_clip")
	assert_none_contains(limbs, "arm_through_chest", "an accepted clip is the reference, not a finding")
	assert_any_contains(limbs, "legs_cross @", "other clips are still judged")
	assert_eq(checker.clip_names()[0], "arm_through_chest", "baseline clips are sampled first")


func test_glob_bone_names() -> void:
	var spec: Dictionary = _spec({"clips": ["hold"]})
	((spec["held"] as Array)[0] as Dictionary)["ignore_bones"] = ["*Hand", "*ForeArm"]
	var checker := GVAnimCheck.new(spec, stage)
	await checker.check(_root())
	assert_any_contains(_texts(checker.findings, "held_through_body"), "Rifle goes", "globs still leave the chest checked")


func test_fit_each_clip() -> void:
	var spec: Dictionary = _spec()
	var held: Dictionary = ((spec["held"] as Array)[0] as Dictionary).duplicate(true)
	held["fit"] = {"clips": ["hold", "idle"], "max_evals_per_clip": 400}
	held["support_clips"] = ["hold"]
	var fitter := GVGripFit.new(spec, held, stage)
	var res: Dictionary = await fitter.fit(_root())
	var each: Array = res["per_clip"] as Array
	assert_eq(each.size(), 2)
	for row: Variant in each:
		var r: Dictionary = row as Dictionary
		if r["clip"] == "hold":
			assert_true(float((r["alone"] as Dictionary)["support"]) < 0.03, "hold fits on its own: %s" % r["alone"])


func _ik_spec(with_ik: bool) -> Array:
	var spec: Dictionary = _spec()
	var held: Dictionary = ((spec["held"] as Array)[0] as Dictionary).duplicate(true)
	held["fit"] = {"clips": ["hold_short"]}
	held["support_clips"] = ["hold_short"]
	held["aim_clips"] = ["hold_short"]
	if with_ik:
		held["support_ik"] = true
	spec["held"] = [held]
	return [spec, held]


func test_short_arm_without_ik_is_the_clips_fault() -> void:
	var sh: Array = _ik_spec(false)
	var fitter := GVGripFit.new(sh[0], sh[1], stage)
	var res: Dictionary = await fitter.fit(_root())
	assert_false(res.has("ik"))
	assert_true(float((res["after"] as Dictionary)["support"]) > 0.05 or float((res["after"] as Dictionary)["aim"]) > 8.0,
		"a fixed placement can't both aim and meet a hand 12 cm short: %s" % res["after"])


func test_support_ik_puts_the_hand_on_the_foregrip() -> void:
	var sh: Array = _ik_spec(true)
	var root: Node3D = _root()
	var fitter := GVGripFit.new(sh[0], sh[1], stage)
	var res: Dictionary = await fitter.fit(root)
	var after: Dictionary = res["after"]
	assert_true(float(after["reach"]) < 0.01, "within the arm's reach: %s" % after)
	assert_true(float(after["aim"]) < 6.0 and float(after["depth"]) < 0.005, "and still aimed and clear: %s" % after)
	var ik: Dictionary = res["ik"]
	assert_eq(ik["bones"], ["LeftArm", "LeftForeArm", "LeftHand"])
	assert_true(str(ik["tscn"]).contains('[node name="SupportIK" type="TwoBoneIK3D" parent="Skeleton3D"]'))
	assert_true(root.get_node_or_null("Skeleton3D/SupportIK") is TwoBoneIK3D)
	assert_true(str(ik["tscn"]).contains('[node name="SupportIKTarget" type="Marker3D"') and not str(ik["tscn"]).contains("@TARGET@"))
	assert_true(float(ik["palm_miss_after"]) <= float(ik["palm_miss_before"]) + 0.001,
		"aiming the IK doesn't make the palm miss more: %.3f -> %.3f" % [ik["palm_miss_before"], ik["palm_miss_after"]])
	# Measured for real, with the IK running: the hand is on the foregrip and the elbow stays out of the body.
	var spec: Dictionary = (sh[0] as Dictionary).merged({"clips": ["hold_short"]}, true)
	var checker := GVAnimCheck.new(spec, stage)
	await checker.check(root)
	assert_true(float(checker.worst["held_support"]) < 0.02, "hand on the foregrip with IK: %s" % checker.worst)
	assert_eq(_texts(checker.findings, "held_support"), PackedStringArray())
	for f: GVFinding in checker.findings:
		assert_false(f.check == "limb_clip" and f.text.contains("LeftForeArm"), f.text)


func test_ik_nodes_written_to_the_scene() -> void:
	var copy: String = "user://tests/holder_ik.tscn"
	DirAccess.make_dir_recursive_absolute(ProjectSettings.globalize_path(copy).get_base_dir())
	var f := FileAccess.open(copy, FileAccess.WRITE)
	f.store_string(FileAccess.get_file_as_string("res://examples/fit/holder.tscn"))
	f.close()
	var sh: Array = _ik_spec(true)
	var fitter := GVGripFit.new(sh[0], sh[1], stage)
	var res: Dictionary = await fitter.fit(_root())
	var GripFit: GDScript = load("res://addons/game_dev_verify/anim/grip_fit.gd")
	assert_true(str(GripFit.call("write_nodes", copy, ["SupportIKPole", "SupportIK"], (res["ik"] as Dictionary)["tscn"])).begins_with("added"))
	assert_true(str(GripFit.call("write_nodes", copy, ["SupportIKPole", "SupportIK"], (res["ik"] as Dictionary)["tscn"])).contains("already has"))
	var scene := ResourceLoader.load(copy, "", ResourceLoader.CACHE_MODE_IGNORE) as PackedScene
	var loaded: Node = scene.instantiate()
	var ik := loaded.get_node_or_null("Skeleton3D/SupportIK") as TwoBoneIK3D
	assert_true(ik != null, "the written scene loads with the IK in it")
	assert_eq(ik.get_end_bone_name(0), "LeftHand")
	assert_true(ik.get_target_node(0) != NodePath(""))
	loaded.free()


func test_body_mesh_inside_the_skin() -> void:
	var sk: Skeleton3D = _skinned_tube()
	var body: GVBodyMesh = GVBodyMesh.build(sk, [])
	assert_true(body != null and body.vertex_count() == 132)
	var poses: Array[Transform3D] = await GVAnimCheck.capture_poses(sk, stage.get_tree())
	var skin: Dictionary = body.pose(poses)
	assert_almost(float(GVBodyMesh.depth_in(skin, Vector3(0.06, 0.5, 0))[0]), 0.04, 0.005, "4 cm inside a 10 cm tube")
	assert_eq(float(GVBodyMesh.depth_in(skin, Vector3(0.14, 0.5, 0))[0]), 0.0, "outside")
	assert_eq(float(GVBodyMesh.depth_in(skin, Vector3(2, 2, 2))[0]), 0.0, "nowhere near")
	assert_eq(GVBodyMesh.build(sk, ["Root"]), null, "a body whose only bone is ignored has no skin left")
	# Bend the tube: the skin follows the bone, so the same point is now outside.
	sk.set_bone_pose_rotation(0, Quaternion(Vector3.FORWARD, PI / 2))
	var bent: Dictionary = body.pose(await GVAnimCheck.capture_poses(sk, stage.get_tree()))
	assert_eq(float(GVBodyMesh.depth_in(bent, Vector3(0.06, 0.5, 0))[0]), 0.0)


## A wide torso (bone 0) and a thin forearm (bone 1, its own chain) as one skinned mesh.
func _belly_and_arm() -> Skeleton3D:
	var sk := Skeleton3D.new()
	sk.add_bone("Spine")
	sk.add_bone("ForeArm")
	sk.set_bone_rest(1, Transform3D(Basis.IDENTITY, Vector3(1.0, 0, 0)))
	sk.reset_bone_poses()
	var verts := PackedVector3Array()
	var normals := PackedVector3Array()
	var bones := PackedInt32Array()
	var weights := PackedFloat32Array()
	for ring: int in 9:  # torso: radius 0.25 (a belly), 0.8 m tall, around the y axis
		for k: int in 24:
			var a: float = TAU * k / 24.0
			verts.append(Vector3(cos(a) * 0.25, ring * 0.1, sin(a) * 0.25))
			normals.append(Vector3(cos(a), 0, sin(a)))
			bones.append_array([0, 0, 0, 0])
			weights.append_array([1.0, 0.0, 0.0, 0.0])
	for ring: int in 4:  # forearm: radius 0.04 along y, from the forearm bone up
		for k: int in 8:
			var a: float = TAU * k / 8.0
			verts.append(Vector3(1.0 + cos(a) * 0.04, ring * 0.1, sin(a) * 0.04))
			normals.append(Vector3(cos(a), 0, sin(a)))
			bones.append_array([1, 0, 0, 0])
			weights.append_array([1.0, 0.0, 0.0, 0.0])
	var arrays: Array = []
	arrays.resize(Mesh.ARRAY_MAX)
	arrays[Mesh.ARRAY_VERTEX] = verts
	arrays[Mesh.ARRAY_NORMAL] = normals
	arrays[Mesh.ARRAY_BONES] = bones
	arrays[Mesh.ARRAY_WEIGHTS] = weights
	var mesh := ArrayMesh.new()
	mesh.add_surface_from_arrays(Mesh.PRIMITIVE_POINTS, arrays)
	var skin := Skin.new()
	skin.add_named_bind("Spine", Transform3D.IDENTITY)
	skin.add_named_bind("ForeArm", Transform3D(Basis.IDENTITY, Vector3(-1.0, 0, 0)))
	var holder := Node3D.new()
	stage.add_child(holder)
	holder.add_child(sk)
	sk.owner = holder
	var mi := MeshInstance3D.new()
	mi.mesh = mesh
	mi.skin = skin
	sk.add_child(mi)
	mi.owner = holder
	mi.skeleton = NodePath("..")
	return sk


func test_limb_into_belly_on_the_skin() -> void:
	var sk: Skeleton3D = _belly_and_arm()
	var body: GVBodyMesh = GVBodyMesh.build(sk, [])
	var groups: Dictionary = body.by_bone(40)
	assert_true((groups[0] as Array).size() <= 40 and (groups[0] as Array).size() >= 30, "at most 40 vertices per bone")
	assert_eq((groups[1] as Array).size(), 32)
	var apart: Dictionary = body.pose(await GVAnimCheck.capture_poses(sk, stage.get_tree()))
	assert_eq(GVBodyMesh.depth_between(apart, groups, 0, 1), 0.0, "1 m apart")
	# The forearm 0.15 m from the spine's axis: tubes of 0.05 + 0.04 m don't touch, the belly (0.25 m) does.
	sk.set_bone_pose_position(1, Vector3(0.15, 0, 0))
	var inside: Dictionary = body.pose(await GVAnimCheck.capture_poses(sk, stage.get_tree()))
	var depth: float = GVBodyMesh.depth_between(inside, groups, 0, 1)
	# Its skin is 0.06-0.14 m inside the belly; the search reaches 0.12 m from each vertex, so the depth
	# found is the shallow side's (a limb deeper than that is still found, as at least that deep).
	assert_true(depth > 0.05 and depth < 0.15, "the forearm is inside the belly: %.3f" % depth)


func test_rig_verdict_when_no_clip_fits_alone() -> void:
	var each: Array = [
		{"clip": "Aim", "turn_deg": 12.0, "alone": {"grip": 0.05, "depth": 0.0, "support": 0.2}},
		{"clip": "Idle", "turn_deg": 46.0, "alone": {"grip": 0.0, "depth": 0.03, "support": 0.15}}]
	var GripFit: GDScript = load("res://addons/game_dev_verify/anim/grip_fit.gd")
	var f: GVFinding = GripFit.call("rig_verdict", "Rifle", each, {"max_gap": 0.03}, true, 0.05) as GVFinding
	assert_eq(f.check, "rig_clips")
	assert_true(f.text.contains("grip leaves the palm in 1") and f.text.contains("into the body in 1") and f.text.contains("can't reach its point in 2"), f.text)
	assert_true(f.text.contains("46° apart"), f.text)


func test_runtime_fit_for_an_item_held_in_code() -> void:
	var cfg: Dictionary = JSON.parse_string(FileAccess.get_file_as_string("res://examples/fit/fit_runtime.json")) as Dictionary
	var cspec: Dictionary = (cfg["characters"] as Array)[0]
	var root := (load("res://examples/fit/code_holder.tscn") as PackedScene).instantiate() as Node3D
	stage.add_child(root)
	var fitter := GVGripFit.new(cspec, (cspec["held"] as Array)[0], stage)
	var res: Dictionary = await fitter.fit_runtime(root, 1.0)
	assert_false(res.has("error"), str(res.get("error", "")))
	var b: Dictionary = res["before"]
	var a: Dictionary = res["after"]
	assert_true(float(b["grip"]) > 0.05 and float(b["aim"]) > 45.0, "the code holds it 10 cm out of the palm, pointing away: %s" % b)
	assert_true(float(a["grip"]) < 0.03 and float(a["depth"]) < 0.01 and float(a["aim"]) < 8.0, "the correction fixes it: %s" % a)
	root.queue_free()
