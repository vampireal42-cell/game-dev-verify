extends Node
## Runs several GVTool checks in one Godot process: gv all (see bin/gv.py) writes a plan and starts this.
##   godot --headless --path . res://addons/game_dev_verify/core/batch.tscn -- --plan reports/gv/batch_plan.json
## Plan: [{"command": "ui", "scene": "res://addons/game_dev_verify/ui/ui_check.tscn", "args": ["--config", "..."]}].
## Writes reports/gv/batch.json: [{"command", "code", "report", "seconds"}] and quits 0 (each check's own verdict is
## in its entry). A check that doesn't finish in "seconds" (default 600) is recorded as not run (2).


func _ready() -> void:
	_run.call_deferred()


func _run() -> void:
	var args: PackedStringArray = OS.get_cmdline_user_args()
	var plan: Variant = JSON.parse_string(FileAccess.get_file_as_string(GVConfig.arg(args, "--plan")))
	var limit: float = float(GVConfig.arg(args, "--seconds", "600"))
	var results: Array[Dictionary] = []
	for item: Variant in (plan as Array if plan is Array else []):
		var spec: Dictionary = item as Dictionary
		var command: String = str(spec.get("command", ""))
		print("== %s ==" % command)
		var packed := load(str(spec.get("scene", ""))) as PackedScene
		var tool := packed.instantiate() if packed != null else null
		if not tool is GVTool:
			printerr("  %s isn't a GVTool check: run it on its own" % command)
			results.append({"command": command, "code": 2, "report": ""})
			if tool != null:
				tool.free()
			continue
		var check := tool as GVTool
		check.batch = true
		check.batch_args = PackedStringArray(spec.get("args", []) as Array)
		var state: Dictionary = {"code": -1}
		check.finished.connect(func(code: int) -> void: state["code"] = code)
		add_child(check)
		var started: int = Time.get_ticks_msec()
		while int(state["code"]) < 0 and (Time.get_ticks_msec() - started) / 1000.0 < limit:
			await get_tree().process_frame
		var code: int = int(state["code"])
		if code < 0:
			printerr("  STOPPED: %s ran past %.0f s" % [command, limit])
			code = 2
		var report: String = ProjectSettings.globalize_path(check.report_path().get_basename() + ".json")
		results.append({"command": command, "code": code, "report": report if FileAccess.file_exists(report) else "",
			"seconds": (Time.get_ticks_msec() - started) / 1000.0})
		check.queue_free()
		await get_tree().process_frame
		Input.flush_buffered_events()
	GVReport.write_json(GVReport.DIR + "/batch.json", {"results": results})
	get_tree().quit(0)
