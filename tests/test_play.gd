extends GVTest
## The play checks' pure parts: comparing runs, picking actions, the replay format of a driven run.


func test_compare_finds_first_split() -> void:
	var tool: GDScript = load("res://addons/game_dev_verify/play/determinism.gd") as GDScript
	var a: Array = [{"f": 5, "values": {"P:x": 1.0, "group:e count": 2}}, {"f": 10, "values": {"P:x": 2.0, "group:e count": 2}}]
	var same: Dictionary = tool.call("compare", a, a.duplicate(true), 0.001)
	assert_true(same.is_empty(), "identical runs agree")
	var b: Array = a.duplicate(true)
	((b[1] as Dictionary)["values"] as Dictionary)["P:x"] = 2.5
	((b[1] as Dictionary)["values"] as Dictionary)["group:e count"] = 3
	var split: Dictionary = tool.call("compare", a, b, 0.001)
	assert_eq(int(split.get("frame", -1)), 10)
	assert_eq(str(split.get("key", "")), "P:x", "sorted keys: the first that differs")
	assert_eq(int(split.get("differ_at_end", 0)), 2)
	var spawned: Array = a.duplicate(true)
	((spawned[0] as Dictionary)["values"] as Dictionary)["group:e[2]:x"] = 4.0
	assert_eq(int((tool.call("compare", a, spawned, 0.001) as Dictionary).get("frame", -1)), 5, "a node only one run has is a split")


func test_actions_skip_and_list() -> void:
	InputMap.add_action(&"gvtest_jump")
	InputMap.add_action(&"gvtest_quit")
	var picked: PackedStringArray = GVPlay.actions([], "quit")
	assert_true(picked.has("gvtest_jump"))
	assert_false(picked.has("gvtest_quit"), "quitting would end the run")
	assert_false(picked.has("ui_accept"), "built-in ui_ actions only when listed")
	assert_eq(GVPlay.actions(["ui_accept", "nope"], "quit"), PackedStringArray(["ui_accept"]))
	InputMap.erase_action(&"gvtest_jump")
	InputMap.erase_action(&"gvtest_quit")


func test_driver_logs_replayable_events() -> void:
	var drv := GVPlay.Driver.new()
	drv.press("ui_right")
	drv.press("ui_right")
	await drv.step(stage.get_tree())
	assert_true(Input.is_action_pressed(&"ui_right"), "an InputEventAction reaches Input")
	drv.hold_only(["ui_left"], ["ui_left", "ui_right"])
	await drv.step(stage.get_tree())
	drv.release_everything()
	Input.flush_buffered_events()
	assert_false(Input.is_action_pressed(&"ui_left"))
	var rep: Dictionary = drv.as_replay("res://x.tscn", 3, ["Player"])
	var events: Array = rep["events"]
	assert_eq(events.size(), 4, "press once, swap (2), release: %s" % [events])
	assert_eq(int((events[1] as Dictionary)["f"]), 1, "logged at the frame it went in")
	assert_true(str_to_var(str((events[0] as Dictionary)["e"])) is InputEventAction)
	assert_eq(int(rep["frames"]), 2)
	assert_true(GVPlay.bad_number(Vector2(NAN, 0)))
	assert_false(GVPlay.bad_number(Vector3.ONE))
