extends GVTest
## The editor dock's logic outside the editor: listing a report and what clicking a finding does.


func test_lists_a_report_and_picks() -> void:
	var report: Dictionary = {"findings": [
		GVFinding.new("offscreen", GVFinding.FAIL, "ui", "Credits is off-screen").on("Credits").to_dict(),
		GVFinding.new("floating", GVFinding.WARN, "layout", "a crate floats").at(Vector3(1, 2, 3)).to_dict()]}
	GVReport.write_json("user://dock_test/report.json", report)
	var dock := GVDock.new()
	stage.add_child(dock)
	assert_eq(dock.load_report("user://dock_test/report.json"), 2)
	var picked: Array[String] = []
	dock.select_requested.connect(func(p: String) -> void: picked.append(p))
	dock.pick(0)
	assert_eq(picked, ["Credits"] as Array[String], "a finding with a node selects it")
	dock.pick(1)
	assert_eq(picked.size(), 1, "one with a place shows it instead")
	assert_eq(dock.load_report("user://dock_test/none.json"), 0)


func test_ui_findings_carry_nodes() -> void:
	var errors: PackedStringArray = []
	var checker := GVUICheck.new(GVConfig.load_json("res://examples/ui/ui.json", errors), stage)
	await checker.run()
	var nodes: PackedStringArray = []
	for f: GVFinding in checker.findings:
		nodes.append(f.node)
	assert_true(nodes.has("Credits"), "%s" % [nodes])
	assert_true(nodes.has("Secret"))


func test_every_dock_check_exists() -> void:
	var gv_text: String = FileAccess.get_file_as_string("res://bin/gv.py")
	for key: String in GVDock.CHECKS:
		assert_true(gv_text.contains("\"%s\"" % key), "gv.py runs %s" % key)
		var scene: String = str((GVDock.CHECKS[key] as Array)[0])
		if not scene.is_empty():
			assert_true(ResourceLoader.exists(GVDock.ADDON + scene), "%s -> %s" % [key, scene])


func test_gv_args_and_finding_gv() -> void:
	assert_eq(GVDock.gv_args("level", " res://verify/level.json ", true), PackedStringArray(["level", "res://verify/level.json", "--new"]))
	assert_eq(GVDock.gv_args("load", "res://ignored.json", false), PackedStringArray(["load"]), "load takes no config")
	assert_eq(GVDock.gv_args("input", "", false), PackedStringArray(["input"]), "an optional config can be empty")
	var gv: PackedStringArray = GVDock.find_gv()
	assert_eq(gv.size(), 2, "this repository has bin/gv.py and Python")
	assert_true(gv[1].ends_with("gv.py"))


func test_runs_a_check_through_gv() -> void:
	var dock := GVDock.new()
	stage.add_child(dock)
	dock._check.select(GVDock.CHECKS.keys().find("tiles"))
	dock._config.text = "res://examples/tileset/tiles.json"
	dock.run_selected()
	var waited: float = 0.0
	while not dock._pipe.is_empty() and waited < 60.0:
		await stage.get_tree().create_timer(0.25).timeout
		waited += 0.25
	assert_true(dock._pipe.is_empty(), "the run finished")
	assert_true(dock._status.text.begins_with("failed (exit 1)"), dock._status.text)
	assert_true(dock.findings.size() >= 4, "the report's findings are listed: %d" % dock.findings.size())
	dock.queue_free()
