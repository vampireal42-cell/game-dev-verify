extends GVTest
## Input map check on the example map and code.

const InputCheck: GDScript = preload("res://addons/godot_verify/input/input_check.gd")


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
