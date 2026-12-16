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
	var GripFit: GDScript = load("res://addons/godot_verify/anim/grip_fit.gd")
	assert_true(str(GripFit.call("write_transform", copy, "Skeleton3D/HandAttachment/Rifle", text)).begins_with("wrote"))
	var saved: String = FileAccess.get_file_as_string(copy)
	assert_true(saved.contains('[node name="Rifle" type="Node3D" parent="Skeleton3D/HandAttachment"]\ntransform = ' + text), "replaced in place")
	assert_eq(saved.count("transform = Transform3D("), FileAccess.get_file_as_string("res://examples/fit/holder.tscn").count("transform = Transform3D("))
	assert_true(str(GripFit.call("write_transform", copy, "Skeleton3D/Nope", text)).begins_with("no [node]"))
