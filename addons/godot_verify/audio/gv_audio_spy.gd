class_name GVAudioSpy
extends Node
## Records every sound that starts anywhere in the scene tree: add it once (for example in a scenario)
## and ask afterwards whether the expected sounds played. A start is a player going from silent to
## playing, or its playback position jumping back (a restart).
##   var spy := GVAudioSpy.new(); add_child(spy) ... spy.starts("*door*", since)

## Every start seen: {"t": seconds since the spy was added, "node": path, "stream": resource path}.
var log_entries: Array[Dictionary] = []

var _state: Dictionary = {}
var _started: int = 0


func _ready() -> void:
	_started = Time.get_ticks_msec()
	process_priority = 1000  # after the game's own _process, so play() calls this frame are seen


func now() -> float:
	return (Time.get_ticks_msec() - _started) / 1000.0


func _process(_delta: float) -> void:
	var players: Array[Node] = []
	for type: String in ["AudioStreamPlayer", "AudioStreamPlayer2D", "AudioStreamPlayer3D"]:
		players.append_array(get_tree().root.find_children("*", type, true, false))
	for node: Node in players:
		var playing: bool = bool(node.get("playing"))
		var pos: float = float(node.call("get_playback_position")) if playing else 0.0
		var id: int = node.get_instance_id()
		var before: Dictionary = _state.get(id, {"playing": false, "pos": 0.0}) as Dictionary
		if playing and (not bool(before["playing"]) or pos + 0.05 < float(before["pos"])):
			var stream := node.get("stream") as AudioStream
			log_entries.append({"t": now(), "node": str(node.get_path()), "stream": stream.resource_path if stream != null else ""})
		_state[id] = {"playing": playing, "pos": pos}


## Starts since `since` whose stream path or node path matches the glob.
func starts(glob: String, since: float = 0.0) -> Array[Dictionary]:
	var out: Array[Dictionary] = []
	for e: Dictionary in log_entries:
		if float(e["t"]) >= since and (str(e["stream"]).match(glob) or str(e["node"]).match(glob)):
			out.append(e)
	return out


## File names of the streams started since `since`, in order.
func started_names(since: float = 0.0) -> PackedStringArray:
	var out: PackedStringArray = []
	for e: Dictionary in log_entries:
		if float(e["t"]) >= since:
			out.append(str(e["stream"]).get_file() if not str(e["stream"]).is_empty() else str(e["node"]).get_file())
	return out
