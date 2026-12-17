class_name GVTool
extends Node
## Base for a command-line tool scene: reads --config, runs the check, prints findings and a "Looked at"
## line, writes --out (markdown) and a .json beside it, and quits 0 (pass), 1 (fail) or 2 (could not run
## or nothing checked). A subclass overrides tool_name() and run_tool(); "fail_on": "warn" in the config
## makes warnings fail too. --accept-known and --new (known findings) are done after the run by the
## wrapper's core/postrun.py, from the report this writes.

var args: PackedStringArray = []
var config: Dictionary = {}
## Set before adding the tool to the tree to run it inside another scene (core/batch.tscn): it takes
## these arguments instead of the command line and emits finished instead of quitting.
var batch: bool = false
var batch_args: PackedStringArray = []

signal finished(code: int)


## Short name for messages and the default report file, e.g. "anim".
func tool_name() -> String:
	return "tool"


func needs_config() -> bool:
	return true


## Where the short markdown report goes (the .json goes beside it).
func report_path() -> String:
	return GVConfig.arg(args, "--out", GVReport.default_out(tool_name()))


## Override. Returns {"count": int (things looked at; 0 = NOT RUN), "looked_at": String,
## "findings": Array[GVFinding], "lines": PackedStringArray (optional extra output), "data": Dictionary
## (optional, goes into the json)} or {"error": String}.
func run_tool() -> Dictionary:
	await get_tree().process_frame
	return {"error": "run_tool() not written"}


func _ready() -> void:
	_main.call_deferred()


func _main() -> void:
	args = batch_args if batch else OS.get_cmdline_user_args()
	var errors: PackedStringArray = []
	var config_path: String = GVConfig.arg(args, "--config")
	if not config_path.is_empty():
		config = GVConfig.load_json(config_path, errors)
	elif needs_config():
		errors.append("--config is required")
	var result: Dictionary = {}
	var typos: PackedStringArray = GVConfig.typos(config) if errors.is_empty() else PackedStringArray()
	for t: String in typos:
		printerr("  config ", t)
	if errors.is_empty():
		result = await run_tool()
		# A misspelt setting silently falls back to its default: say so in the report too.
		if not result.has("error"):
			var found: Array = result.get("findings", []) as Array
			for t: String in typos:
				found.append(GVFinding.new("config_typo", GVFinding.WARN, "code", "%s: %s" % [config_path.get_file(), t]))
			result["findings"] = found
		if result.has("error"):
			errors.append(str(result["error"]))
	if not errors.is_empty():
		for e: String in errors:
			printerr("  ", e)
		print("%s NOT RUN" % tool_name().to_upper())
		_done(2)
		return
	var code: int = finish(result)
	_done(code)


func _done(code: int) -> void:
	if batch:
		finished.emit(code)
	else:
		get_tree().quit(code)


## Prints and writes the result; returns the exit code. Public so tests can check the wording.
func finish(result: Dictionary) -> int:
	var findings: Array[GVFinding] = []
	for item: Variant in result.get("findings", []) as Array:
		findings.append(item as GVFinding)
	var lines: PackedStringArray = result.get("lines", PackedStringArray()) as PackedStringArray
	for line: String in lines:
		print(line)
	for f: GVFinding in findings:
		print("  %s" % f)
	var count: int = int(result.get("count", 0))
	print(str(result.get("looked_at", "Looked at %d item(s)." % count)))
	var md: PackedStringArray = ["# %s" % tool_name(), "", str(result.get("looked_at", "")), ""]
	for line: String in lines:
		md.append("    " + line)
	if not findings.is_empty():
		md.append("")
	for f: GVFinding in findings:
		md.append("- **%s** `%s` (%s): %s" % [f.level, f.check, f.fixer, f.text])
	var out: String = report_path()
	GVReport.write_text(out, "\n".join(md) + "\n")
	var data: Dictionary = (result.get("data", {}) as Dictionary).duplicate()
	data["findings"] = GVReport.findings_to_array(findings)
	data["count"] = count
	data["fail_on"] = str(config.get("fail_on", "fail"))
	GVReport.write_json(out.get_basename() + ".json", data)
	# The wrapper's post-run step (core/postrun.py) reads this: known findings, the trend line.
	GVReport.mark_last(out.get_basename() + ".json")
	print("%s: -> %s" % [tool_name(), ProjectSettings.globalize_path(out)])
	if count == 0:
		print("%s NOT RUN: nothing checked" % tool_name().to_upper())
		return 2
	var failing: bool = GVReport.count(findings, GVFinding.FAIL) > 0
	if str(config.get("fail_on", "fail")) == "warn":
		failing = failing or GVReport.count(findings, GVFinding.WARN) > 0
	print("%s %s" % [tool_name().to_upper(), "FAILED" if failing else "PASSED"])
	return 1 if failing else 0


## Paths under `roots` whose file name matches one of `globs` (e.g. "*.tscn"), skipping `skip` prefixes
## and dot folders. Sorted.
static func files(roots: PackedStringArray, globs: PackedStringArray, skip: PackedStringArray = []) -> PackedStringArray:
	var out: PackedStringArray = []
	for root: String in roots:
		_walk(root, globs, skip, out)
	out.sort()
	return out


static func _walk(dir_path: String, globs: PackedStringArray, skip: PackedStringArray, out: PackedStringArray) -> void:
	for prefix: String in skip:
		if dir_path.begins_with(prefix):
			return
	var dir := DirAccess.open(dir_path)
	if dir == null or FileAccess.file_exists(dir_path.path_join(".gdignore")):
		return
	for sub: String in dir.get_directories():
		if not sub.begins_with("."):
			_walk(dir_path.path_join(sub), globs, skip, out)
	for file: String in dir.get_files():
		var path: String = dir_path.path_join(file)
		for glob: String in globs:
			if file.match(glob) or path.match(glob):
				out.append(path)
				break


## True if `path` matches one of the globs ("**" works like "*", since String.match's * spans slashes).
static func matches(path: String, globs: Variant) -> bool:
	for glob: Variant in globs as Array:
		var g: String = str(glob).replace("**", "*")
		if not g.begins_with("res://") and not g.begins_with("*"):
			g = "res://" + g
		if path.match(g):
			return true
	return false
