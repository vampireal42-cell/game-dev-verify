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
	for key: String in GVDock.CHECKS:
		var scene: String = GVDock.ADDON + str((GVDock.CHECKS[key] as Array)[0])
		assert_true(ResourceLoader.exists(scene), "%s -> %s" % [key, scene])
