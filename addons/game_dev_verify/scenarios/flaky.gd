extends Node
## Flakiness report from the scenario history (see GVFlaky):
##   godot --headless --path . res://addons/game_dev_verify/scenarios/flaky.tscn -- [--history FILE] [--only NAME] [--out FILE.md]
## Exit 0 = STABLE, 1 = FLAKY or FAILING, 2 = NOT ASSESSED (no history, or too few runs).


func _ready() -> void:
	_run.call_deferred()


func _run() -> void:
	var args: PackedStringArray = OS.get_cmdline_user_args()
	var history: String = GVConfig.arg(args, "--history", "")
	var report: Dictionary = GVFlaky.classify(GVHistory.read(history), GVConfig.arg(args, "--only"))
	var out: PackedStringArray = GVFlaky.lines(report)
	print("History: %s" % GVHistory.path_or_default(history))
	for line: String in out:
		print(line)
	var md: PackedStringArray = ["# Flakiness", "", "History: `%s`" % GVHistory.path_or_default(history), ""]
	for line: String in out:
		md.append(("- " + line.strip_edges()) if line.begins_with("  ") else line)
	var path: String = GVConfig.arg(args, "--out", GVReport.default_out("flaky"))
	GVReport.write_text(path, "\n".join(md) + "\n")
	GVReport.write_json(path.get_basename() + ".json", report)
	var verdict: String = report["verdict"]
	get_tree().quit(0 if verdict == "STABLE" else (2 if verdict == "NOT ASSESSED" else 1))
