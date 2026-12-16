extends GVTest
## The piece check on the neutral example pieces (all clean) and on fixtures with one fault each.

const EXAMPLES: String = "res://examples/pieces/"
const FIXTURES: String = "res://tests/fixtures/pieces/"
const BODIES: Dictionary = {"small": [0.3, 1.0], "medium": [0.5, 1.6], "large": [0.75, 1.95]}


func _checker(rules: Dictionary, extra: Dictionary = {}) -> GVPieceCheck:
	var config: Dictionary = {"bodies": BODIES, "must_fit": ["small"], "rules": rules}
	config.merge(extra, true)
	return GVPieceCheck.new(config, stage)


func _example_config() -> Dictionary:
	var errors: PackedStringArray = []
	var config: Dictionary = GVConfig.load_json(EXAMPLES + "pieces.json", errors)
	assert_eq(errors, PackedStringArray(), "the example config loads")
	return config


func test_example_pieces_are_clean() -> void:
	var config: Dictionary = _example_config()
	var checker := GVPieceCheck.new(config, stage)
	for file: String in ["wall_4m", "doorway_4m", "floor_4x4", "ramp_4m"]:
		var result: Dictionary = await checker.check(EXAMPLES + file + ".tscn")
		assert_eq(result["faults"], PackedStringArray(), file)
		assert_true(bool(result["rule"]), "%s has a rule from a glob or exact key" % file)


func test_doorway_reports_who_fits() -> void:
	var result: Dictionary = await GVPieceCheck.new(_example_config(), stage).check(EXAMPLES + "doorway_4m.tscn")
	var notes: PackedStringArray = result["notes"]
	assert_any_contains(notes, "gets through: small, medium", "1.2 m wide, 2.2 m high")
	assert_any_contains(notes, "too big: large", "1.5 m wide body")


func test_body_that_must_fit_but_cannot_is_a_fault() -> void:
	var checker := _checker({"doorway_4m": {"passes": [[0, 0, 1.5], [0, 0, -1.5]]}}, {"must_fit": ["large"]})
	var result: Dictionary = await checker.check(EXAMPLES + "doorway_4m.tscn")
	assert_any_contains(result["faults"] as PackedStringArray, "large can't get through")


func test_leaky_fence_lets_a_body_through() -> void:
	var result: Dictionary = await _checker({"*": {"blocks": [[0, 0, 1], [0, 0, -1]]}}).check(FIXTURES + "leaky_fence.tscn")
	assert_any_contains(result["faults"] as PackedStringArray, "small walks through it")


func test_coplanar_overlap_is_z_fighting() -> void:
	var result: Dictionary = await _checker({}).check(FIXTURES + "zfight_box.tscn")
	assert_any_contains(result["faults"] as PackedStringArray, "z-fighting")
	assert_any_contains(result["notes"] as PackedStringArray, "no rule", "a piece without a rule says so")


func test_seam_shows_only_in_a_run() -> void:
	var alone: Dictionary = await _checker({}).check(FIXTURES + "run_seam.tscn")
	assert_none_contains(alone["faults"] as PackedStringArray, "z-fighting", "clean on its own")
	var in_run: Dictionary = await _checker({"run_seam": {"run": 4.0}}).check(FIXTURES + "run_seam.tscn")
	assert_any_contains(in_run["faults"] as PackedStringArray, "against the next piece in a run")


func test_stale_collision_does_not_match_the_mesh() -> void:
	var result: Dictionary = await _checker({}).check(FIXTURES + "stale_collision.tscn")
	assert_any_contains(result["faults"] as PackedStringArray, "stops short of the mesh")


func test_missing_collision_is_a_fault_unless_allowed() -> void:
	var result: Dictionary = await _checker({}).check(FIXTURES + "no_collision.tscn")
	assert_any_contains(result["faults"] as PackedStringArray, "no collision shape")
	var allowed: Dictionary = await _checker({"no_collision": {"no_collision": true}}).check(FIXTURES + "no_collision.tscn")
	assert_eq(allowed["faults"], PackedStringArray(), "a drawn-only piece may have no collision")


func test_hole_in_a_walkable_top() -> void:
	var rule: Dictionary = {"holey_floor": {"top": {"rect": [-1.9, -1.9, 1.9, 1.9], "low": 0.0, "high": 0.0}}}
	var result: Dictionary = await _checker(rule).check(FIXTURES + "holey_floor.tscn")
	assert_any_contains(result["faults"] as PackedStringArray, "fall through")


func test_steep_ramp_cannot_be_climbed() -> void:
	var rule: Dictionary = {"steep_ramp": {"climb": {"from": [0, 0, 2], "to": [0, 3, -2], "grounds": [{"min": [-1, 0, -6], "max": [1, 3, -1]}]}}}
	var result: Dictionary = await _checker(rule).check(FIXTURES + "steep_ramp.tscn")
	assert_any_contains(result["faults"] as PackedStringArray, "stops")


func test_wrong_root_type() -> void:
	var result: Dictionary = await _checker({}, {"root_type": "RigidBody3D"}).check(EXAMPLES + "wall_4m.tscn")
	assert_any_contains(result["faults"] as PackedStringArray, "not a RigidBody3D")


func test_glob_rules_and_exact_rules() -> void:
	var rules: Dictionary = {"wall_*": {"run": 4.0}, "wall_4m": {"run": 2.0}}
	assert_eq(GVConfig.rule_for(rules, "wall_4m"), {"run": 2.0}, "exact beats glob")
	assert_eq(GVConfig.rule_for(rules, "wall_2m"), {"run": 4.0}, "glob")
	assert_eq(GVConfig.rule_for(rules, "floor"), {}, "no match")


func test_near_only_detail_can_be_left_out() -> void:
	# A wall with an extra drawn-only detail mesh poking out (no collision, visibility_range_end set).
	var scene := (load(EXAMPLES + "wall_4m.tscn") as PackedScene).instantiate() as Node3D
	var detail := MeshInstance3D.new()
	var box := BoxMesh.new()
	box.size = Vector3(1, 1, 1)
	detail.mesh = box
	detail.position = Vector3(0, 0.5, 1.5)
	detail.visibility_range_end = 30.0
	scene.add_child(detail)
	stage.add_child(scene)
	var strict := GVPieceCheck.new({}, stage)
	var faults: PackedStringArray = []
	strict.structure(scene, {}, faults)
	assert_any_contains(faults, "doesn't match the mesh box", "by default the detail counts")
	var lenient := GVPieceCheck.new({"ignore_near_only": true}, stage)
	faults = []
	lenient.structure(scene, {}, faults)
	assert_eq(faults, PackedStringArray(), "with ignore_near_only the detail is left out")
