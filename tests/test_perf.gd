extends GVTest
## The perf probe on the example scene: 40 cheap spinners, 4 shadowed lights and one slow script that
## busy-waits 1.5 ms a frame. Timings are real, so the tests use wide margins.

const SCENE: String = "res://examples/perf/perf_scene.tscn"
const PROBE: GDScript = preload("res://addons/game_dev_verify/perf/perf_probe.gd")


func _level() -> Node3D:
	var level := (load(SCENE) as PackedScene).instantiate() as Node3D
	stage.add_child(level)
	return level


func _probe(level: Node, config: Dictionary) -> Dictionary:
	var base: Dictionary = {"settle": 5, "frames": 20, "rounds": 3}
	base.merge(config, true)
	return await PROBE.probe(stage, level, base)


func _checks(report: Dictionary, check: String) -> PackedStringArray:
	var out: PackedStringArray = []
	for f: GVFinding in report["findings"] as Array[GVFinding]:
		if f.check == check:
			out.append(f.text)
	return out


func test_measure_counts_frames() -> void:
	_level()
	var numbers: Dictionary = await GVPerf.new(stage).measure(10)
	assert_eq(numbers["frames"], 10)
	assert_true(float(numbers["avg_ms"]) >= 1.0, "the slow script's 1.5 ms shows: %s" % numbers)
	assert_true(float(numbers["max_ms"]) >= float(numbers["p95_ms"]) and float(numbers["p95_ms"]) > 0.0)


func test_toggle_savings_find_the_heavy_group() -> void:
	var level: Node3D = _level()
	var report: Dictionary = await _probe(level, {"toggles": [{"name": "heavy", "group": "heavy"}, {"name": "spinners", "group": "spinners"},
		{"name": "nothing", "group": "no_such_group"}]})
	var rows: Array = report["toggles"] as Array
	assert_eq((rows[0] as Dictionary)["nodes"], 1)
	assert_true(float((rows[0] as Dictionary)["saved_ms"]) > 1.0, "pausing the slow script saves most of 1.5 ms: %s" % rows[0])
	assert_true(float((rows[1] as Dictionary)["saved_ms"]) < 0.5, "40 spinners cost little: %s" % rows[1])
	assert_eq((rows[2] as Dictionary).get("note"), "matched nothing", "an empty toggle says so")
	assert_true((level.get_node("SlowThing") as Node3D).visible, "a paused group is put back")
	assert_eq(level.get_node("SlowThing").process_mode, Node.PROCESS_MODE_INHERIT)


func test_property_toggle_restores_values() -> void:
	var level: Node3D = _level()
	var nodes: Array[Node] = GVPerf.toggle_nodes(level, {"class": "Light3D"})
	assert_eq(nodes.size(), 4)
	var switch: Array[Callable] = GVPerf.toggle_callables(nodes, {"property": "shadow_enabled", "value": false})
	switch[0].call()
	assert_false((nodes[0] as Light3D).shadow_enabled, "off")
	switch[1].call()
	assert_true((nodes[0] as Light3D).shadow_enabled, "back on")
	assert_eq(GVPerf.toggle_nodes(level, {"class": "Light3D", "match": "Lamp1"}).size(), 1, "narrowed by name")
	assert_eq(GVPerf.toggle_nodes(level, {"name": "only a label"}).size(), 0, "no group or class matches nothing")


func test_per_script_ranks_the_slow_script_first() -> void:
	var level: Node3D = _level()
	var found: Dictionary[String, Array] = GVPerf.per_frame_scripts(level)
	assert_eq((found["res://examples/perf/spinner.gd"] as Array).size(), 40)
	assert_eq((found["res://examples/perf/slow_thing.gd"] as Array).size(), 1)
	var report: Dictionary = await _probe(level, {"per_script": {"top": 5}})
	var scripts: Array = report["scripts"] as Array
	assert_eq((scripts[0] as Dictionary)["script"], "res://examples/perf/slow_thing.gd", "the costliest first")


func test_budget_and_hitches() -> void:
	var level: Node3D = _level()
	var slow: Node = level.get_node("SlowThing")
	slow.set("spike_every", 15)
	slow.set("spike_ms", 40.0)
	var report: Dictionary = await _probe(level, {"budget_ms": 0.5, "hitch_ms": 33.0, "tour": {"markers": "Tour_", "speed": 20.0}})
	assert_any_contains(_checks(report, "budget"), "budget 0.50 ms")
	assert_any_contains(_checks(report, "hitch"), "frames over 33 ms on the tour")
	slow.set("spike_every", 0)
	var calm: Dictionary = await _probe(level, {"budget_ms": 50.0, "tour": {"markers": "Tour_", "speed": 20.0}})
	assert_eq(_checks(calm, "budget") + _checks(calm, "hitch"), PackedStringArray(), "no spikes, generous budget")


func test_tour_needs_markers() -> void:
	var report: Dictionary = await _probe(_level(), {"tour": {"markers": "Nope_"}})
	assert_any_contains(PackedStringArray([str((report["tour"] as Dictionary).get("note", ""))]), "fewer than 2 Nope_ markers")


func test_growth_warns_when_nodes_pile_up() -> void:
	var level: Node3D = _level()
	var add := func() -> void:
		for i: int in 20:
			level.add_child(Node.new())
	stage.get_tree().process_frame.connect(add)
	var report: Dictionary = await _probe(level, {"settle": 10, "growth": {"warn_share": 0.2}})
	stage.get_tree().process_frame.disconnect(add)
	assert_any_contains(_checks(report, "growth"), "nodes grew from")
	assert_none_contains(_checks(report, "growth"), "memory_mb grew", "a few hundred nodes is not 20% more memory")
