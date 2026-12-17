extends Node
## Runs scenario scenes (each quits 0 = pass, 1 = fail) as headless processes, a few at a time, retries
## each failure once on its own, and appends every result to the history the flakiness report reads.
##   godot --headless --path . res://addons/game_dev_verify/scenarios/scenarios.tscn -- [options]
## Options:
##   --dir res://tests/scenarios   folder of scenario scenes (repeatable; default res://tests/scenarios)
##   --deep                        include subfolders
##   --only NAME                   scenes whose file name contains NAME
##   --jobs 4                      scenes at once (use fewer when other Godot jobs share the machine)
##   --timeout 120                 seconds per scene before it is stopped
##   --no-retry                    count a first failure as final
##   --repeat 1                    run everything this many times (a soak for flakiness)
##   --history FILE                default res://.godot/gv_history/results.tsv; "none" to skip
##   --out FILE.md                 default user://scenarios.md
## Exit 0 = every scene passed (pass-on-retry counts as passed but is named), 1 = some failed, 2 = none found.


func _ready() -> void:
	_run.call_deferred()


func _run() -> void:
	var args: PackedStringArray = OS.get_cmdline_user_args()
	var dirs: PackedStringArray = GVConfig.arg_list(args, "--dir")
	if dirs.is_empty():
		dirs.append("res://tests/scenarios")
	var scenes: PackedStringArray = GVScenarioRunner.find(dirs, GVConfig.arg(args, "--only"), args.has("--deep"))
	if scenes.is_empty():
		print("Looked at 0 scenes in %s." % ", ".join(dirs))
		print("SCENARIOS NOT RUN: none found")
		get_tree().quit(2)
		return
	var jobs: int = int(GVConfig.arg(args, "--jobs", "4"))
	var timeout: float = float(GVConfig.arg(args, "--timeout", "120"))
	var repeat: int = maxi(int(GVConfig.arg(args, "--repeat", "1")), 1)
	var history: String = GVConfig.arg(args, "--history", "")
	var commit: String = GVHistory.commit()
	var runner := GVScenarioRunner.new(self)
	var md: PackedStringArray = ["# Scenarios", "", "Commit %s, %d scene(s), %d run(s), %d at a time, %.0f s limit each." % [commit, scenes.size(), repeat, jobs, timeout], ""]
	var failed: bool = false
	var started: int = Time.get_ticks_msec()
	for r: int in repeat:
		var run_id: String = GVHistory.new_run_id()
		runner.log_dir = ProjectSettings.globalize_path("user://gv_scenarios").path_join(run_id)
		var rows: Array[Dictionary] = await runner.run(scenes, jobs, timeout, not args.has("--no-retry"))
		if history != "none":
			GVHistory.append(history, run_id, commit, rows)
		md.append("## Run %d (%s)" % [r + 1, run_id])
		for row: Dictionary in rows:
			var line: String = "%-14s %-28s %5.1f s  %s" % [row["outcome"], row["test"], row["seconds"], row["detail"]]
			print("  " + line)
			md.append("- `%s` **%s** %.1f s %s" % [row["test"], row["outcome"], row["seconds"], row["detail"]])
			if row["outcome"] == GVHistory.FAIL or row["outcome"] == GVHistory.TIMEOUT:
				failed = true
				md.append("  log: `%s`" % row["log"])
		md.append("")
	print("Looked at %d scene(s) x %d run(s) in %.1f s; commit %s; history: %s" % [scenes.size(), repeat,
		(Time.get_ticks_msec() - started) / 1000.0, commit, "not written" if history == "none" else GVHistory.path_or_default(history)])
	GVReport.write_text(GVConfig.arg(args, "--out", GVReport.default_out("scenarios")), "\n".join(md) + "\n")
	print("SCENARIOS FAILED" if failed else "SCENARIOS PASSED")
	get_tree().quit(1 if failed else 0)
