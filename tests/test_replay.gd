extends GVTest
## Input replay: events go in at their physics frame, the route is compared checkpoint by checkpoint.

const SCENE: String = "res://examples/replay/walker.tscn"


func _recording() -> Dictionary:
	var press := InputEventAction.new()
	press.action = &"ui_right"
	press.pressed = true
	var release := InputEventAction.new()
	release.action = &"ui_right"
	release.pressed = false
	return {"version": 1, "scene": SCENE, "physics_fps": 60, "frames": 90, "track": ["Player"], "props": ["global_position"],
		"every": 15, "events": [{"f": 5, "e": var_to_str(press)}, {"f": 65, "e": var_to_str(release)}], "checkpoints": []}


func _run(rec: Dictionary, wall_x: float = 300.0) -> Array[Dictionary]:
	var root: Node = (load(SCENE) as PackedScene).instantiate()
	(root.get_node("Wall") as Node2D).position.x = wall_x
	stage.add_child(root)
	var out: Array[Dictionary] = await GVReplay.play(root, rec, stage.get_tree())
	root.queue_free()
	await stage.get_tree().process_frame
	return out


func test_replay_walks_the_same_route() -> void:
	var rec: Dictionary = _recording()
	var first: Array[Dictionary] = await _run(rec)
	assert_eq(first.size(), 6, "a checkpoint every 15 of 90 frames")
	var x: float = float((((first[5] as Dictionary)["values"] as Dictionary)["Player:global_position"] as Array)[0])
	assert_almost(x, 200.0, 5.0, "60 frames held at 200 px/s")
	rec["checkpoints"] = first
	var again: Array[Dictionary] = await _run(rec)
	assert_eq(GVReplay.compare(rec["checkpoints"] as Array, again, 5.0, 30, 60), [] as Array[Dictionary], "same input, same route")


func test_replay_catches_a_wall_in_the_way() -> void:
	var rec: Dictionary = _recording()
	rec["checkpoints"] = await _run(rec)
	var blocked: Array[Dictionary] = await _run(rec, 100.0)
	var diffs: Array[Dictionary] = GVReplay.compare(rec["checkpoints"] as Array, blocked, 5.0, 30, 60)
	var checks: Array = diffs.map(func(d: Dictionary) -> String: return str(d["check"]))
	assert_true(checks.has("replay_diverged"), "left the route: %s" % [diffs])
	assert_true(checks.has("replay_stuck"), "stopped at the wall while the recording kept going: %s" % [diffs])
	assert_true(str(diffs[0]["text"]).contains("Player:global_position"))


func test_values_and_distance() -> void:
	assert_eq(GVReplay.to_json(Vector3(1, 2, 3)), [1.0, 2.0, 3.0])
	assert_almost(GVReplay.distance([0, 0], [3, 4]), 5.0, 0.001)
	assert_eq(GVReplay.distance(true, false), 1.0)
	assert_eq(GVReplay.keys(["A", "B"], ["x"]), PackedStringArray(["A:x", "B:x"]))
