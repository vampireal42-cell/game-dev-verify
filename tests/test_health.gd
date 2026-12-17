extends GVTest
## Project map, code health and data check, on small fixtures and the data example.


func _texts(findings: Array[GVFinding], check: String) -> PackedStringArray:
	var out: PackedStringArray = []
	for f: GVFinding in findings:
		if f.check == check:
			out.append(f.text)
	return out


func test_map_reads_scripts_and_scenes() -> void:
	var map: Dictionary = GVProjectMap.scan(PackedStringArray(["res://tests/fixtures/health", "res://examples/data"]), PackedStringArray())
	var script: Dictionary = GVProjectMap.read_script("res://examples/data/example_item.gd")
	assert_eq(script["class"], "ExampleItem")
	assert_eq(script["extends"], "Resource")
	assert_any_contains(script["exports"] as PackedStringArray, "weight: float")
	var linked: Dictionary = GVProjectMap.read_script("res://tests/fixtures/health/linked.gd")
	assert_any_contains(linked["funcs"] as PackedStringArray, "on_pressed() -> void")
	var scene: Dictionary = GVProjectMap.read_scene("res://tests/fixtures/health/linked.tscn")
	assert_eq(scene["root"], "Linked")
	assert_eq(scene["script"], "res://tests/fixtures/health/linked.gd")
	assert_eq((scene["connections"] as Array).size(), 3)
	assert_any_contains(scene["groups"] as PackedStringArray, "ticking")
	var md: String = GVProjectMap.markdown(map)
	assert_true(md.contains("class `ExampleItem` extends `Resource`"), "markdown names classes")
	assert_true(md.contains("connects `Timer`.timeout -> `.`.on_pressed()"))


func test_health_connections_and_paths() -> void:
	expect_engine_errors = true  # instancing the fixture logs its connection to a signal that doesn't exist
	var health := GVCodeHealth.new({"roots": ["res://tests/fixtures/health"], "skip": []})
	health.check_scenes()
	var conns: PackedStringArray = _texts(health.findings, "connection")
	assert_eq(conns.size(), 2, "two broken, one fine: %s" % [conns])
	assert_any_contains(conns, "connected to on_renamed(), which . doesn't have")
	assert_any_contains(conns, "Timer has no signal 'fired'")
	var paths: PackedStringArray = _texts(health.findings, "node_path")
	assert_eq(paths.size(), 1, "only the broken path; %%Panel and get_node_or_null are fine: %s" % [paths])
	assert_any_contains(paths, "refers to 'OldName/Lamp'")


func test_health_dead_files() -> void:
	var health := GVCodeHealth.new({"roots": ["res://tests/fixtures/health"], "skip": [], "entry": []})
	health.check_dead_files()
	var dead: PackedStringArray = _texts(health.findings, "dead_file")
	# (built up so this file doesn't refer to the fixture by its path)
	assert_any_contains(dead, "res://tests/fixtures/health/" + "unused" + ".tres")
	assert_none_contains(dead, "linked.gd", "the scene refers to its script")


func test_owners_need_a_known_owner() -> void:
	var health := GVCodeHealth.new({"owners": {"art": ["assets/**"]}})
	health.check_owners("HEAD", "sound")
	assert_any_contains(_texts(health.findings, "owners"), "no owner 'sound'")
	assert_true(GVTool.matches("res://assets/a/b.png", ["assets/**"]))
	assert_false(GVTool.matches("res://code/a.gd", ["assets/**"]))


func test_data_rules_and_table() -> void:
	var errors: PackedStringArray = []
	var checker := GVDataCheck.new()
	checker.check(GVConfig.load_json("res://examples/data/data.json", errors))
	assert_eq(checker.count, 3)
	var texts: PackedStringArray = []
	for f: GVFinding in checker.findings:
		texts.append(f.text)
	assert_any_contains(texts, "anvil.tres: title is empty")
	assert_any_contains(texts, "anvil.tres: weight = -3, outside 0..50")
	assert_any_contains(texts, "anvil.tres: kind = rock, not one of")
	assert_any_contains(texts, "anvil.tres: scene points at res://examples/missing.tscn")
	assert_any_contains(texts, "id=lamp is also used by")
	assert_eq(checker.findings.size(), 5, "nothing about apple or lamp: %s" % [texts])
	assert_any_contains(checker.tables, "| apple | apple | Apple | 0.2 | food |")


func test_node_path_forms() -> void:
	# Found in a real project: "$Sound.play()" was read as a node called "Sound.play".
	var path: String = "user://health_paths.gd.txt"
	var f := FileAccess.open(path, FileAccess.WRITE)
	f.store_string("func _ready() -> void:\n\t$Sound.play()\n\t$Body/Arm.set_transform(Transform3D())\n" +
		"\tvar x: Node = $\"Odd Name\"\n\tvar y: Node = get_node(^\"Sound\")\n\tvar z: Node = other.get_node(\"NotMine\")\n" +
		"\t$Missing.queue_free()\n\tget_node(\"Gone\").hide()\n")
	f.close()
	var root := Node.new()
	for n: String in ["Sound", "Body", "Odd Name"]:
		var c := Node3D.new()
		c.name = n
		root.add_child(c)
	var arm := Node3D.new()
	arm.name = "Arm"
	root.get_node("Body").add_child(arm)
	var health := GVCodeHealth.new({})
	health.check_node_paths("test.tscn", root, root, path)
	var missing: PackedStringArray = []
	for finding: GVFinding in health.findings:
		missing.append(finding.text.get_slice("'", 1))
	assert_eq(missing, PackedStringArray(["Missing", "Gone"]), "only the two missing nodes")
	root.free()
