extends GVTest
## Misspelt config keys are reported; free-form names (bones, nodes) and real keys are not.


func test_typos_found_names_left_alone() -> void:
	var cfg: Dictionary = {"characters": [{"scene": "res://x.tscn", "max_gpa": 0.03,
		"radii": {"Spine": 0.14, "LeftForeArm": 0.04}, "bodies": {"medium": {"radius": 0.4}, "tiny": {"radiuss": 0.1}}, "held": [{"item": "Rifle", "supprot": {}}]}],
		"_todo": "fill me", "fial_on": "warn"}
	var found: PackedStringArray = GVConfig.typos(cfg)
	assert_eq(found.size(), 4, str(found))
	assert_true(str(found).contains("bodies.tiny.radiuss"), "a name map's values are still checked")
	assert_true(found[0].contains("'max_gpa'") and found[0].contains("'max_gap'"), found[0])
	assert_true(str(found).contains("characters[0].held[0].supprot"), str(found))
	assert_true(str(found).contains("fail_on"), str(found))


func test_example_configs_are_clean() -> void:
	for path: String in GVTool.files(PackedStringArray(["res://examples"]), PackedStringArray(["*.json"])):
		var data: Variant = JSON.parse_string(FileAccess.get_file_as_string(path))
		if data is Dictionary and not path.contains("/replay/walk") and not path.contains("levels.json"):
			assert_eq(GVConfig.typos(data), PackedStringArray(), path)


func test_preset_configs_are_clean() -> void:
	for path: String in GVTool.files(PackedStringArray(["res://presets"]), PackedStringArray(["*.json"])):
		var data: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(path)) as Dictionary
		var configs: Dictionary = data.get("configs", {}) as Dictionary
		for name: Variant in configs:
			assert_eq(GVConfig.typos(configs[name]), PackedStringArray(), "%s: %s" % [path, name])


func test_edit_distance() -> void:
	assert_eq(GVConfig.edit_distance("max_gpa", "max_gap"), 1, "a swap is one edit")
	assert_eq(GVConfig.edit_distance("kitten", "sitting"), 3)
	assert_eq(GVConfig.edit_distance("seconds", "seconds"), 0)
