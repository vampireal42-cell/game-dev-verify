extends Node
## One player in a co-op smoke run: the host or a client, started by the orchestrator (coop_smoke.tscn)
## as its own headless Godot process. The host waits for every client, then drives the config's steps:
## each peer runs its action through the adapter, waits, and sends its state back; the host checks
## every peer's state against the step's expectations. Every peer writes a result JSON when it ends.
## User args: --role host|client --port P --clients N --index K --config res://... --dir <result folder>
## Not meant to be run by hand; use coop_smoke.tscn or bin/gv.sh coop.

const ADDRESS: String = "127.0.0.1"
## After the last step clients get this long to quit before the host ends anyway.
const FINISH_WAIT: float = 3.0

var role: String = ""
var index: int = 0
var clients: int = 1
var config: Dictionary = {}
var result_dir: String = ""
var adapter: GVSmokeAdapter
var collector := GVErrorCollector.new()
var engine_errors: PackedStringArray = []
## Host: step index -> {peer label: state}.
var _reports: Dictionary[int, Dictionary] = {}
## Host: peer id -> client label ("client1"...).
var _labels: Dictionary[int, String] = {}
var _finished: bool = false
var _steps_run: int = 0
var _hello_sent: bool = false
var _ended: bool = false
var _ok: bool = false
## Host: clients that wrote their result after the last step.
var _done_clients: Dictionary[int, bool] = {}


func _ready() -> void:
	OS.add_logger(collector)
	var args: PackedStringArray = OS.get_cmdline_user_args()
	role = GVConfig.arg(args, "--role")
	index = int(GVConfig.arg(args, "--index", "0"))
	clients = int(GVConfig.arg(args, "--clients", "1"))
	result_dir = GVConfig.arg(args, "--dir", "user://gv_smoke")
	var errors: PackedStringArray = []
	config = GVConfig.load_json(GVConfig.arg(args, "--config"), errors)
	if not errors.is_empty():
		_end(false, "; ".join(errors))
		return
	var adapter_path: String = str(config.get("adapter", ""))
	var script := load(adapter_path) as GDScript if ResourceLoader.exists(adapter_path) else null
	var made: Object = script.new() if script != null else null
	adapter = made as GVSmokeAdapter
	if adapter == null:
		_end(false, "adapter '%s' not found or does not extend GVSmokeAdapter" % adapter_path)
		return
	adapter.name = "Adapter"
	adapter.role = role
	adapter.index = index
	add_child(adapter)
	var port: int = int(GVConfig.arg(args, "--port", "0"))
	var peer := ENetMultiplayerPeer.new()
	if role == "host":
		var code: Error = peer.create_server(port, clients)
		if code != OK:
			_end(false, "could not host on port %d: %s" % [port, error_string(code)])
			return
		multiplayer.multiplayer_peer = peer
		multiplayer.peer_disconnected.connect(_on_peer_left)
		GVReport.write_text(result_dir.path_join("host.ready"), str(port))
		_host_run.call_deferred()
	elif role == "client":
		var code: Error = peer.create_client(ADDRESS, port)
		if code != OK:
			_end(false, "could not start a client for port %d: %s" % [port, error_string(code)])
			return
		multiplayer.multiplayer_peer = peer
		multiplayer.connection_failed.connect(func() -> void: _end(false, "could not connect to the host"))
		multiplayer.server_disconnected.connect(func() -> void:
			if _ended:
				get_tree().quit(0 if _ok else 1)  # the host closed after our result: the normal end
			else:
				_end(false, "the host went away"))
		get_tree().create_timer(float(config.get("connect_timeout", 15.0))).timeout.connect(func() -> void:
			if multiplayer.multiplayer_peer.get_connection_status() != MultiplayerPeer.CONNECTION_CONNECTED:
				_end(false, "not connected after %.0f s" % float(config.get("connect_timeout", 15.0))))
	else:
		_end(false, "--role must be host or client")


# ------------------------------------------------------------------ host

func _host_run() -> void:
	var limit: float = float(config.get("connect_timeout", 15.0))
	var started: int = Time.get_ticks_msec()
	while _labels.size() < clients and (Time.get_ticks_msec() - started) < limit * 1000.0:
		await get_tree().process_frame
	if _labels.size() < clients:
		_end(false, "only %d of %d clients said hello within %.0f s" % [_labels.size(), clients, limit])
		return
	var steps: Array = config.get("steps", []) as Array
	var verdicts: Array[Dictionary] = []
	var ok: bool = true
	for i: int in steps.size():
		var step: Dictionary = steps[i] as Dictionary
		_reports[i] = {}
		_run_step.rpc(i)
		_run_step(i)
		var step_limit: float = float(step.get("timeout", config.get("step_timeout", 15.0)))
		var waited: int = Time.get_ticks_msec()
		while (_reports[i] as Dictionary).size() < clients + 1 and (Time.get_ticks_msec() - waited) < step_limit * 1000.0:
			await get_tree().process_frame
		var verdict: Dictionary = judge(step, _reports[i] as Dictionary, clients)
		verdict["name"] = str(step.get("name", "step %d" % (i + 1)))
		verdicts.append(verdict)
		var problems: PackedStringArray = verdict["problems"]
		print("GVSMOKE step %s: %s" % [verdict["name"], "ok" if problems.is_empty() else "; ".join(problems)])
		if not problems.is_empty():
			ok = false
			break
	_finished = true
	# Clients write their results and say so; then the host closes the connection itself. Clients
	# leaving on their own at the same moment makes the host's relay send to closed peers.
	_finish.rpc()
	var waited_end: int = Time.get_ticks_msec()
	while _done_clients.size() < _labels.size() and (Time.get_ticks_msec() - waited_end) < FINISH_WAIT * 1000.0:
		await get_tree().process_frame
	multiplayer.multiplayer_peer.close()
	await get_tree().process_frame
	_end(ok, "" if ok else "a step failed", {"steps": verdicts})


func _on_peer_left(id: int) -> void:
	if not _finished and _labels.has(id):
		print("GVSMOKE %s (peer %d) left early" % [_labels[id], id])


## A client says which one it is, once connected.
@rpc("any_peer", "call_remote", "reliable")
func _hello(client_index: int) -> void:
	if multiplayer.is_server():
		_labels[multiplayer.get_remote_sender_id()] = "client%d" % client_index


@rpc("any_peer", "call_remote", "reliable")
func _step_done(step: int, state: Dictionary) -> void:
	if not multiplayer.is_server():
		return
	var sender: int = multiplayer.get_remote_sender_id()
	if _labels.has(sender) and _reports.has(step):
		(_reports[step] as Dictionary)[_labels[sender]] = state


## Checks a step's expectations against every peer's state. Returns {"problems", "states"}.
## Expectation: {"on": "host"|"clients"|"all"|"client2", "key": "a.b", "op": "==", "value": 2}.
static func judge(step: Dictionary, states: Dictionary, client_count: int) -> Dictionary:
	var problems: PackedStringArray = []
	var labels: PackedStringArray = ["host"]
	for k: int in client_count:
		labels.append("client%d" % (k + 1))
	for label: String in labels:
		if not states.has(label):
			problems.append("%s never finished the step" % label)
		elif int((states[label] as Dictionary).get("engine_errors", 0)) > 0:
			problems.append("%s had %d engine error(s)" % [label, int((states[label] as Dictionary)["engine_errors"])])
	for item: Variant in step.get("expect", []) as Array:
		var want: Dictionary = item as Dictionary
		var on: String = str(want.get("on", "all"))
		for label: String in labels:
			if not states.has(label) or not (on == "all" or on == label or (on == "clients" and label != "host")):
				continue
			var actual: Variant = dig(states[label] as Dictionary, str(want.get("key", "")))
			if not compare(actual, str(want.get("op", "==")), want.get("value")):
				problems.append("%s: %s is %s, wanted %s %s" % [label, want.get("key", ""), actual, want.get("op", "=="), want.get("value")])
	return {"problems": problems, "states": states}


## A value from nested dictionaries by a dotted key ("players.count"). null if missing.
static func dig(data: Dictionary, key: String) -> Variant:
	var current: Variant = data
	for part: String in key.split(".", false):
		if not current is Dictionary or not (current as Dictionary).has(part):
			return null
		current = (current as Dictionary)[part]
	return current


static func compare(actual: Variant, op: String, wanted: Variant) -> bool:
	if actual == null:
		return op == "missing"
	var numbers: bool = typeof(actual) in [TYPE_INT, TYPE_FLOAT] and typeof(wanted) in [TYPE_INT, TYPE_FLOAT]
	match op:
		"==":
			return float(actual) == float(wanted) if numbers else actual == wanted
		"!=":
			return float(actual) != float(wanted) if numbers else actual != wanted
		">":
			return numbers and float(actual) > float(wanted)
		">=":
			return numbers and float(actual) >= float(wanted)
		"<":
			return numbers and float(actual) < float(wanted)
		"<=":
			return numbers and float(actual) <= float(wanted)
		"has":
			return (actual is Array and (actual as Array).has(wanted)) or (actual is Dictionary and (actual as Dictionary).has(wanted))
	return false


# ------------------------------------------------------------------ every peer

func _process(_delta: float) -> void:
	# A client says hello once, as soon as it is connected (connected_to_server can race the RPC setup).
	if role == "client" and not _hello_sent and multiplayer.multiplayer_peer != null \
			and multiplayer.multiplayer_peer.get_connection_status() == MultiplayerPeer.CONNECTION_CONNECTED:
		_hello_sent = true
		_hello.rpc_id(1, index)



@rpc("authority", "call_remote", "reliable")
func _run_step(step: int) -> void:
	var steps: Array = config.get("steps", []) as Array
	if step < 0 or step >= steps.size():
		return
	var spec: Dictionary = steps[step] as Dictionary
	var action: String = _action_for(spec.get("do", {}) as Dictionary)
	if not action.is_empty():
		await adapter.smoke_step(action, spec.get("args", {}) as Dictionary)
	var settle: float = float(spec.get("wait", 0.0))
	if settle > 0.0:
		await get_tree().create_timer(settle).timeout
	var state: Dictionary = adapter.smoke_state()
	var fresh: PackedStringArray = collector.take()
	engine_errors.append_array(fresh)
	state["engine_errors"] = fresh.size()
	state["peer_id"] = multiplayer.get_unique_id()
	state["peers"] = multiplayer.get_peers().size()
	_steps_run += 1
	if multiplayer.is_server():
		(_reports[step] as Dictionary)["host"] = state
	else:
		_step_done.rpc_id(1, step, state)


## This peer's action for a step's "do": the most specific key wins (client2, then clients/host, then all).
func _action_for(todo: Dictionary) -> String:
	var mine: String = "host" if role == "host" else "client%d" % index
	for key: String in [mine, "clients" if role == "client" else "host", "all"]:
		if todo.has(key):
			return str(todo[key])
	return ""


@rpc("authority", "call_remote", "reliable")
func _finish() -> void:
	_finished = true
	_end(true, "", {}, false)
	_finish_done.rpc_id(1)
	# The host closes the connection next; quit anyway if it doesn't.
	get_tree().create_timer(FINISH_WAIT).timeout.connect(func() -> void: get_tree().quit(0 if _ok else 1))


@rpc("any_peer", "call_remote", "reliable")
func _finish_done() -> void:
	if multiplayer.is_server():
		_done_clients[multiplayer.get_remote_sender_id()] = true


## Writes this peer's result and quits (0 = ok), unless `quit` is false.
func _end(ok: bool, reason: String, extra: Dictionary = {}, quit: bool = true) -> void:
	if _ended:
		return
	_ended = true
	engine_errors.append_array(collector.take())
	OS.remove_logger(collector)
	var label: String = "host" if role == "host" else "client%d" % index
	var result: Dictionary = {"role": role, "label": label, "ok": ok and engine_errors.is_empty(), "reason": reason,
		"steps_run": _steps_run, "engine_errors": engine_errors}
	if ok and not engine_errors.is_empty():
		result["reason"] = "%d engine error(s)" % engine_errors.size()
	result.merge(extra)
	GVReport.write_json(result_dir.path_join(label + ".json"), result)
	print("GVSMOKE %s %s %s" % [label, "ok" if result["ok"] else "FAILED", result["reason"]])
	_ok = bool(result["ok"])
	if quit:
		get_tree().quit(0 if _ok else 1)

