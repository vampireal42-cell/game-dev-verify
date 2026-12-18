extends GVTest
## The load-everything check and the changed-only selection.

const CHANGED: String = "res://tests/fixtures/changed"
const BROKEN: String = "res://tests/fixtures/broken"


func test_good_files_pass() -> void:
	var paths: PackedStringArray = []
	GVLoadCheck.collect(CHANGED, [], paths)
	assert_eq(paths.size(), 6, "the six fixture files are found: %s" % paths)
	assert_eq(GVLoadCheck.check_paths(paths), PackedStringArray(), "every good fixture loads")


func test_broken_script_fails() -> void:
	expect_engine_errors = true
	var failures: PackedStringArray = GVLoadCheck.check_paths([BROKEN + "/bad_script.gd"])
	assert_false(failures.is_empty(), "a script with an undeclared name is reported")


func test_missing_dependency_fails() -> void:
	expect_engine_errors = true
	var failures: PackedStringArray = GVLoadCheck.check_paths([BROKEN + "/missing_dependency.tscn"])
	assert_false(failures.is_empty(), "a scene instancing a missing file is reported")


func test_missing_file_fails() -> void:
	var failures: PackedStringArray = GVLoadCheck.check_paths([CHANGED + "/nope.tscn"])
	assert_any_contains(failures, "does not exist")


func test_gdignore_and_skip_are_honoured() -> void:
	var paths: PackedStringArray = []
	GVLoadCheck.collect("res://tests/fixtures", [CHANGED], paths)
	assert_none_contains(paths, "/broken/", "a .gdignore folder is left out")
	assert_none_contains(paths, "/changed/", "a --skip folder is left out")


func test_dependencies_are_read_without_loading() -> void:
	var deps: PackedStringArray = GVLoadCheck.dependencies_of(CHANGED + "/mid.tscn")
	assert_true(deps.has(CHANGED + "/leaf.tscn"), "mid.tscn uses leaf.tscn: %s" % deps)
	assert_true(deps.has(CHANGED + "/fixture_user.gd"), "mid.tscn uses fixture_user.gd: %s" % deps)


func test_changed_leaf_pulls_in_its_users() -> void:
	var all_files: PackedStringArray = []
	GVLoadCheck.collect(CHANGED, [], all_files)
	var picked: PackedStringArray = GVLoadCheck.with_dependents([CHANGED + "/leaf.tscn"], all_files)
	assert_true(picked.has(CHANGED + "/mid.tscn"), "direct user")
	assert_true(picked.has(CHANGED + "/top.tscn"), "user of a user")
	assert_false(picked.has(CHANGED + "/unrelated.tscn"), "unrelated files stay out")


func test_changed_class_pulls_in_scripts_that_name_it() -> void:
	var all_files: PackedStringArray = []
	GVLoadCheck.collect(CHANGED, [], all_files)
	var picked: PackedStringArray = GVLoadCheck.with_dependents([CHANGED + "/fixture_base.gd"], all_files)
	assert_true(picked.has(CHANGED + "/fixture_user.gd"), "uses the class by name")
	assert_true(picked.has(CHANGED + "/mid.tscn"), "the scene with that script")
	assert_true(picked.has(CHANGED + "/top.tscn"), "and the scene that instances it")
	assert_false(picked.has(CHANGED + "/leaf.tscn"), "leaf doesn't use the class")


func test_deleted_file_still_finds_its_users() -> void:
	var all_files: PackedStringArray = []
	GVLoadCheck.collect(CHANGED, [], all_files)
	all_files.erase(CHANGED + "/leaf.tscn")
	var picked: PackedStringArray = GVLoadCheck.with_dependents([CHANGED + "/leaf.tscn"], all_files)
	assert_true(picked.has(CHANGED + "/mid.tscn"), "a deleted file's users must be checked")


func test_headless_renderer_errors_are_not_the_games() -> void:
	var c := GVErrorCollector.new()
	var none: Array[ScriptBacktrace] = []
	c._log_error("material_get_instance_shader_parameters", "servers/rendering/dummy/storage/material_storage.cpp", 264,
		"", "Parameter \"material\" is null.", false, Logger.ERROR_TYPE_ERROR, none)
	assert_eq(c.take().size(), 0, "the headless renderer's stand-in has no materials: not the game's error")
	c._log_error("load", "res://player.gd", 3, "", "Invalid call.", false, Logger.ERROR_TYPE_SCRIPT, none)
	assert_eq(c.take().size(), 1, "the game's own errors are still collected")
