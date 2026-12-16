class_name GVHistory
extends RefCounted
## The results history that flakiness reports read: one tab-separated row per test per run.
##   run_id  commit  test  outcome  detail
## outcome: pass, fail, pass-on-retry, timeout. commit ends in "+dirty" when the working tree had
## uncommitted changes (the same commit with different code is not the same commit).
## Default file: res://.godot/gv_history/results.tsv (inside .godot/, so never committed).

const DEFAULT_PATH: String = "res://.godot/gv_history/results.tsv"
const PASS: String = "pass"
const FAIL: String = "fail"
const RETRY: String = "pass-on-retry"
const TIMEOUT: String = "timeout"


static func path_or_default(path: String) -> String:
	return ProjectSettings.globalize_path(path if not path.is_empty() else DEFAULT_PATH)


## A new run id: date-time plus a random tail, so two runs in one second differ.
static func new_run_id() -> String:
	return "%s-%04d" % [Time.get_datetime_string_from_system(false, true).replace(" ", "_").replace(":", ""), randi() % 10000]


## The short commit of the project's git checkout, "+dirty" if it has uncommitted changes, or
## "unknown" outside git.
static func commit() -> String:
	var project: String = ProjectSettings.globalize_path("res://")
	var output: Array = []
	if OS.execute("git", ["-C", project, "rev-parse", "--short", "HEAD"], output, true) != 0 or output.is_empty():
		return "unknown"
	var id: String = str(output[0]).strip_edges()
	var status: Array = []
	if OS.execute("git", ["-C", project, "status", "--porcelain"], status, true) == 0 and not str(status[0]).strip_edges().is_empty():
		id += "+dirty"
	return id


## Appends rows: each {"test", "outcome", "detail"}.
static func append(path: String, run_id: String, commit_id: String, rows: Array[Dictionary]) -> bool:
	var full: String = path_or_default(path)
	DirAccess.make_dir_recursive_absolute(full.get_base_dir())
	var file := FileAccess.open(full, FileAccess.READ_WRITE if FileAccess.file_exists(full) else FileAccess.WRITE)
	if file == null:
		printerr("could not write history %s (%s)" % [full, error_string(FileAccess.get_open_error())])
		return false
	file.seek_end()
	for row: Dictionary in rows:
		var detail: String = str(row.get("detail", "")).replace("\t", " ").replace("\n", " ").replace("\r", "").left(200)
		file.store_line("\t".join(PackedStringArray([run_id, commit_id, str(row["test"]), str(row["outcome"]), detail])))
	file.close()
	return true


## Every row: {"run", "commit", "test", "outcome", "detail"}, in file order. [] if there's no file.
static func read(path: String) -> Array[Dictionary]:
	var out: Array[Dictionary] = []
	var full: String = path_or_default(path)
	if not FileAccess.file_exists(full):
		return out
	for line: String in FileAccess.get_file_as_string(full).split("\n", false):
		var parts: PackedStringArray = line.strip_edges(false, true).split("\t")
		if parts.size() < 4:
			continue
		out.append({"run": parts[0], "commit": parts[1], "test": parts[2], "outcome": parts[3], "detail": parts[4] if parts.size() > 4 else ""})
	return out
