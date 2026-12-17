@tool
class_name GVDock
extends VBoxContainer
## The editor dock's contents (no editor API here, so it can be tested anywhere): pick a check and a
## config, run it as a headless Godot process, watch its output, and list its findings. Load any
## report .json to list its findings too.

signal select_requested(node_path: String)

const ADDON: String = "res://addons/godot_verify/"
## Check name -> [scene, needs a config].
const CHECKS: Dictionary = {
	"load": ["load_check/load_all.tscn", false], "test": ["load_check/run_tests.tscn", false],
	"map": ["health/map.tscn", false], "health": ["health/health.tscn", false], "rpc": ["net/rpc_audit.tscn", false],
	"pieces": ["piece_check/piece_check.tscn", true], "level": ["level_audit/level_audit.tscn", true],
	"anim": ["anim/anim_check.tscn", true], "fit": ["anim/grip_fit.tscn", true], "replay": ["replay/replay.tscn", true], "ui": ["ui/ui_check.tscn", true], "audio": ["audio/audio_audit.tscn", true],
	"assets": ["assets/asset_audit.tscn", true], "data": ["health/data_check.tscn", true], "perf": ["perf/perf_probe.tscn", true],
	"coop": ["coop_smoke/coop_smoke.tscn", true], "level2d": ["level2d/level_audit_2d.tscn", true],
	"tiles": ["tileset/tileset_check.tscn", true], "anim2d": ["anim2d/anim_check_2d.tscn", true],
}

var findings: Array[Dictionary] = []
var _check: OptionButton
var _config: LineEdit
var _run: Button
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


func status(text: String) -> void:
	_status.text = text


## Starts the chosen check as a headless Godot process; its output streams into the log.
func run_selected() -> void:
	if not _pipe.is_empty():
		status("a check is already running")
		return
	var key: String = _check.get_item_text(_check.selected)
	var spec: Array = CHECKS[key] as Array
	if bool(spec[1]) and _config.text.strip_edges().is_empty():
		status("%s needs a config (e.g. res://verify/%s.json)" % [key, key])
		return
	_report = GVReport.default_out(key)
	var args: PackedStringArray = ["--headless", "--path", ProjectSettings.globalize_path("res://"), ADDON + str(spec[0]), "--"]
	if bool(spec[1]):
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
		var json: String = _report.get_basename() + ".json"
		var verdict: String = ["passed", "failed", "could not run / nothing checked"][clampi(code, 0, 2)]
		if FileAccess.file_exists(json):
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
