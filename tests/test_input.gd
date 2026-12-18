extends GVTest
## Input map check on the example map and code.

const InputCheck: GDScript = preload("res://addons/game_dev_verify/input/input_check.gd")


func _found(cfg: Dictionary, extra_code: String = "") -> Dictionary:
	var actions: Dictionary = InputCheck.read_actions("res://examples/input/input_map.godot", false)
	var texts: Dictionary = {"player_input.gd": FileAccess.get_file_as_string("res://examples/input/player_input.gd") + extra_code}
	var out: Dictionary = {}
	for f: GVFinding in InputCheck.check(actions, texts, cfg):
		out[f.check] = (out.get(f.check, []) as Array) + [f.node]
	return out


func test_each_planted_problem() -> void:
	var f: Dictionary = _found({})
	assert_eq(f.get("input_missing", []), ["player_input.gd"])
	assert_eq(f.get("input_unbound", []), ["dash"])
	assert_eq(f.get("input_shared", []), ["interact"])
	assert_eq(f.get("input_no_gamepad", []), ["interact"])
	assert_eq(f.get("input_no_keys", []), ["emote"])
	assert_eq(f.get("input_unused", []), ["emote"])
	assert_true(f.has("input_no_remap"))


func test_contexts_and_remapping_quiet_it() -> void:
	var f: Dictionary = _found({"contexts": [["jump"], ["interact"]], "gamepad": false}, "\nfunc rebind(e: InputEvent) -> void:\n\tInputMap.action_add_event(&\"jump\", e)\n")
	assert_false(f.has("input_shared"), "different contexts may share Space")
	assert_false(f.has("input_no_gamepad"))
	assert_false(f.has("input_no_remap"))


func test_player_copies_share_keys_quietly() -> void:
	var space := InputEventKey.new()
	space.physical_keycode = KEY_SPACE
	var w := InputEventKey.new()
	w.physical_keycode = KEY_W
	var actions: Dictionary = {"jump": [space, w], "jump_p1": [space, w], "use": [space]}
	var levels: Dictionary = {}
	for f: GVFinding in InputCheck.check(actions, {}, {"gamepad": false, "remap": false}):
		if f.check == "input_shared":
			levels["%s/%s" % [f.text.get_slice("'", 1), f.text.get_slice("'", 3)]] = f.level
	assert_eq(levels.get("jump/jump_p1", ""), GVFinding.NOTE, "split-screen copy: %s" % levels)
	assert_eq(levels.get("jump/use", ""), GVFinding.WARN)
	assert_eq(levels.size(), 3, "one finding per pair, not per key: %s" % levels)


func test_a_desktop_action_without_a_gamepad_is_only_a_note() -> void:
	var actions: Dictionary = InputCheck.read_actions("res://examples/input/input_map.godot", false)
	actions["toggle_fullscreen"] = actions["interact"]  # keys only, like interact
	var texts: Dictionary = {"player_input.gd": FileAccess.get_file_as_string("res://examples/input/player_input.gd") + "\nfunc _f() -> void:\n\tInput.is_action_pressed(&\"toggle_fullscreen\")\n"}
	var levels: Dictionary = {}
	for f: GVFinding in InputCheck.check(actions, texts, {}):
		if f.check == "input_no_gamepad":
			levels[f.node] = f.level
	assert_eq(levels.get("toggle_fullscreen", ""), GVFinding.NOTE, "fullscreen on a gamepad isn't expected")
	assert_eq(levels.get("interact", ""), GVFinding.WARN, "a game action still warns")
