extends GVTest
## The 2D animation check on the example walker: sprite animations "idle" (right), "walk" (frame 2
## drawn 3 px high), "mixed_sizes"; skeleton clips "stand" (right), "crouch_sink", "hover", "snap".


func _check(overrides: Dictionary = {}) -> GVAnimCheck2D:
	var errors: PackedStringArray = []
	var config: Dictionary = GVConfig.load_json("res://examples/anim2d/anim2d.json", errors)
	config.merge(overrides, true)
	var root: Node = (load(str(config["scene"])) as PackedScene).instantiate()
	stage.add_child(root)
	var c := GVAnimCheck2D.new(config)
	c.check(root)
	return c


func _texts(c: GVAnimCheck2D) -> PackedStringArray:
	var out: PackedStringArray = []
	for f: GVFinding in c.findings:
		out.append("%s %s" % [f.check, f.text])
	return out


func test_sprite_frames() -> void:
	var t: PackedStringArray = _texts(_check())
	assert_any_contains(t, "frame_baseline Body \"walk\" frame 2's feet are 3 px higher than frame 0's")
	assert_any_contains(t, "frame_size Body \"mixed_sizes\" mixes frame sizes")
	assert_none_contains(t, "\"idle\"", "idle's frames line up")


func test_skeleton_clips() -> void:
	var c: GVAnimCheck2D = _check()
	var t: PackedStringArray = _texts(c)
	assert_eq(c.clips_seen, 4)
	assert_any_contains(t, "foot_sink \"crouch_sink\": a foot goes 6.0 px below the floor")
	assert_any_contains(t, "foot_float \"hover\": the feet never touch the floor (closest 12.0 px above")
	assert_any_contains(t, "pop \"snap\": Chest turns 90° in one frame")
	assert_any_contains(t, "loop \"snap\" loops but its end doesn't meet its start: Chest 90°")
	assert_none_contains(t, "\"stand\"")
	assert_none_contains(t, "foot_float \"snap\"", "snap doesn't key the hip: it stands at rest, not where hover left it")
	assert_none_contains(t, "held_grip", "the cup's grip sits on the hand")


func test_airborne_and_skip() -> void:
	var t: PackedStringArray = _texts(_check({"airborne": ["hover"], "skip_clips": ["snap", "walk", "mixed_sizes"]}))
	assert_none_contains(t, "hover")
	assert_none_contains(t, "snap")
	assert_none_contains(t, "frame_")


func test_held_drift() -> void:
	var t: PackedStringArray = _texts(_check({"held": [{"item": "Rig/Hip/Chest/RightHand/Cup", "grip": "Grip", "hand": "LeftFoot", "max_gap": 3}], "clips": ["stand"]}))
	assert_any_contains(t, "held_grip \"stand\": Cup's grip drifts")
