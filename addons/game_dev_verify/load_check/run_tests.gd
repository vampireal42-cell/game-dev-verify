extends Node
## Runs every test_*.gd under the test folders (each extends GVTest) and every test_* method in it.
## Exit code 0 = all passed. Runs as a scene so a project's autoloads exist:
##   godot --headless --path . res://addons/game_dev_verify/load_check/run_tests.tscn -- [--dir res://tests] [--only name]
## --dir may repeat (default res://tests). --only keeps test files or methods whose name contains it.
## An engine error during a test fails that test (unless the test sets expect_engine_errors).

const DEFAULT_DIR: String = "res://tests"


func _ready() -> void:
	_run.call_deferred()


func _run() -> void:
	var args: PackedStringArray = OS.get_cmdline_user_args()
	var dirs: PackedStringArray = GVConfig.arg_list(args, "--dir")
	if dirs.is_empty():
		dirs.append(DEFAULT_DIR)
	var only: String = GVConfig.arg(args, "--only")
	var files: PackedStringArray = []
	for dir: String in dirs:
		collect(dir, files)
	var collector := GVErrorCollector.new()
	OS.add_logger(collector)
	var passed: int = 0
	var failed: int = 0
	var started: int = Time.get_ticks_msec()
	for path: String in files:
		var script := load(path) as GDScript
		var instance: Object = script.new() if script != null and script.can_instantiate() else null
		var test := instance as GVTest
		if test == null:
			printerr("  FAIL  %s does not load or does not extend GVTest" % path)
			failed += 1
			continue
		for method: Dictionary in test.get_method_list():
			var method_name: String = method["name"]
			if not method_name.begins_with("test_"):
				continue
			if not only.is_empty() and not method_name.contains(only) and not path.get_file().contains(only):
				continue
			test.failures.clear()
			test.expect_engine_errors = false
			test.stage = Node3D.new()
			test.stage.name = "Stage"
			add_child(test.stage)
			collector.take()
			await test.call(method_name)
			var engine_errors: PackedStringArray = collector.take()
			if not test.expect_engine_errors:
				for e: String in engine_errors:
					test.failures.append("engine error: %s" % e)
			test.stage.queue_free()
			await get_tree().process_frame
			if test.failures.is_empty():
				passed += 1
				print("  ok    %s::%s" % [path.get_file(), method_name])
			else:
				failed += 1
				for failure: String in test.failures:
					printerr("  FAIL  %s::%s  %s" % [path.get_file(), method_name, failure])
	OS.remove_logger(collector)
	print("Looked at %d test files in %s." % [files.size(), ", ".join(dirs)])
	print("%d passed, %d failed in %.1f s" % [passed, failed, (Time.get_ticks_msec() - started) / 1000.0])
	if passed + failed == 0:
		print("TESTS NOT RUN: no tests found")
		get_tree().quit(1)
		return
	print("TESTS PASSED" if failed == 0 else "TESTS FAILED")
	get_tree().quit(0 if failed == 0 else 1)


static func collect(dir_path: String, out: PackedStringArray) -> void:
	if FileAccess.file_exists(dir_path.path_join(".gdignore")):
		return
	for file: String in DirAccess.get_files_at(dir_path):
		if file.begins_with("test_") and file.get_extension() == "gd":
			out.append(dir_path.path_join(file))
	for sub: String in DirAccess.get_directories_at(dir_path):
		if not sub.begins_with("."):
			collect(dir_path.path_join(sub), out)
