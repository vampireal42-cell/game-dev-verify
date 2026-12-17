class_name GVReport
extends RefCounted
## Grades and report files shared by the tools.
##
## Grading rules come from the config's "grading" section (all optional):
##   "soft": ["cover_gap"]   checks whose fails only lower the grade to B
##   "warns_per_fail": 2     every this many warnings count as one soft fail (0 = warnings never count)
##   "b_max_fails": 3        at most this many soft fails for a B
## A = no fails. B = only soft fails, at most b_max_fails. C = anything else.

const DEFAULT_WARNS_PER_FAIL: int = 2
const DEFAULT_B_MAX_FAILS: int = 3


## Where a check's report goes when --out isn't given: reports/gv/ in the project, where the
## dashboard (gv.sh dashboard) finds it. Keep reports/ out of version control.
const DIR: String = "res://reports/gv"


## Puts a .gdignore in reports/gv so Godot doesn't import the report images into the project.
static func hide_from_import() -> void:
	var marker: String = DIR + "/.gdignore"
	if not FileAccess.file_exists(marker):
		DirAccess.make_dir_recursive_absolute(ProjectSettings.globalize_path(DIR))
		var f := FileAccess.open(marker, FileAccess.WRITE)
		if f != null:
			f.close()


## Appends one line per run to reports/gv/trend.jsonl, for the dashboard's trend lines:
## {"time", "report", "count", "fails", "warns"}.
static func record_trend(report: String, looked_at: int, findings: Array[GVFinding]) -> void:
	var path: String = DIR + "/trend.jsonl"
	DirAccess.make_dir_recursive_absolute(ProjectSettings.globalize_path(DIR))
	var f := FileAccess.open(path, FileAccess.READ_WRITE) if FileAccess.file_exists(path) else FileAccess.open(path, FileAccess.WRITE)
	if f == null:
		return
	f.seek_end()
	f.store_line(JSON.stringify({"time": Time.get_datetime_string_from_system(true), "report": report, "count": looked_at,
		"fails": count(findings, GVFinding.FAIL), "warns": count(findings, GVFinding.WARN)}))
	f.close()


## Known findings (accepted for now, so only new ones fail): verify/known/TOOL.json, a list of keys.
## A key is the check, the node and the text with its numbers taken out, so "0.2 m" becoming
## "0.3 m" is still the same known problem; a new place or a new kind of problem is new.
static func known_key(f: GVFinding) -> String:
	var digits := RegEx.create_from_string("-?[0-9]+([.,][0-9]+)?")
	return "%s|%s|%s" % [f.check, f.node, digits.sub(f.text, "#", true)]


static func known_path(tool: String) -> String:
	return "res://verify/known/%s.json" % tool


## Saves every fail and warn as known. Returns how many.
static func save_known(tool: String, findings: Array[GVFinding]) -> int:
	var keys: PackedStringArray = []
	for f: GVFinding in findings:
		if f.level != GVFinding.NOTE and not keys.has(known_key(f)):
			keys.append(known_key(f))
	keys.sort()
	write_json(known_path(tool), {"tool": tool, "known": keys})
	return keys.size()


## Turns known findings into notes ("known: ..."). Returns how many were known.
static func apply_known(tool: String, findings: Array[GVFinding]) -> int:
	if not FileAccess.file_exists(known_path(tool)):
		return 0
	var data: Variant = JSON.parse_string(FileAccess.get_file_as_string(known_path(tool)))
	var known: Array = (data as Dictionary).get("known", []) as Array if data is Dictionary else []
	var n: int = 0
	for f: GVFinding in findings:
		if f.level != GVFinding.NOTE and known.has(known_key(f)):
			f.text = "known (%s): %s" % [f.level, f.text]
			f.level = GVFinding.NOTE
			n += 1
	return n


static func default_out(name: String) -> String:
	return "%s/%s.md" % [DIR, name]


static func grade(findings: Array[GVFinding], rules: Dictionary) -> String:
	var soft: Array = rules.get("soft", []) as Array
	var warns_per_fail: int = int(rules.get("warns_per_fail", DEFAULT_WARNS_PER_FAIL))
	var b_max: int = int(rules.get("b_max_fails", DEFAULT_B_MAX_FAILS))
	var fails: int = 0
	var warns: int = 0
	var hard: bool = false
	for f: GVFinding in findings:
		if f.level == GVFinding.WARN:
			warns += 1
		elif f.level == GVFinding.FAIL:
			fails += 1
			if not soft.has(f.check):
				hard = true
	if warns_per_fail > 0:
		fails += warns / warns_per_fail
	if fails == 0:
		return "A"
	return "C" if hard or fails > b_max else "B"


## Counts findings at a level.
static func count(findings: Array[GVFinding], level: String) -> int:
	var n: int = 0
	for f: GVFinding in findings:
		if f.level == level:
			n += 1
	return n


static func findings_to_array(findings: Array[GVFinding]) -> Array[Dictionary]:
	var out: Array[Dictionary] = []
	for f: GVFinding in findings:
		out.append(f.to_dict())
	return out


## Writes text to a res://, user:// or absolute path, making the folder. Returns false on failure.
static func write_text(path: String, text: String) -> bool:
	var folder: String = path.get_base_dir()
	if not folder.is_empty() and not DirAccess.dir_exists_absolute(folder):
		DirAccess.make_dir_recursive_absolute(folder)
	hide_from_import()
	var file := FileAccess.open(path, FileAccess.WRITE)
	if file == null:
		printerr("could not write %s (%s)" % [path, error_string(FileAccess.get_open_error())])
		return false
	file.store_string(text)
	file.close()
	return true


static func write_json(path: String, data: Variant) -> bool:
	return write_text(path, JSON.stringify(data, "  ", false))
