extends GVTest
## Save/load round trip on the example game: the forgotten gold is found; an unchanged state warns.

const SaveCheck: GDScript = preload("res://addons/game_dev_verify/saveload/save_check.gd")


func _spec() -> Dictionary:
	var cfg: Dictionary = JSON.parse_string(FileAccess.get_file_as_string("res://examples/save/save.json")) as Dictionary
	return (cfg["saves"] as Array)[0] as Dictionary


func test_lost_gold_found() -> void:
	var res: Dictionary = await SaveCheck.round_trip(_spec(), stage)
	var found: Array[GVFinding] = res["findings"]
	assert_eq(found.size(), 1, str(found))
	assert_eq(found[0].check, "save_lost_value")
	assert_true(found[0].text.contains("gold"))


func test_no_change_proves_nothing() -> void:
	var spec: Dictionary = _spec()
	spec["change"] = {}
	var res: Dictionary = await SaveCheck.round_trip(spec, stage)
	var checks: PackedStringArray = []
	for f: GVFinding in res["findings"] as Array[GVFinding]:
		checks.append(f.check)
	assert_eq(checks, PackedStringArray(["save_untested"]))


func test_lost_and_extra_nodes() -> void:
	var saved: Dictionary = {"A:": true, "A:opened": true}
	var loaded: Dictionary = {"B:": true, "B:opened": false}
	var checks: PackedStringArray = []
	for f: GVFinding in SaveCheck.compare("t", saved, loaded, {}, 0.001):
		checks.append(f.check)
	checks.sort()
	assert_eq(checks, PackedStringArray(["save_extra_node", "save_lost_node"]))
