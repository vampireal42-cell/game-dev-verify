extends GVTest
## The level audit's piece, cost, z-fight, look and sightline checks, on a fixture level built from the
## example pieces: a clean row of walls and a doorway (x 2..18), and a faulty area (x -20..0) with a
## floating wall, two walls in one spot, a skewed off-grid wall, two overlapping floors, a box drawn
## without collision and a wall of collision with nothing drawn.

const KIT_LEVEL: String = "res://tests/fixtures/levels/kit_level.tscn"
const SAMPLE: String = "res://examples/level/sample_level.tscn"


func _audit(scene: String, config: Dictionary) -> Dictionary[String, Dictionary]:
	var level := (load(scene) as PackedScene).instantiate() as Node3D
	stage.add_child(level)
	var results: Array[Dictionary] = await GVLevelAudit.new(config, stage).audit(level)
	var by_name: Dictionary[String, Dictionary] = {}
	for result: Dictionary in results:
		by_name[str(result["name"])] = result
	return by_name


func _kit(checks: Dictionary) -> Dictionary[String, Dictionary]:
	return await _audit(KIT_LEVEL, {"areas": [{"name": "clean", "rect": [2, 0, 20, 20]}, {"name": "faulty", "rect": [-20, 0, 0, 20]}],
		"checks": checks, "fixers": {"grid": "placer"}})


func _texts(result: Dictionary, check: String) -> PackedStringArray:
	var out: PackedStringArray = []
	for f: GVFinding in result["findings"] as Array[GVFinding]:
		if f.check == check and f.level != GVFinding.NOTE:
			out.append(f.text)
	return out


func test_pieces_are_found_per_area() -> void:
	var areas: Dictionary[String, Dictionary] = await _kit({})
	assert_eq((areas["clean"]["looked_at"] as Dictionary)["pieces"], 4, "three walls and a doorway")
	assert_eq((areas["faulty"]["looked_at"] as Dictionary)["pieces"], 7)


func test_floating_doubled_and_grid() -> void:
	var areas: Dictionary[String, Dictionary] = await _kit({"floating": {}, "doubled": {}, "grid": {"step": 2.0}})
	var faulty: Dictionary = areas["faulty"]
	assert_any_contains(_texts(faulty, "floating"), "FloatingWall floats 1.00 m")
	assert_none_contains(_texts(faulty, "floating"), "Floor", "the raised floors hold each other up")
	assert_any_contains(_texts(faulty, "doubled"), "DoubleWallA and DoubleWallB")
	assert_any_contains(_texts(faulty, "grid"), "SkewedWall at (-16.30")
	assert_any_contains(_texts(faulty, "grid"), "SkewedWall is turned 10.0°")
	assert_eq(_texts(areas["clean"], "floating") + _texts(areas["clean"], "doubled") + _texts(areas["clean"], "grid"), PackedStringArray(), "clean")
	for f: GVFinding in faulty["findings"] as Array[GVFinding]:
		if f.check == "grid":
			assert_eq(f.fixer, "placer", "fixer from the config")


func test_z_fighting_between_pieces() -> void:
	var areas: Dictionary[String, Dictionary] = await _kit({"z_fight": {}})
	assert_any_contains(_texts(areas["faulty"], "z_fight"), "FloorA and FloorB")
	assert_any_contains(_texts(areas["faulty"], "z_fight"), "DoubleWallA and DoubleWallB")
	assert_eq(_texts(areas["clean"], "z_fight"), PackedStringArray(), "walls butted end to end don't fight")


func test_invisible_walls_and_ghosts() -> void:
	var areas: Dictionary[String, Dictionary] = await _kit({"collision_vs_looks": {}})
	var found: PackedStringArray = _texts(areas["faulty"], "collision_vs_looks")
	assert_any_contains(found, "invisible wall: InvisibleWall")
	assert_any_contains(found, "ghost: GhostBox")
	assert_eq(found.size(), 2, "nothing else in the faulty area: %s" % found)
	assert_eq(_texts(areas["clean"], "collision_vs_looks"), PackedStringArray(), "walls and the doorway match their collision")


func test_invisible_ok_names_are_allowed() -> void:
	var areas: Dictionary[String, Dictionary] = await _kit({"collision_vs_looks": {"invisible_ok": ["invisible*"]}})
	assert_none_contains(_texts(areas["faulty"], "collision_vs_looks"), "InvisibleWall")


func test_budget() -> void:
	var areas: Dictionary[String, Dictionary] = await _kit({"budget": {"meshes": 4, "shapes": 100, "tris": 10}})
	var clean: Dictionary = areas["clean"]
	var numbers: Dictionary = clean["budget"]
	assert_eq(numbers["meshes"], 6, "3 walls + 3 doorway parts")
	assert_eq(numbers["shapes"], 6)
	assert_eq(numbers["tris"], 72, "12 triangles per box")
	assert_any_contains(_texts(clean, "budget"), "6 meshes, budget 4")
	assert_any_contains(_texts(clean, "budget"), "72 tris, budget 10")
	assert_none_contains(_texts(clean, "budget"), "shapes")


func test_sightlines_open_and_tight() -> void:
	var checks: Dictionary = {"sightlines": {"open_share": 0.6, "tight_median": 9.0}}
	var open: Dictionary[String, Dictionary] = await _audit(SAMPLE, {"areas": [{"name": "yard", "rect": [-15, -15, 0, 15], "kind": "open"}], "checks": checks})
	assert_eq(_texts(open["yard"], "sightlines"), PackedStringArray(), "the yard sees far: %s" % open["yard"].get("sightlines"))
	var tight: Dictionary[String, Dictionary] = await _audit(SAMPLE, {"areas": [{"name": "yard", "rect": [-15, -15, 0, 15], "kind": "tight"}], "checks": checks})
	assert_any_contains(_texts(tight["yard"], "sightlines"), "tight area, but a typical view runs")
	var unset: Dictionary[String, Dictionary] = await _audit(SAMPLE, {"areas": [{"name": "yard", "rect": [-15, -15, 0, 15]}], "checks": checks})
	assert_false(unset["yard"].has("sightlines"), "areas without a kind are skipped")
