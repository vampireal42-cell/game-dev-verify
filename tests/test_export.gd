extends GVTest
## Export check on the example presets.

const ExportCheck: GDScript = preload("res://addons/game_dev_verify/export/export_check.gd")


func test_example_presets() -> void:
	var presets: Array[Dictionary] = ExportCheck.read_presets("res://examples/export/export_presets.cfg")
	assert_eq(presets.size(), 2)
	var deps: PackedStringArray = ExportCheck.dependencies("res://examples/export/main.tscn")
	assert_true(deps.has("res://examples/export/art/sky.tres"), str(deps))
	var data: Dictionary = ExportCheck.data_files(PackedStringArray(["res://examples/export/game.gd"]))
	assert_eq(data.size(), 2)
	var win: PackedStringArray = []
	for f: GVFinding in ExportCheck.check_preset(presets[0], deps, data):
		win.append(f.check)
	win.sort()
	assert_eq(win, PackedStringArray(["export_data_left", "export_excluded", "export_no_path"]), "Windows drops the sky and the json")
	assert_eq(ExportCheck.check_preset(presets[1], deps, data).size(), 0, "Linux ships *.json and excludes nothing")
	assert_eq(ExportCheck.missing_data(data).size(), 1, "credits.txt doesn't exist")


func test_filters() -> void:
	assert_true(ExportCheck.filtered("res://data/levels.json", PackedStringArray(["*.json"])))
	assert_true(ExportCheck.filtered("res://art/x/sky.tres", PackedStringArray(["art/*"])))
	assert_false(ExportCheck.filtered("res://data/levels.json", PackedStringArray(["*.txt"])))
