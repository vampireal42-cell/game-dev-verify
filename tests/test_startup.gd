extends GVTest
## Load time and memory: dependencies and their sizes, a cold load's numbers.


func test_dependencies_and_textures() -> void:
	var tool: GDScript = load("res://addons/game_dev_verify/startup/startup_check.gd") as GDScript
	var deps: Array[Dictionary] = tool.call("dependencies", "res://examples/anim2d/walker.tscn")
	var by_path: Dictionary = {}
	for d: Dictionary in deps:
		by_path[d["path"]] = d
	assert_true(by_path.has("res://examples/anim2d/walk.png"), "found: %s" % [by_path.keys()])
	var walk: Dictionary = by_path["res://examples/anim2d/walk.png"]
	assert_true(float(walk["mb"]) > 0.0, "the imported file's size, not the source's")
	assert_true(float(walk["texture_mb"]) > 0.0, "a texture has a memory estimate")


func test_cold_load_measures_ready_and_memory() -> void:
	var tool: GDScript = load("res://addons/game_dev_verify/startup/startup_check.gd") as GDScript
	var m: Dictionary = await tool.call("measure", "res://examples/startup/slow_level.tscn", stage.get_tree())
	assert_false(m.has("error"))
	assert_true(float(m["memory_mb"]) > 20.0, "40 000 nodes: %s" % [m])
	assert_true(float(m["ready_ms"]) > float(m["load_ms"]), "the time is in _ready, not loading")
	assert_true(absf(float(m["total_ms"]) - float(m["load_ms"]) - float(m["ready_ms"])) < 0.2)
