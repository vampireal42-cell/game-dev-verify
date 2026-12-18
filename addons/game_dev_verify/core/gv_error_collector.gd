class_name GVErrorCollector
extends Logger
## Collects every engine error (script, shader, engine) reported while it is installed.
## Warnings are ignored, and so are errors raised inside the headless renderer's stand-in
## (servers/rendering/dummy/): it has no real materials or meshes, so a scene that asks it for one
## (an instance shader parameter, say) errors there and nowhere in the game. Use: var c := GVErrorCollector.new(); OS.add_logger(c); ...; OS.remove_logger(c).

var errors: PackedStringArray = []
var _mutex: Mutex = Mutex.new()


func _log_error(_function: String, file: String, line: int, code: String, rationale: String,
		_editor_notify: bool, error_type: int, _script_backtraces: Array[ScriptBacktrace]) -> void:
	if error_type == ERROR_TYPE_WARNING or file.begins_with("servers/rendering/dummy/"):
		return
	var message: String = rationale if not rationale.is_empty() else code
	_mutex.lock()
	errors.append("%s:%d  %s" % [file, line, message])
	_mutex.unlock()


func _log_message(_message: String, _error: bool) -> void:
	pass


## Takes the errors collected so far and starts again.
func take() -> PackedStringArray:
	_mutex.lock()
	var out: PackedStringArray = errors.duplicate()
	errors.clear()
	_mutex.unlock()
	return out
