@tool
class_name GVDock
extends VBoxContainer
## The editor dock's contents (no editor API here, so it can be tested anywhere): pick a check and a
## config, run it, watch its output, and list its findings. Runs through the gv command (tools/gv.py)
## when the project has it and Python is installed, so known findings, trend lines, config typo warnings
## and "again" work here too; otherwise it runs the check's scene directly. Load any report .json to
## list its findings too.

signal select_requested(node_path: String)

const ADDON: String = "res://addons/game_dev_verify/"
## Check name -> [scene, config: 0 none, 1 needed, 2 optional]. Scenes are for running without gv.py.
const CHECKS: Dictionary = {
	"load": ["load_check/load_all.tscn", 0], "test": ["load_check/run_tests.tscn", 0],
	"map": ["health/map.tscn", 0], "health": ["health/health.tscn", 2], "rpc": ["net/rpc_audit.tscn", 2],
	"input": ["input/input_check.tscn", 2], "export": ["export/export_check.tscn", 2], "measure": ["measure/measure.tscn", 0],
	"pieces": ["piece_check/piece_check.tscn", 1], "level": ["level_audit/level_audit.tscn", 1],
	"level2d": ["level2d/level_audit_2d.tscn", 1], "tiles": ["tileset/tileset_check.tscn", 1],
	"physics": ["physics/physics_check.tscn", 1], "anim": ["anim/anim_check.tscn", 1], "fit": ["anim/grip_fit.tscn", 1],
	"anim2d": ["anim2d/anim_check_2d.tscn", 1], "ui": ["ui/ui_check.tscn", 1], "a11y": ["", 1], "l10n": ["", 2],
	"startup": ["startup/startup_check.tscn", 2], "handheld": ["handheld/handheld_check.tscn", 2],
	"audio": ["audio/audio_audit.tscn", 1], "assets": ["assets/asset_audit.tscn", 1], "data": ["health/data_check.tscn", 1],
	"save": ["saveload/save_check.tscn", 1], "replay": ["replay/replay.tscn", 1], "monkey": ["play/monkey.tscn", 1],
	"determinism": ["play/determinism.tscn", 1], "bot": ["play/bot.tscn", 1], "shots": ["shots/shots.tscn", 1],
	"perf": ["perf/perf_probe.tscn", 1], "coop": ["coop_smoke/coop_smoke.tscn", 1], "soak": ["soak/soak_probe.tscn", 1],
}
## Report names that differ from the command.
const REPORTS: Dictionary = {"level": "level_audit", "pieces": "piece_check", "coop": "coop_smoke"}

var findings: Array[Dictionary] = []
var _check: OptionButton
var _config: LineEdit
var _run: Button
var _only_new: CheckBox
var _gv: PackedStringArray = []  # [python, path to gv.py], or empty
var _status: Label
var _list: ItemList
var _log: TextEdit
var _pipe: Dictionary = {}
var _report: String = ""


func _init() -> void:
	var row := HBoxContainer.new()
	add_child(row)
	_check = OptionButton.new()
	for key: String in CHECKS:
		_check.add_item(key)
	row.add_child(_check)
	_config = LineEdit.new()
	_config.placeholder_text = "res://verify/<check>.json"
	_config.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	row.add_child(_config)
	_run = Button.new()
	_run.text = "Run"
	_run.pressed.connect(run_selected)
	row.add_child(_run)
	var tools_row := HBoxContainer.new()
	add_child(tools_row)
	_only_new = CheckBox.new()
	_only_new.text = "Only new"
	_only_new.tooltip_text = "Findings accepted as known count as notes; only new problems fail (--new)"
	tools_row.add_child(_only_new)
	for b: Array in [["Again", "Run the last check again, as it ran", run_again],
			["Accept as known", "Save this check's current findings as known (verify/known/), so Only new fails only on new ones. Your call: it hides them.", accept_known],
			["Dashboard", "Build reports/gv/index.html and open it", open_dashboard]]:
		var btn := Button.new()
		btn.text = str(b[0])
		btn.tooltip_text = str(b[1])
		btn.pressed.connect(b[2] as Callable)
		tools_row.add_child(btn)
	var load_row := HBoxContainer.new()
	add_child(load_row)
	var open := Button.new()
	open.text = "Load report .json"
	open.pressed.connect(func() -> void: load_report(_config.text))
	load_row.add_child(open)
	_status = Label.new()
	_status.text = "Pick a check (configs live in verify/), then Run."
	_status.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	_status.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	load_row.add_child(_status)
	_list = ItemList.new()
	_list.size_flags_vertical = Control.SIZE_EXPAND_FILL
	_list.custom_minimum_size = Vector2(0, 220)
	_list.item_selected.connect(_on_pick)
	add_child(_list)
	_log = TextEdit.new()
	_log.editable = false
	_log.custom_minimum_size = Vector2(0, 140)
	add_child(_log)
	_gv = find_gv()
	if _gv.is_empty():
		status("Pick a check (configs live in verify/), then Run. (No tools/gv.py or Python 3: known findings, Again and Dashboard need them.)")


## [python, gv.py] when the project has the gv command and Python 3 runs; else empty.
static func find_gv() -> PackedStringArray:
	var script: String = ""
	for path: String in ["res://tools/gv.py", "res://bin/gv.py"]:
		if FileAccess.file_exists(path):
			script = ProjectSettings.globalize_path(path)
			break
	if script.is_empty():
		return PackedStringArray()
	for py: String in ["python3", "python", "py"]:
		var out: Array = []
		if OS.execute(py, ["-c", "import sys; print(sys.version_info >= (3, 8))"], out, true) == 0 and str(out).contains("True"):
			return PackedStringArray([py, script])
	return PackedStringArray()


## The gv arguments for a run of check `key` with `config` and the dock's switches.
static func gv_args(key: String, config: String, only_new: bool) -> PackedStringArray:
	var out: PackedStringArray = [key]
	if not config.strip_edges().is_empty() and int((CHECKS[key] as Array)[1]) > 0:
		out.append(config.strip_edges())
	if only_new:
		out.append("--new")
	return out


func _start(args: PackedStringArray, report_key: String, label: String) -> void:
	if not _pipe.is_empty():
		status("a check is already running")
		return
	_report = GVReport.default_out(str(REPORTS.get(report_key, report_key))) if not report_key.is_empty() else ""
	var full: PackedStringArray = ["-I", _gv[1], "--project", ProjectSettings.globalize_path("res://")]
	full.append_array(args)
	_pipe = OS.execute_with_pipe(_gv[0], full, false)
	_log.text = ""
	status("running %s..." % label)


func run_again() -> void:
	if _gv.is_empty():
		status("Again needs tools/gv.py and Python 3")
		return
	_start(PackedStringArray(["again"]), "", "the last check again")


func accept_known() -> void:
	if _gv.is_empty():
		status("Accept as known needs tools/gv.py and Python 3")
		return
	var key: String = _check.get_item_text(_check.selected)
	var args: PackedStringArray = gv_args(key, _config.text, false)
	args.append("--accept-known")
	_start(args, key, "%s, saving its findings as known" % key)


func open_dashboard() -> void:
	if _gv.is_empty():
		status("Dashboard needs tools/gv.py and Python 3")
		return
	var out: Array = []
	OS.execute(_gv[0], ["-I", _gv[1], "--project", ProjectSettings.globalize_path("res://"), "dashboard"], out, true)
	var page: String = ProjectSettings.globalize_path(GVReport.DIR + "/index.html")
	if FileAccess.file_exists(page):
		OS.shell_open(page)
		status("opened %s" % page)
	else:
		status("no dashboard yet: run a check first")


func status(text: String) -> void:
	_status.text = text


## Starts the chosen check as a headless Godot process; its output streams into the log.
func run_selected() -> void:
	if not _pipe.is_empty():
		status("a check is already running")
		return
	var key: String = _check.get_item_text(_check.selected)
	var spec: Array = CHECKS[key] as Array
	if int(spec[1]) == 1 and _config.text.strip_edges().is_empty():
		status("%s needs a config (e.g. res://verify/%s.json)" % [key, key])
		return
	if not _gv.is_empty():
		_start(gv_args(key, _config.text, _only_new.button_pressed), key, key)
		return
	if str(spec[0]).is_empty():
		status("%s runs through tools/gv.py, which needs Python 3" % key)
		return
	_report = GVReport.default_out(str(REPORTS.get(key, key)))
	var args: PackedStringArray = ["--headless", "--path", ProjectSettings.globalize_path("res://"), ADDON + str(spec[0]), "--"]
	if int(spec[1]) > 0 and not _config.text.strip_edges().is_empty():
		args.append_array(["--config", _config.text.strip_edges()])
	args.append_array(["--out", _report])
	_pipe = OS.execute_with_pipe(OS.get_executable_path(), args, false)
	_log.text = ""
	status("running %s..." % key)


func _process(_delta: float) -> void:
	if _pipe.is_empty():
		return
	var io := _pipe["stdio"] as FileAccess
	var chunk: PackedByteArray = io.get_buffer(65536)
	if not chunk.is_empty():
		_log.text += chunk.get_string_from_utf8()
		_log.scroll_vertical = _log.get_line_count()
	if not OS.is_process_running(int(_pipe["pid"])):
		_log.text += io.get_buffer(1 << 20).get_string_from_utf8()
		var code: int = OS.get_process_exit_code(int(_pipe["pid"]))
		_pipe = {}
		var json: String = _report.get_basename() + ".json" if not _report.is_empty() else ""
		var verdict: String = ["passed", "failed", "could not run / nothing checked"][clampi(code, 0, 2)]
		if not json.is_empty() and FileAccess.file_exists(json):
			load_report(json)
		status("%s (exit %d); %d finding(s)" % [verdict, code, findings.size()])


## Lists the findings of a report .json written by any game-dev-verify check. Returns how many.
func load_report(path: String) -> int:
	findings.clear()
	_list.clear()
	var data: Variant = JSON.parse_string(FileAccess.get_file_as_string(path)) if FileAccess.file_exists(path) else null
	if not data is Dictionary:
		status("no report at %s" % path)
		return 0
	var items: Array = (data as Dictionary).get("findings", []) as Array
	for item: Variant in items:
		var f: Dictionary = item as Dictionary
		findings.append(f)
		var idx: int = _list.add_item("[%s] %s: %s" % [f.get("level", ""), f.get("check", ""), f.get("text", "")])
		_list.set_item_custom_fg_color(idx, Color(1, 0.45, 0.4) if f.get("level") == "fail" else (Color(1, 0.8, 0.3) if f.get("level") == "warn" else Color(0.7, 0.8, 0.9)))
		_list.set_item_tooltip(idx, str(f.get("text", "")))
	return findings.size()


func _on_pick(index: int) -> void:
	pick(index)


## What clicking finding `index` does: select its node, or show its place.
func pick(index: int) -> void:
	var f: Dictionary = findings[index]
	if f.has("node"):
		select_requested.emit(str(f["node"]))
	elif f.has("at"):
		var at: Array = f["at"] as Array
		status("at x %s, y %s, z %s (world)" % [at[0], at[1], at[2]])
	else:
		status(str(f.get("text", "")))
