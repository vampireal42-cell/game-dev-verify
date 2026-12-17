extends GVTest
## The soak probe, on short runs: a scene that leaks orphan nodes every frame, and the calm example
## perf scene.

const PROBE: GDScript = preload("res://addons/game_dev_verify/soak/soak_probe.gd")


func _soak(scene: String, config: Dictionary) -> Dictionary:
	var level: Node = (load(scene) as PackedScene).instantiate()
	stage.add_child(level)
	var base: Dictionary = {"seconds": 2.5, "min_seconds": 2.0, "sample_every": 0.4, "warmup": 0.5, "hitch_ms": 200.0}
	base.merge(config, true)
	return await PROBE.soak(stage, level, base)


func _texts(report: Dictionary, check: String) -> PackedStringArray:
	var out: PackedStringArray = []
	for f: GVFinding in report["findings"] as Array[GVFinding]:
		if f.check == check:
			out.append(f.text)
	return out


func test_orphan_leak_fails() -> void:
	var report: Dictionary = await _soak("res://tests/fixtures/soak/leaky.tscn", {})
	assert_eq(report["verdict"], "FAIL")
	assert_any_contains(_texts(report, "orphans"), "orphan nodes climbed steadily")
	assert_true((report["samples"] as Array).size() >= 5, "sampled along the way")


func test_calm_scene_passes() -> void:
	var report: Dictionary = await _soak("res://examples/perf/perf_scene.tscn", {})
	assert_eq(_texts(report, "orphans"), PackedStringArray(), "no orphan climb")
	assert_true(report["verdict"] == "PASS" or report["verdict"] == "PASS WITH CONCERNS", "verdict %s: %s" % [report["verdict"], GVReport.findings_to_array(report["findings"] as Array[GVFinding])])


func test_short_run_is_never_a_pass() -> void:
	var report: Dictionary = await _soak("res://examples/perf/perf_scene.tscn", {"min_seconds": 600.0})
	assert_eq(report["verdict"], "NOT ASSESSED")
	assert_any_contains(PROBE.lines(report), "never a pass")


func test_hitches_are_counted() -> void:
	var level: Node = (load("res://examples/perf/perf_scene.tscn") as PackedScene).instantiate()
	level.get_node("SlowThing").set("spike_every", 10)
	level.get_node("SlowThing").set("spike_ms", 60.0)
	stage.add_child(level)
	var report: Dictionary = await PROBE.soak(stage, level, {"seconds": 2.0, "min_seconds": 1.0, "sample_every": 0.5, "warmup": 0.2, "hitch_ms": 40.0})
	assert_any_contains(_texts(report, "hitch"), "frames over 40 ms")
