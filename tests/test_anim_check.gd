extends GVTest
## The animation check on the example stick figure: a good walk and idle, and clips that are wrong on
## purpose (a sinking foot, a sliding foot, hovering, a pop, a gun through the chest).

const CONFIG: String = "res://examples/anim/anim.json"


func _run(overrides: Dictionary = {}) -> GVAnimCheck:
	var errors: PackedStringArray = []
	var spec: Dictionary = ((GVConfig.load_json(CONFIG, errors)["characters"] as Array)[0] as Dictionary).duplicate(true)
	spec.merge(overrides, true)
	var checker := GVAnimCheck.new(spec, stage)
	await checker.check_scene(load(str(spec["scene"])) as PackedScene)
	return checker


func _texts(checker: GVAnimCheck, check: String) -> PackedStringArray:
	var out: PackedStringArray = []
	for f: GVFinding in checker.findings:
		if f.check == check:
			out.append(f.text)
	return out


func test_good_clips_are_clean() -> void:
	var checker: GVAnimCheck = await _run({"clips": ["idle", "walk"]})
	var clip_findings: Array[GVFinding] = checker.findings.filter(func(f: GVFinding) -> bool: return not f.check.begins_with("tree_"))
	assert_eq(clip_findings.size(), 0, "idle and walk are clean: %s" % [clip_findings])
	assert_eq(checker.clips_seen.size(), 2)
	assert_eq(checker.clips_seen[1]["frames"], 31, "1 s at 30 fps, both ends")


func test_feet_problems() -> void:
	var checker: GVAnimCheck = await _run({"clips": ["walk_sink", "slide", "hover"]})
	assert_any_contains(_texts(checker, "foot_sink"), "walk_sink @ 0.50 s: LeftFoot goes 0.08 m into the floor")
	assert_any_contains(_texts(checker, "foot_slide"), "slide @ 0.50 s: LeftFoot slides 0.2")
	assert_any_contains(_texts(checker, "foot_float"), "hover: no foot touches the floor")
	assert_any_contains(_texts(checker, "footstep_event"), "footstep event at 0.30 s with no foot landing")


func test_walk_needs_its_speed() -> void:
	var checker: GVAnimCheck = await _run({"clips": ["walk"], "speeds": {}})
	assert_any_contains(_texts(checker, "foot_slide"), "while planted (clip speed 0.00 m/s", "an in-place walk without its speed looks like sliding")


func test_a_moving_clip_must_plant_its_feet() -> void:
	var checker: GVAnimCheck = await _run({"clips": ["hover"], "speeds": {"hover": 1.0}})
	assert_any_contains(_texts(checker, "foot_no_stance"), "LeftFoot is on the floor for 0% of the clip", "a walk that never plants can't be measured for sliding")


func test_a_foot_the_skeleton_lacks_is_reported() -> void:
	var checker: GVAnimCheck = await _run({"clips": ["idle"], "feet": [{"bone": "NoSuchFoot", "sole": 0.05}]})
	assert_any_contains(_texts(checker, "setup"), "feet: no bone 'NoSuchFoot' in the skeleton")


func test_pops_and_loops() -> void:
	var checker: GVAnimCheck = await _run({"clips": ["pop"]})
	assert_any_contains(_texts(checker, "pop"), "Head turns")
	assert_any_contains(_texts(checker, "loop"), "Spine 30°")


func test_held_item_through_body() -> void:
	var checker: GVAnimCheck = await _run({"clips": ["aim_through_body", "walk"]})
	var hits: PackedStringArray = _texts(checker, "held_through_body")
	assert_eq(hits.size(), 1, "only the aim clip: %s" % [hits])
	assert_any_contains(hits, "aim_through_body @")
	assert_any_contains(hits, "into the body at Spine")
	assert_eq(_texts(checker, "held_grip"), PackedStringArray(), "attached to the hand: no gap")


func test_held_item_gap_and_floor() -> void:
	# Hold a free (unattached) item low and away from the hand: a gap and an item in the floor.
	var spec: Dictionary = {"scene": "res://examples/anim/stick.tscn", "clips": ["idle"],
		"held": [{"item": "Loose", "hand": "RightHand", "max_gap": 0.04}]}
	var root := (load("res://examples/anim/stick.tscn") as PackedScene).instantiate() as Node3D
	var loose := MeshInstance3D.new()
	loose.name = "Loose"
	var box := BoxMesh.new()
	box.size = Vector3(0.2, 0.2, 0.2)
	loose.mesh = box
	loose.position = Vector3(1.0, 0.0, 0.0)
	root.add_child(loose)
	stage.add_child(root)
	var checker := GVAnimCheck.new(spec, stage)
	await checker.check(root)
	assert_any_contains(_texts(checker, "held_grip"), "grip is")
	assert_any_contains(_texts(checker, "held_in_floor"), "Loose goes 0.10 m into the floor")


func test_tree_and_rig() -> void:
	var checker: GVAnimCheck = await _run({"clips": ["idle"]})
	assert_any_contains(_texts(checker, "tree_unreachable"), "state orphan can't be reached")
	assert_any_contains(_texts(checker, "tree_snap"), "walk -> idle cuts with no cross-fade")
	assert_eq(_texts(checker, "rig"), PackedStringArray(), "the rig is fine")
	var wrong: GVAnimCheck = await _run({"clips": [], "forward": "-z", "rig": {"bones": ["Hips", "Tail"], "height": [0.2, 0.5], "left": "LeftFoot", "right": "RightFoot"}})
	var rig: PackedStringArray = _texts(wrong, "rig")
	assert_any_contains(rig, "missing bones: Tail")
	assert_any_contains(rig, "stands 1.60 m tall")
	assert_any_contains(rig, "faces the wrong way")


func test_runtime_sampling() -> void:
	# The scene running on its own (nothing plays): sampled frames, nothing wrong standing still.
	var checker: GVAnimCheck = await _run({"clips": [], "runtime": {"seconds": 0.3}})
	assert_eq(checker.clips_seen[0]["clip"], "(running)")
	assert_true(int(checker.clips_seen[0]["frames"]) > 3)
	assert_eq(_texts(checker, "foot_float"), PackedStringArray())


func test_sheet_says_why_headless() -> void:
	var root := Node3D.new()
	stage.add_child(root)
	var why: String = await GVRenderSheet.render(stage, root, {}, "user://x.png")
	assert_true(not why.is_empty(), "headless or empty: no image, and a reason")
