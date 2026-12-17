class_name GVScenarioRunner
extends RefCounted
## Runs scenario scenes as separate headless Godot processes, a few at a time, each with a time limit.
## A scenario is any scene that does its thing and quits with exit code 0 (pass) or 1 (fail),
## printing what went wrong. A failure is run once more on its own before it counts: if it passes
## then, it is recorded as pass-on-retry (flaky), never as a plain pass.
## Each process gets the user args `--gv-attempt N` (1 or 2), which a scenario may ignore.

var host: Node
## Folder for this run's logs (one per scenario per attempt).
var log_dir: String = ""


func _init(host_node: Node) -> void:
	host = host_node


## Every *.tscn in the folders (not their subfolders unless `deep`), sorted, filtered by name part.
static func find(dirs: PackedStringArray, only: String = "", deep: bool = false) -> PackedStringArray:
	var out: PackedStringArray = []
	for dir: String in dirs:
		var found: PackedStringArray = []
		if deep:
			GVLoadCheck.collect(dir, [], found, PackedStringArray(["tscn"]))
		else:
			_flat(dir, found)
		out.append_array(found)
	out.sort()
	if only.is_empty():
		return out
	var kept: PackedStringArray = []
	for path: String in out:
		if path.get_file().contains(only):
			kept.append(path)
	return kept


static func _flat(dir: String, out: PackedStringArray) -> void:
	for file: String in DirAccess.get_files_at(dir):
		if file.ends_with(".tscn"):
			out.append(dir.path_join(file))


## Runs the scenes; returns one row per scene: {"test", "outcome", "detail", "seconds", "log"}.
## `jobs` at once, `timeout` seconds each, `retry` failures once more on their own.
func run(scenes: PackedStringArray, jobs: int, timeout: float, retry: bool) -> Array[Dictionary]:
	if log_dir.is_empty():
		log_dir = ProjectSettings.globalize_path("user://gv_scenarios").path_join(GVHistory.new_run_id())
	DirAccess.make_dir_recursive_absolute(log_dir)
	var first: Dictionary[String, Dictionary] = await _batch(scenes, maxi(jobs, 1), timeout, 1)
	var rows: Array[Dictionary] = []
	for scene: String in scenes:
		var result: Dictionary = first[scene]
		var row: Dictionary = {"test": scene.get_file().get_basename(), "outcome": result["outcome"], "detail": result["detail"],
			"seconds": result["seconds"], "log": result["log"]}
		if result["outcome"] != GVHistory.PASS and retry:
			var again: Dictionary = (await _batch(PackedStringArray([scene]), 1, timeout, 2))[scene]
			if again["outcome"] == GVHistory.PASS:
				row["outcome"] = GVHistory.RETRY
				row["detail"] = "first try: %s" % result["detail"]
			else:
				row["detail"] = "%s; retry: %s" % [result["detail"], again["detail"]]
				row["log"] = again["log"]
		rows.append(row)
	return rows


## Runs scenes `jobs` at a time. Returns scene -> {"outcome", "detail", "seconds", "log"}.
func _batch(scenes: PackedStringArray, jobs: int, timeout: float, attempt: int) -> Dictionary[String, Dictionary]:
	var results: Dictionary[String, Dictionary] = {}
	var waiting: PackedStringArray = scenes.duplicate()
	var running: Dictionary[String, Array] = {}  # scene -> [pid, started_msec, log]
	var project: String = ProjectSettings.globalize_path("res://")
	while not waiting.is_empty() or not running.is_empty():
		while running.size() < jobs and not waiting.is_empty():
			var scene: String = waiting[0]
			waiting.remove_at(0)
			var log_path: String = log_dir.path_join("%s.%d.log" % [scene.get_file().get_basename(), attempt])
			var pid: int = OS.create_process(OS.get_executable_path(), ["--headless", "--path", project, "--log-file", log_path,
				scene, "--", "--gv-attempt", str(attempt)])
			if pid <= 0:
				results[scene] = {"outcome": GVHistory.FAIL, "detail": "could not start Godot", "seconds": 0.0, "log": log_path}
				continue
			running[scene] = [pid, Time.get_ticks_msec(), log_path]
		await host.get_tree().process_frame
		for scene: String in running.keys():
			var entry: Array = running[scene]
			var pid: int = entry[0]
			var seconds: float = (Time.get_ticks_msec() - int(entry[1])) / 1000.0
			if OS.is_process_running(pid):
				if seconds > timeout:
					OS.kill(pid)
					results[scene] = {"outcome": GVHistory.TIMEOUT, "detail": "no result after %.0f s: stopped" % timeout, "seconds": seconds, "log": entry[2]}
					running.erase(scene)
				continue
			var code: int = OS.get_process_exit_code(pid)
			var log_text: String = FileAccess.get_file_as_string(str(entry[2])) if FileAccess.file_exists(str(entry[2])) else ""
			var errors: bool = log_text.contains("SCRIPT ERROR") or log_text.contains("Parse Error")
			var outcome: String = GVHistory.PASS if code == 0 and not errors else GVHistory.FAIL
			results[scene] = {"outcome": outcome, "detail": "" if outcome == GVHistory.PASS else _why(code, log_text), "seconds": snappedf(seconds, 0.1), "log": entry[2]}
			running.erase(scene)
	return results


## The first useful failure line of a log.
static func _why(code: int, log_text: String) -> String:
	for line: String in log_text.split("\n", false):
		var clean: String = line.strip_edges()
		if clean.contains("SCRIPT ERROR") or clean.contains("Parse Error") or clean.begins_with("FAIL") or clean.contains(" FAIL"):
			return "exit %d: %s" % [code, clean.left(160)]
	return "exit %d" % code
