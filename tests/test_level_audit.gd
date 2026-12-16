extends GVTest
## The level audit on the neutral sample level (examples/level): a yard with three doors, an open
## route, a gate 0.9 m wide and a sealed pen; a store reached by one corridor from the yard.

const CONFIG: String = "res://examples/level/level.json"
const SCENE: String = "res://examples/level/sample_level.tscn"


func _config() -> Dictionary:
	var errors: PackedStringArray = []
	var config: Dictionary = GVConfig.load_json(CONFIG, errors)
	assert_eq(errors, PackedStringArray(), "the example config loads")
	return config


## Runs the audit with `changes` merged over the example config (top-level keys replaced).
func _audit(changes: Dictionary = {}) -> Dictionary[String, Dictionary]:
	var config: Dictionary = _config()
	config.merge(changes, true)
	var level := (load(SCENE) as PackedScene).instantiate() as Node3D
	stage.add_child(level)
	var results: Array[Dictionary] = await GVLevelAudit.new(config, stage).audit(level)
	var by_name: Dictionary[String, Dictionary] = {}
	for result: Dictionary in results:
		by_name[str(result["name"])] = result
	return by_name


func _texts(result: Dictionary, check: String, level: String = GVFinding.FAIL) -> PackedStringArray:
	var out: PackedStringArray = []
	for f: GVFinding in result["findings"] as Array[GVFinding]:
		if f.check == check and f.level == level:
			out.append(f.text)
	return out


func test_sample_grades_and_fixers() -> void:
	var areas: Dictionary[String, Dictionary] = await _audit()
	assert_eq(areas.keys(), ["yard", "store"], "both areas audited")
	assert_eq(areas["yard"]["grade"], "B", "only a soft cover_gap fail")
	assert_eq(areas["store"]["grade"], "C", "one way out is a hard fail")
	assert_true(int(areas["yard"]["polygons"]) > 0, "the yard has a navmesh")
	assert_eq((areas["yard"]["looked_at"] as Dictionary)["door"], 3, "Door_Mid on the shared edge belongs to both areas")
	assert_eq((areas["store"]["looked_at"] as Dictionary)["door"], 1)
	for f: GVFinding in areas["store"]["findings"] as Array[GVFinding]:
		if f.check == "one_way_out":
			assert_eq(f.fixer, "layout", "fixer comes from the config")
			assert_true(f.has_place, "the finding has a place")


func test_one_way_out_is_found() -> void:
	var areas: Dictionary[String, Dictionary] = await _audit()
	assert_any_contains(_texts(areas["store"], "one_way_out"), "Goal_Store has one way out")
	assert_eq(_texts(areas["yard"], "one_way_out"), PackedStringArray(), "the open yard has many ways out")


func test_cover_gap_respects_the_limit() -> void:
	var areas: Dictionary[String, Dictionary] = await _audit()
	assert_any_contains(_texts(areas["yard"], "cover_gap"), "without cover")
	assert_eq(_texts(areas["store"], "cover_gap"), PackedStringArray(), "the corridor walls are cover all the way")
	var checks: Dictionary = _config()["checks"]
	(checks["cover_gap"] as Dictionary)["max_run"] = 40
	var relaxed: Dictionary[String, Dictionary] = await _audit({"checks": checks})
	assert_eq(_texts(relaxed["yard"], "cover_gap"), PackedStringArray(), "a 40 m limit passes")


func test_cover_markers_count_as_cover() -> void:
	var checks: Dictionary = _config()["checks"]
	(checks["cover_gap"] as Dictionary)["max_run"] = 40
	var before: Dictionary[String, Dictionary] = await _audit({"checks": checks})
	assert_eq(_texts(before["yard"], "cover_gap"), PackedStringArray())
	# Hide_Pen counts as cover within reach + marker_radius: make that radius cover the whole yard
	(checks["cover_gap"] as Dictionary)["max_run"] = 1
	(checks["cover_gap"] as Dictionary)["marker_radius"] = 100.0
	var everywhere: Dictionary[String, Dictionary] = await _audit({"checks": checks})
	assert_eq(_texts(everywhere["yard"], "cover_gap"), PackedStringArray(), "a marker covering the whole yard leaves no gap")


func test_unreachable_marker_fails_reach() -> void:
	var checks: Dictionary = _config()["checks"]
	checks["reach"] = {"from": "door", "to": ["goal", "hide"]}
	var areas: Dictionary[String, Dictionary] = await _audit({"checks": checks})
	assert_any_contains(_texts(areas["yard"], "reach"), "Hide_Pen can't be walked to")
	assert_none_contains(_texts(areas["yard"], "reach"), "Goal_Yard", "the open goal is reachable")
	assert_eq(areas["yard"]["grade"], "C", "reach is a hard check")


func test_door_clearance_per_body() -> void:
	var areas: Dictionary[String, Dictionary] = await _audit()
	assert_any_contains(_texts(areas["yard"], "door_clearance", GVFinding.NOTE), "Door_Gate: too big to get through: medium, large")
	assert_eq(_texts(areas["yard"], "door_clearance"), PackedStringArray(), "small fits the 0.9 m gate")
	var strict: Dictionary[String, Dictionary] = await _audit({"must_fit": ["small", "medium"]})
	assert_any_contains(_texts(strict["yard"], "door_clearance"), "medium doesn't fit through Door_Gate")
	assert_eq(_texts(strict["store"], "door_clearance"), PackedStringArray(), "the 2 m doorway fits everyone")


func test_whole_level_area_when_none_configured() -> void:
	var areas: Dictionary[String, Dictionary] = await _audit({"areas": [], "checks": {"reach": {"from": "door", "to": ["goal"]}}})
	assert_eq(areas.keys(), ["level"], "one area over everything")
	assert_eq(_texts(areas["level"], "reach"), PackedStringArray(), "both goals reachable from the first door")


func test_grade_rules() -> void:
	var soft: Dictionary = {"soft": ["cover_gap"], "warns_per_fail": 2, "b_max_fails": 1}
	var none: Array[GVFinding] = []
	assert_eq(GVReport.grade(none, soft), "A")
	var one_soft: Array[GVFinding] = [GVFinding.new("cover_gap", GVFinding.FAIL, "x", "")]
	assert_eq(GVReport.grade(one_soft, soft), "B")
	var two_soft: Array[GVFinding] = [GVFinding.new("cover_gap", GVFinding.FAIL, "x", ""), GVFinding.new("cover_gap", GVFinding.FAIL, "x", "")]
	assert_eq(GVReport.grade(two_soft, soft), "C", "more than b_max_fails")
	var warns: Array[GVFinding] = [GVFinding.new("reach", GVFinding.WARN, "x", ""), GVFinding.new("reach", GVFinding.WARN, "x", "")]
	assert_eq(GVReport.grade(warns, soft), "B", "two warnings count as one soft fail")
	var hard: Array[GVFinding] = [GVFinding.new("reach", GVFinding.FAIL, "x", "")]
	assert_eq(GVReport.grade(hard, soft), "C")
	var notes: Array[GVFinding] = [GVFinding.new("reach", GVFinding.NOTE, "x", "")]
	assert_eq(GVReport.grade(notes, soft), "A", "notes never lower a grade")


func test_points_and_ground_from_config() -> void:
	# The sample level without its ground, doors given as data: a ground slab from the config holds the
	# navmesh, and the config's door reaches the yard goal.
	var config: Dictionary = {"areas": [{"name": "yard", "rect": [-15, -15, 0, 15]}],
		"points": {"door": [{"name": "Door_Data", "at": [-14, 0, 4], "yaw": 90}]},
		"ground": {"rect": [-15, -15, 15, 15], "top": 0.0},
		"checks": {"reach": {"from": "door", "to": ["goal"]}, "door_clearance": {"markers": "door"}},
		"bodies": {"small": [0.3, 1.0]}, "must_fit": ["small"]}
	var level := (load(SCENE) as PackedScene).instantiate() as Node3D
	level.get_node("Geometry/Ground").free()
	level.get_node("Markers/Door_West").free()
	level.get_node("Markers/Door_Gate").free()
	level.get_node("Markers/Door_Mid").free()
	stage.add_child(level)
	var results: Array[Dictionary] = await GVLevelAudit.new(config, stage).audit(level)
	var yard: Dictionary = results[0]
	assert_true(int(yard["polygons"]) > 0, "the config ground gives a navmesh")
	assert_eq((yard["looked_at"] as Dictionary)["door"], 1, "the config door is a marker")
	assert_eq(_texts(yard, "reach"), PackedStringArray(), "the goal is reachable from the config door")
	var marker := level.get_node("GVConfigParts/Door_Data") as Node3D
	assert_almost(marker.global_basis.z.x, 1.0, 0.001, "yaw 90 turns the door's Z to +X")
