extends Node
## The build probe, an autoload `gv install` adds (GVBuildProbe). In a game started any other way it removes
## itself at once: a shipped game pays nothing for it. game-dev-verify's `build` check starts the exported game
## with `-- --gv-probe OUT.json [--gv-seconds N] [--gv-warmup N] [--gv-inputs] [--gv-scene res://...]`: the game
## starts as a player's would (or opens --gv-scene), and the probe notes when the first frames came, records the
## real time of every frame for N seconds after the warmup, pressing random controls with --gv-inputs, writes
## what it saw to OUT and quits. Memory, crashes and errors are measured from outside, by the check.

var _out: String = ""
var _seconds: float = 20.0
var _warmup: float = 3.0
var _inputs: bool = false
var _rng := RandomNumberGenerator.new()
var _frames: PackedFloat32Array = PackedFloat32Array()
var _started_us: int = 0
var _last_us: int = 0
var _measuring: bool = false
var _pressed: Dictionary[StringName, float] = {}
var _next_press: float = 0.0
var _clock: float = 0.0
var _info: Dictionary = {}
var _presses: int = 0


func _ready() -> void:
	var args: PackedStringArray = OS.get_cmdline_user_args()
	_out = _arg(args, "--gv-probe", "")
	if _out == "":
		queue_free()
		return
	process_mode = Node.PROCESS_MODE_ALWAYS
	# What a frame costs, not what the screen's refresh rate allows: no vsync, no frame cap while measuring.
	DisplayServer.window_set_vsync_mode(DisplayServer.VSYNC_DISABLED)
	Engine.max_fps = 0
	_seconds = float(_arg(args, "--gv-seconds", "20"))
	_warmup = float(_arg(args, "--gv-warmup", "3"))
	_inputs = args.has("--gv-inputs")
	_rng.seed = int(_arg(args, "--gv-seed", "1"))
	var scene_path: String = _arg(args, "--gv-scene", "")
	_info = {"engine": "godot", "scene": scene_path if scene_path != "" else str(ProjectSettings.get_setting("application/run/main_scene", "")),
		"seconds": _seconds, "warmup": _warmup, "inputs": _inputs, "autoloads_ms": Time.get_ticks_msec()}
	if scene_path != "":
		get_tree().change_scene_to_file.call_deferred(scene_path)
		await get_tree().process_frame
	await get_tree().process_frame
	await get_tree().process_frame
	if get_tree().current_scene == null:
		_info["error"] = "no scene opened (%s)" % _info["scene"]
		_write()
		get_tree().quit(2)
		return
	_info["first_frame_ms"] = Time.get_ticks_msec()  # since the engine started: main scene loaded, ready, two frames
	var mark := FileAccess.open(_out + ".first", FileAccess.WRITE)  # the check times startup by this file
	if mark != null:
		mark.close()
	_started_us = Time.get_ticks_usec()
	_last_us = _started_us


func _process(_delta: float) -> void:
	if _started_us == 0:
		return
	var now: int = Time.get_ticks_usec()
	var frame_ms: float = (now - _last_us) / 1000.0
	_last_us = now
	_clock = (now - _started_us) / 1000000.0
	if _inputs:
		_press_randomly()
	if _clock < _warmup:
		return
	if not _measuring:
		_measuring = true
		return  # the first measured frame starts here
	_frames.append(frame_ms)
	if _clock >= _warmup + _seconds:
		_started_us = 0
		for action: StringName in _pressed.keys():
			Input.action_release(action)
		_info["frames_ms"] = Array(_frames)
		_info["presses"] = _presses
		_write()
		get_tree().quit(0)


func _press_randomly() -> void:
	for action: StringName in _pressed.keys():
		if _clock >= _pressed[action]:
			Input.action_release(action)
			_pressed.erase(action)
	if _clock < _next_press:
		return
	_next_press = _clock + _rng.randf_range(0.1, 0.4)
	var actions: Array[StringName] = []
	for action: StringName in InputMap.get_actions():
		if not str(action).begins_with("ui_"):
			actions.append(action)
	if actions.is_empty():
		return
	var pick: StringName = actions[_rng.randi_range(0, actions.size() - 1)]
	Input.action_press(pick)
	_presses += 1
	_pressed[pick] = _clock + _rng.randf_range(0.05, 0.6)


func _write() -> void:
	var f := FileAccess.open(_out, FileAccess.WRITE)
	if f == null:
		push_error("gv build probe: can't write %s" % _out)
		return
	f.store_string(JSON.stringify(_info))
	f.close()


func _arg(args: PackedStringArray, name: String, fallback: String) -> String:
	var at: int = args.find(name)
	return args[at + 1] if at >= 0 and at + 1 < args.size() else fallback
