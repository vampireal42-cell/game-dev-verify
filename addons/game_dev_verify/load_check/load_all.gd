extends Node
## Loads every script, scene and resource in the project (or only what changed) and fails if any
## doesn't load, can't be instanced, or makes the engine report an error. Runs as a scene so the
## project's autoloads are registered like in the game. Import first (bin/gv.sh does).
##   godot --headless --path . res://addons/game_dev_verify/load_check/load_all.tscn -- [options]
## Options:
##   --root res://       where to start (default res://)
##   --skip res://dir    folder to leave out (repeatable or comma-separated); .gdignore folders and
##                       folders starting with a dot are always left out
##   --changed REF       only files changed since the git ref (e.g. HEAD, main), plus every file
##                       that uses them
##   --files a,b         only these files, plus every file that uses them
## Exit 0 = passed, 1 = problems, 2 = could not run (bad arguments, git error).


func _ready() -> void:
	_run.call_deferred()


func _run() -> void:
	var args: PackedStringArray = OS.get_cmdline_user_args()
	var root: String = GVConfig.arg(args, "--root", "res://")
	var skips: PackedStringArray = GVConfig.arg_list(args, "--skip")
	var changed_ref: String = GVConfig.arg(args, "--changed")
	var only: PackedStringArray = GVConfig.arg_list(args, "--files")
	var all_files: PackedStringArray = []
	GVLoadCheck.collect(root, skips, all_files)
	# Reloading the script that is running corrupts it: never check this runner itself.
	all_files.erase((get_script() as Script).resource_path)
	var paths: PackedStringArray = all_files
	var mode: String = "every file under %s" % root
	if not changed_ref.is_empty() or not only.is_empty():
		var errors: PackedStringArray = []
		var changed: PackedStringArray = only
		if not changed_ref.is_empty():
			changed = GVLoadCheck.changed_since(changed_ref, errors)
		if not errors.is_empty():
			for e: String in errors:
				printerr("  ", e)
			print("CHECK NOT RUN")
			get_tree().quit(2)
			return
		var wanted: PackedStringArray = GVLoadCheck.with_dependents(changed, all_files)
		paths = []
		for path: String in wanted:
			if all_files.has(path):
				paths.append(path)
		mode = "%d changed file(s) and what uses them" % changed.size()
	var started: int = Time.get_ticks_msec()
	var failures: PackedStringArray = GVLoadCheck.check_paths(paths)
	print("Looked at %d of %d files (%s) in %.1f s." % [paths.size(), all_files.size(), mode, (Time.get_ticks_msec() - started) / 1000.0])
	if failures.is_empty():
		print("CHECK PASSED" if not paths.is_empty() else "CHECK PASSED (nothing to check)")
		get_tree().quit(0)
		return
	for failure: String in failures:
		printerr("  FAIL  ", failure)
	print("CHECK FAILED (%d problems)" % failures.size())
	get_tree().quit(1)
