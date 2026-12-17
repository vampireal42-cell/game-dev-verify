class_name GVBrief
extends RefCounted
## Grades a design brief line by line from the checks that prove it. A line opts in with a tag:
##   - Every door fits the player <!-- gv: level res://verify/level.json | check=door_clearance -->
##   - The rifle stays out of his body <!-- gv: anim res://verify/anim.json | check=held_* | text=Rifle -->
##   - There is a pause menu <!-- gv: exists res://ui/pause_menu.tscn -->
##   - The HUD shows ammo <!-- gv: exists res://ui/hud.tscn::Ammo -->
##   - Damage halves with armour <!-- gv: test --only test_armour -->
## The words after "gv:" are a check (as in gv.sh: level, anim, ui, tiles, data...) and its arguments
## (the first one is its config when it takes one); after "|" come filters that pick the findings
## that would break this line: check=GLOB, text=SUBSTRING, node=SUBSTRING, level=fail|warn (default
## fail). Grades:
##   built      the check ran, looked at something, and no finding matches the line
##   broken     a matching finding (quoted)
##   missing    the check couldn't run or looked at nothing, or "exists" found no such file or node
##   unchecked  no tag: a person (or gv-eyes) has to judge it
## Each distinct check runs once, as its own Godot process with a time limit.

const ADDON: String = "res://addons/game_dev_verify/"
## check -> [scene under the addon, takes a config]
const TOOLS: Dictionary = {
	"load": ["load_check/load_all.tscn", false], "test": ["load_check/run_tests.tscn", false],
	"map": ["health/map.tscn", false], "health": ["health/health.tscn", false], "rpc": ["net/rpc_audit.tscn", false],
	"pieces": ["piece_check/piece_check.tscn", true], "level": ["level_audit/level_audit.tscn", true],
	"anim": ["anim/anim_check.tscn", true], "fit": ["anim/grip_fit.tscn", true], "ui": ["ui/ui_check.tscn", true],
	"audio": ["audio/audio_audit.tscn", true], "assets": ["assets/asset_audit.tscn", true], "data": ["health/data_check.tscn", true],
	"perf": ["perf/perf_probe.tscn", true], "coop": ["coop_smoke/coop_smoke.tscn", true], "soak": ["soak/soak_probe.tscn", true],
	"level2d": ["level2d/level_audit_2d.tscn", true], "tiles": ["tileset/tileset_check.tscn", true], "anim2d": ["anim2d/anim_check_2d.tscn", true],
	"replay": ["replay/replay.tscn", true], "monkey": ["play/monkey.tscn", true],
	"determinism": ["play/determinism.tscn", true], "bot": ["play/bot.tscn", true], "shots": ["shots/shots.tscn", true],
	"physics": ["physics/physics_check.tscn", true], "save": ["saveload/save_check.tscn", true],
	"input": ["input/input_check.tscn", true], "export": ["export/export_check.tscn", true], "a11y": ["core:a11y.py", true], "l10n": ["core:l10n.py", true],
	"startup": ["startup/startup_check.tscn", true], "handheld": ["handheld/handheld_check.tscn", true],
}

## Parsed lines: {"line": int, "text": String, "tool": String, "args": PackedStringArray, "filters": Dictionary}
## (tool "" for lines without a tag). Headings and blank lines are left out.
var items: Array[Dictionary] = []
## Run key -> {"code": int, "findings": Array, "count": int, "error": String, "report": String}
var runs: Dictionary = {}


## Reads the brief's list items (bullets, numbers, checkboxes) and any other line with a tag; prose,
## headings, tables and code blocks are left out.
static func parse(text: String) -> Array[Dictionary]:
	var out: Array[Dictionary] = []
	var fenced: bool = false
	var lines: PackedStringArray = text.split("\n")
	for i: int in lines.size():
		var raw: String = lines[i].strip_edges()
		if raw.begins_with("```"):
			fenced = not fenced
			continue
		if fenced or raw.is_empty() or raw.begins_with("#") or raw.begins_with("<!--") or raw.begins_with("|") or raw.begins_with(">"):
			continue
		var item: Dictionary = {"line": i + 1, "tool": "", "args": PackedStringArray(), "filters": {}}
		var tag_at: int = raw.find("<!-- gv:")
		var words: String = raw.substr(0, tag_at) if tag_at >= 0 else raw
		var listed: bool = false
		for bullet: String in ["- [ ] ", "- [x] ", "- ", "* ", "+ "]:
			if words.begins_with(bullet):
				words = words.substr(bullet.length())
				listed = true
				break
		var number: RegEx = RegEx.create_from_string("^\\d+[.)]\\s+")
		if number.search(words) != null:
			listed = true
		words = number.sub(words, "").strip_edges()
		if not listed and tag_at < 0:
			continue
		if words.is_empty():
			continue
		item["text"] = words
		if tag_at >= 0:
			var tag: String = raw.substr(tag_at + 8, raw.find("-->", tag_at) - tag_at - 8).strip_edges()
			var parts: PackedStringArray = tag.split("|")
			var head: PackedStringArray = parts[0].strip_edges().split(" ", false)
			item["tool"] = head[0] if not head.is_empty() else ""
			item["args"] = head.slice(1)
			for k: int in range(1, parts.size()):
				var kv: PackedStringArray = parts[k].strip_edges().split("=", true, 1)
				if kv.size() == 2:
					item["filters"][kv[0].strip_edges()] = kv[1].strip_edges()
		out.append(item)
	return out


static func run_key(item: Dictionary) -> String:
	return "%s %s" % [item["tool"], " ".join(item["args"] as PackedStringArray)]


## Runs every distinct check the brief names, each once, at most `seconds` each.
func run_all(seconds: int, scratch: String = "user://gv_brief") -> void:
	DirAccess.make_dir_recursive_absolute(ProjectSettings.globalize_path(scratch))
	var n: int = 0
	for item: Dictionary in items:
		var tool: String = str(item["tool"])
		if tool.is_empty() or tool == "exists" or runs.has(run_key(item)):
			continue
		n += 1
		runs[run_key(item)] = run_one(tool, item["args"] as PackedStringArray, "%s/run_%02d.md" % [scratch, n], seconds)


func run_one(tool: String, args: PackedStringArray, out_md: String, seconds: int) -> Dictionary:
	if not TOOLS.has(tool):
		return {"code": 2, "findings": [], "count": 0, "error": "no check called '%s' (one of: exists, %s)" % [tool, ", ".join(TOOLS.keys())]}
	var spec: Array = TOOLS[tool]
	var cmd: PackedStringArray = ["--headless", "--path", ProjectSettings.globalize_path("res://"), ADDON + str(spec[0]), "--"]
	if tool in ["perf", "replay", "monkey", "determinism", "bot"]:
		cmd = PackedStringArray(["--fixed-fps", "60"]) + cmd  # physics frames as fast as it can
	var exe: String = OS.get_executable_path()
	var rest: PackedStringArray = args.duplicate()
	# Engine-neutral checks are Python in core/ (this repo) or tools/core/ (an installed project).
	if str(spec[0]).begins_with("core:"):
		var script: String = ""
		for dir: String in ["res://core", "res://tools/core"]:
			if FileAccess.file_exists(dir.path_join(str(spec[0]).trim_prefix("core:"))):
				script = ProjectSettings.globalize_path(dir.path_join(str(spec[0]).trim_prefix("core:")))
		exe = "python3" if OS.get_name() != "Windows" else "python"
		if script.is_empty() or rest.is_empty():
			return {"code": 2, "findings": [], "count": 0, "error": "%s needs Python 3, core/%s and a config" % [tool, str(spec[0]).trim_prefix("core:")]}
		cmd = PackedStringArray(["-I", script, ProjectSettings.globalize_path("res://"), rest[0]])
		cmd.append_array(rest.slice(1))
		cmd.append_array(["--out", ProjectSettings.globalize_path(out_md)])
		rest = PackedStringArray()
	elif bool(spec[1]):
		if rest.is_empty():
			return {"code": 2, "findings": [], "count": 0, "error": "%s needs a config" % tool}
		cmd.append_array(["--config", rest[0]])
		rest = rest.slice(1)
	if not str(spec[0]).begins_with("core:"):
		cmd.append_array(rest)
		cmd.append_array(["--out", out_md])
	var json_path: String = out_md.get_basename() + ".json"
	if FileAccess.file_exists(json_path):
		DirAccess.remove_absolute(ProjectSettings.globalize_path(json_path))
	var pid: int = OS.create_process(exe, cmd)
	if pid <= 0:
		return {"code": 2, "findings": [], "count": 0, "error": "could not start %s" % exe}
	var started: int = Time.get_ticks_msec()
	while OS.is_process_running(pid):
		if Time.get_ticks_msec() - started > seconds * 1000:
			OS.kill(pid)
			return {"code": 2, "findings": [], "count": 0, "error": "%s ran past %d s and was stopped" % [tool, seconds]}
		OS.delay_msec(100)
	var code: int = OS.get_process_exit_code(pid)
	var data: Variant = JSON.parse_string(FileAccess.get_file_as_string(json_path)) if FileAccess.file_exists(json_path) else null
	var findings: Array = []
	_collect(data, findings)
	if data == null:
		# Older checks (the test runner, load) write no report: their exit code is the answer.
		return {"code": code, "findings": [], "count": 1 if code != 2 else 0, "report": "its console output",
			"error": "" if code != 2 else "%s could not run or found nothing (exit 2)" % tool}
	var count: int = int((data as Dictionary).get("count", 1)) if data is Dictionary else 0
	return {"code": code, "findings": findings, "count": count, "report": ProjectSettings.globalize_path(out_md), "error": ""}


## Findings anywhere in a tool's json (newer tools: "findings"; the level audit: per area).
static func _collect(data: Variant, out: Array) -> void:
	if data is Dictionary:
		for k: Variant in data:
			if str(k) == "findings" and data[k] is Array:
				for f: Variant in data[k] as Array:
					if f is Dictionary:
						out.append(f)
			else:
				_collect(data[k], out)
	elif data is Array:
		for v: Variant in data as Array:
			_collect(v, out)


## Grades every item from the runs. Adds "grade" and "why" to each.
func grade() -> void:
	for item: Dictionary in items:
		var tool: String = str(item["tool"])
		if tool.is_empty():
			item["grade"] = "unchecked"
			item["why"] = "no gv tag"
		elif tool == "exists":
			_grade_exists(item)
		else:
			grade_item(item, runs.get(run_key(item), {"code": 2, "findings": [], "count": 0, "error": "not run"}) as Dictionary)


static func grade_item(item: Dictionary, run: Dictionary) -> void:
	var filters: Dictionary = item["filters"]
	if int(run.get("code", 2)) == 2 or int(run.get("count", 0)) == 0 or not str(run.get("error", "")).is_empty():
		item["grade"] = "missing"
		item["why"] = str(run.get("error", "")) if not str(run.get("error", "")).is_empty() else "%s looked at nothing (exit %d)" % [item["tool"], run.get("code", 2)]
		return
	var levels: PackedStringArray = ["fail"] if str(filters.get("level", "fail")) == "fail" else ["fail", "warn"]
	var hits: PackedStringArray = []
	for f: Variant in run["findings"] as Array:
		var d: Dictionary = f as Dictionary
		if not levels.has(str(d.get("level", ""))):
			continue
		if filters.has("check") and not str(d.get("check", "")).match(str(filters["check"])):
			continue
		if filters.has("text") and not str(d.get("text", "")).containsn(str(filters["text"])):
			continue
		if filters.has("node") and not str(d.get("node", "")).containsn(str(filters["node"])):
			continue
		hits.append("%s: %s" % [d.get("check", ""), d.get("text", "")])
	if hits.is_empty() and int(run.get("code", 0)) == 1 and filters.is_empty() and (run["findings"] as Array).is_empty():
		hits.append("%s failed (exit 1) without findings; see %s" % [item["tool"], run.get("report", "its output")])
	item["grade"] = "broken" if not hits.is_empty() else "built"
	item["why"] = ("; ".join(hits.slice(0, 2)) + (" (+%d more)" % (hits.size() - 2) if hits.size() > 2 else "")) if not hits.is_empty() else \
		"%s passed for this line (%d finding(s) elsewhere)" % [item["tool"], (run["findings"] as Array).size()]


static func _grade_exists(item: Dictionary) -> void:
	var target: String = " ".join(item["args"] as PackedStringArray)
	var file: String = target.get_slice("::", 0)
	var node_path: String = target.get_slice("::", 1) if target.contains("::") else ""
	if not ResourceLoader.exists(file) and not FileAccess.file_exists(file):
		item["grade"] = "missing"
		item["why"] = "no file %s" % file
		return
	if node_path.is_empty():
		item["grade"] = "built"
		item["why"] = "%s exists" % file
		return
	var scene := load(file) as PackedScene
	var root: Node = scene.instantiate() if scene != null else null
	var found: bool = root != null and root.get_node_or_null(node_path) != null
	if root != null:
		root.free()
	item["grade"] = "built" if found else "missing"
	item["why"] = ("%s has %s" if found else "%s has no node %s") % [file, node_path]
