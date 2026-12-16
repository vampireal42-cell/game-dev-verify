extends GVTest
## The 2D level audit on the example platformer and top-down levels.


func _audit(config_path: String, overrides: Dictionary = {}) -> GVLevelAudit2D:
	var errors: PackedStringArray = []
	var config: Dictionary = GVConfig.load_json(config_path, errors)
	config.merge(overrides, true)
	var level := (load(str(config["scene"])) as PackedScene).instantiate() as Node2D
	stage.add_child(level)
	var auditor := GVLevelAudit2D.new(config, stage)
	await auditor.audit(level)
	return auditor


func _texts(a: GVLevelAudit2D, check: String) -> PackedStringArray:
	var out: PackedStringArray = []
	for f: GVFinding in a.findings:
		if f.check == check:
			out.append(f.text)
	return out


func test_platformer_jumps() -> void:
	var a: GVLevelAudit2D = await _audit("res://examples/level2d/platformer.json")
	var reach: PackedStringArray = _texts(a, "reach")
	assert_none_contains(reach, "Goal_Ledge", "two jumps up reach the ledge")
	assert_any_contains(reach, "Goal_Far can't be reached by jumping from Spawn_Start: the closest jump to its platform (y 490) is 110 px too far")
	assert_any_contains(reach, "Goal_Buried isn't above any platform")
	assert_eq(a.looked_at["platforms"], 5)


func test_platformer_doors_and_stuck() -> void:
	var a: GVLevelAudit2D = await _audit("res://examples/level2d/platformer.json")
	assert_any_contains(_texts(a, "door_clearance"), "Door_Tunnel: a player (radius 12, height 40 px) stops")
	assert_none_contains(_texts(a, "door_clearance"), "Door_Open")
	assert_any_contains(_texts(a, "stuck"), "Goal_Buried: a player placed there is inside solid geometry")
	assert_none_contains(_texts(a, "stuck"), "Spawn_Start")
	assert_eq(_texts(a, "budget"), PackedStringArray())


func test_jump_rules() -> void:
	var jump: Dictionary = {"height": 72, "distance": 160, "fall_bonus": 0.5}
	assert_true(GVLevelAudit2D.jump_excess({"y": 600, "x0": 0, "x1": 100}, {"y": 550, "x0": 200, "x1": 300}, jump) <= 0.0, "100 across, 50 up")
	assert_almost(GVLevelAudit2D.jump_excess({"y": 600, "x0": 0, "x1": 100}, {"y": 500, "x0": 120, "x1": 200}, jump), 28.0, 0.01, "100 up is 28 too high")
	assert_true(GVLevelAudit2D.jump_excess({"y": 400, "x0": 0, "x1": 100}, {"y": 544, "x0": 300, "x1": 400}, jump) <= 0.0, "falling 144 px buys 160 more across")


func test_topdown() -> void:
	var a: GVLevelAudit2D = await _audit("res://examples/level2d/topdown.json")
	var reach: PackedStringArray = _texts(a, "reach")
	assert_any_contains(reach, "Goal_Vault can't be reached from Spawn_A")
	assert_none_contains(reach, "Goal_Room", "the 40 px gap lets a 24 px body through")
	var doors: PackedStringArray = _texts(a, "door_clearance")
	assert_any_contains(doors, "Door_Slit: a player")
	assert_none_contains(doors, "Door_Mid")
	assert_true(int(a.looked_at["nav_polygons"]) > 0)


func test_points_from_config() -> void:
	var a: GVLevelAudit2D = await _audit("res://examples/level2d/topdown.json", {"points": {"goal": [{"name": "Goal_Data", "at": [700, 300]}]}})
	assert_none_contains(_texts(a, "reach"), "Goal_Data")
	assert_eq(a.looked_at["goal"], 3)
