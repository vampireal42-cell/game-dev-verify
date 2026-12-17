extends Node
## One player in a co-op smoke run: the host or a client, started by the orchestrator (coop_smoke.tscn)
## as its own headless Godot process. The host waits for every client, then drives the config's steps:
## each peer runs its action through the adapter, waits, and sends its state back; the host checks
## every peer's state against the step's expectations. Every peer writes a result JSON when it ends.
## User args: --role host|client --port P --clients N --index K --config res://... --dir <result folder>
## [--connect-port P2] (a client connects there instead, e.g. through a lag relay).
## Special step actions: "_gv_leave" (this client reports, then disconnects on purpose and ends).
## Each peer's state carries "net": {"sent_kbps", "recv_kbps", "rtt_ms"} for the step's window.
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
## Host: peers that said they are leaving on purpose, and labels that dropped without saying so.
var _leaving_ids: Dictionary[int, bool] = {}
var _dropped: PackedStringArray = []
var _step_started: int = 0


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
		var code: Error = peer.create_server(port, clients + (config.get("joins", []) as Array).size())
		if code != OK:
			_end(false, "could not host on port %d: %s" % [port, error_string(code)])
			return
		multiplayer.multiplayer_peer = peer
		multiplayer.peer_disconnected.connect(_on_peer_left)
		GVReport.write_text(result_dir.path_join("host.ready"), str(port))
		_host_run.call_deferred()
	elif role == "client":
		var code: Error = peer.create_client(ADDRESS, int(GVConfig.arg(args, "--connect-port", str(port))))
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
		var step: Dictionary = (steps[i] as Dictionary).duplicate()
		var join_problem: String = await _late_joins(i + 1, limit)
		_reports[i] = {}
		var expected: PackedStringArray = active_labels()
		_run_step.rpc(i)
		_run_step(i)
		var step_limit: float = float(step.get("timeout", config.get("step_timeout", 15.0)))
		var waited: int = Time.get_ticks_msec()
		while (_reports[i] as Dictionary).size() < expected.size() and (Time.get_ticks_msec() - waited) < step_limit * 1000.0:
			await get_tree().process_frame
		# A client leaving on purpose this step: wait until it has really gone before the next step.
		for label: Variant in _reports[i] as Dictionary:
			var report: Dictionary = (_reports[i] as Dictionary)[label] as Dictionary
			if bool(report.get("leaving", false)):
				_leaving_ids[int(report.get("peer_id", 0))] = true
		var leave_wait: int = Time.get_ticks_msec()
		while _still_leaving() and (Time.get_ticks_msec() - leave_wait) < step_limit * 1000.0:
			await get_tree().process_frame
		var budget: Dictionary = config.get("bandwidth", {}) as Dictionary
		if budget.has("max_kbps") and not step.has("max_kbps"):
			step["max_kbps"] = budget["max_kbps"]
		var verdict: Dictionary = judge(step, _reports[i] as Dictionary, expected)
		if not join_problem.is_empty():
			(verdict["problems"] as PackedStringArray).append(join_problem)
		for label: String in _dropped:
			(verdict["problems"] as PackedStringArray).append("%s dropped without leaving" % label)
		_dropped.clear()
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
		if _leaving_ids.has(id):
			print("GVSMOKE %s (peer %d) left on purpose" % [_labels[id], id])
		else:
			print("GVSMOKE %s (peer %d) left early" % [_labels[id], id])
			_dropped.append(_labels[id])
		_labels.erase(id)


func _still_leaving() -> bool:
	for id: int in _leaving_ids:
		if _labels.has(id):
			return true
	return false


## "host" plus every connected client's label, sorted.
func active_labels() -> PackedStringArray:
	var out: PackedStringArray = ["host"]
	var others: PackedStringArray = []
	for id: int in _labels:
		others.append(_labels[id])
	others.sort()
	out.append_array(others)
	return out


## Before step `number` (1-based), asks the orchestrator for the clients the config joins then (it
## watches for join_<k>.go) and waits for each to say hello. Returns a problem, or "".
func _late_joins(number: int, limit: float) -> String:
	var waiting: PackedStringArray = []
	for item: Variant in config.get("joins", []) as Array:
		var join: Dictionary = item as Dictionary
		if int(join.get("before_step", 0)) == number:
			var label: String = "client%d" % int(join.get("client", 0))
			GVReport.write_text(result_dir.path_join("join_%d.go" % int(join.get("client", 0))), str(number))
			waiting.append(label)
	var started: int = Time.get_ticks_msec()
	while (Time.get_ticks_msec() - started) < limit * 1000.0:
		var missing: bool = false
		for label: String in waiting:
			if not active_labels().has(label):
				missing = true
		if not missing:
			return ""
		await get_tree().process_frame
	return "late joiner(s) %s didn't connect within %.0f s" % [", ".join(waiting), limit]


## A client says it is about to leave on purpose (so its disconnect isn't a failure).
@rpc("any_peer", "call_remote", "reliable")
func _leaving() -> void:
	if multiplayer.is_server():
		_leaving_ids[multiplayer.get_remote_sender_id()] = true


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


## Checks a step's expectations against every peer's state. Returns {"problems", "states", "net"}.
## Expectation: {"on": "host"|"clients"|"all"|"client2", "key": "a.b", "op": "==", "value": 2}.
## `peers` is the client count (labels host, client1..N) or the list of labels expected this step.
## A step's "max_kbps" fails any peer whose sent + received traffic in the step was over it.
static func judge(step: Dictionary, states: Dictionary, peers: Variant) -> Dictionary:
	var problems: PackedStringArray = []
	var labels: PackedStringArray = []
	if peers is PackedStringArray:
		labels = peers
	else:
		labels.append("host")
		for k: int in int(peers):
			labels.append("client%d" % (k + 1))
	var net: Dictionary = {}
	for label: String in labels:
		if not states.has(label):
			problems.append("%s never finished the step" % label)
		elif int((states[label] as Dictionary).get("engine_errors", 0)) > 0:
			problems.append("%s had %d engine error(s)" % [label, int((states[label] as Dictionary)["engine_errors"])])
		if states.has(label) and (states[label] as Dictionary).has("net"):
			var n: Dictionary = (states[label] as Dictionary)["net"] as Dictionary
			var kbps: float = float(n.get("sent_kbps", 0.0)) + float(n.get("recv_kbps", 0.0))
			net[label] = snappedf(kbps, 0.1)
			if step.has("max_kbps") and kbps > float(step["max_kbps"]):
				problems.append("%s used %.1f kbps in the step (budget %s)" % [label, kbps, step["max_kbps"]])
	for item: Variant in step.get("expect", []) as Array:
		var want: Dictionary = item as Dictionary
		var on: String = str(want.get("on", "all"))
		for label: String in labels:
			if not states.has(label) or not (on == "all" or on == label or (on == "clients" and label != "host")):
				continue
			var actual: Variant = dig(states[label] as Dictionary, str(want.get("key", "")))
			if not compare(actual, str(want.get("op", "==")), want.get("value")):
				problems.append("%s: %s is %s, wanted %s %s" % [label, want.get("key", ""), actual, want.get("op", "=="), want.get("value")])
	# Desync: every client's copy of the state must match the host's.
	for item: Variant in step.get("same", []) as Array:
		var same: Dictionary = item as Dictionary if item is Dictionary else {"key": str(item)}
		var key: String = str(same.get("key", ""))
		if not states.has("host"):
			continue
		var truth: Variant = dig(states["host"] as Dictionary, key)
		if truth == null:
			problems.append("host doesn't report '%s', so sync can't be compared (add it to smoke_state())" % key)
			continue
		for label: String in labels:
			if label == "host" or not states.has(label):
				continue
			var where: String = differs(truth, dig(states[label] as Dictionary, key), float(same.get("tolerance", 0.01)), key)
			if not where.is_empty():
				problems.append("%s is out of sync with the host: %s" % [label, where])
	return {"problems": problems, "states": states, "net": net}


## "" if a and b match (numbers within `tol`, through nested dictionaries and arrays), else where and how
## they first differ.
static func differs(a: Variant, b: Variant, tol: float, path: String) -> String:
	if a is Dictionary and b is Dictionary:
		for k: Variant in a as Dictionary:
			if not (b as Dictionary).has(k):
				return "%s.%s is missing (host: %s)" % [path, k, (a as Dictionary)[k]]
			var d: String = differs((a as Dictionary)[k], (b as Dictionary)[k], tol, "%s.%s" % [path, k])
			if not d.is_empty():
				return d
		for k: Variant in b as Dictionary:
			if not (a as Dictionary).has(k):
				return "%s.%s exists only here (%s)" % [path, k, (b as Dictionary)[k]]
		return ""
	if a is Array and b is Array:
		if (a as Array).size() != (b as Array).size():
			return "%s has %d item(s), the host %d" % [path, (b as Array).size(), (a as Array).size()]
		for i: int in (a as Array).size():
			var d: String = differs(a[i], b[i], tol, "%s[%d]" % [path, i])
			if not d.is_empty():
				return d
		return ""
	if typeof(a) in [TYPE_INT, TYPE_FLOAT] and typeof(b) in [TYPE_INT, TYPE_FLOAT]:
		return "" if absf(float(a) - float(b)) <= tol else "%s is %s, the host %s" % [path, b, a]
	return "" if a == b else "%s is %s, the host %s" % [path, b, a]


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
	var enet := multiplayer.multiplayer_peer as ENetMultiplayerPeer
	if enet != null and enet.host != null:
		enet.host.pop_statistic(ENetConnection.HOST_TOTAL_SENT_DATA)
		enet.host.pop_statistic(ENetConnection.HOST_TOTAL_RECEIVED_DATA)
	_step_started = Time.get_ticks_usec()
	if not action.is_empty() and not action.begins_with("_gv_"):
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
	state["net"] = _net_stats()
	if action == "_gv_leave":
		state["leaving"] = true  # in the report itself, so the host knows before it moves on
	_steps_run += 1
	if multiplayer.is_server():
		(_reports[step] as Dictionary)["host"] = state
	else:
		_step_done.rpc_id(1, step, state)
		if action == "_gv_leave":
			await adapter.smoke_leave()
			_leaving.rpc_id(1)
			# Let packets already on their way (through a lag relay: up to a round trip) arrive first.
			var lag: Dictionary = config.get("network", {}) as Dictionary
			await get_tree().create_timer(0.3 + (float(lag.get("latency_ms", 0.0)) + float(lag.get("jitter_ms", 0.0))) / 500.0).timeout
			_end(true, "left on purpose", {}, false)
			multiplayer.multiplayer_peer.close()
			await get_tree().process_frame
			get_tree().quit(0 if _ok else 1)


## Traffic since the step started (kilobits per second each way) and, on a client, the round trip to
## the host in ms.
func _net_stats() -> Dictionary:
	var enet := multiplayer.multiplayer_peer as ENetMultiplayerPeer
	if enet == null or enet.host == null:
		return {}
	var seconds: float = maxf((Time.get_ticks_usec() - _step_started) / 1000000.0, 0.001)
	var out: Dictionary = {
		"sent_kbps": snappedf(enet.host.pop_statistic(ENetConnection.HOST_TOTAL_SENT_DATA) * 8.0 / 1000.0 / seconds, 0.01),
		"recv_kbps": snappedf(enet.host.pop_statistic(ENetConnection.HOST_TOTAL_RECEIVED_DATA) * 8.0 / 1000.0 / seconds, 0.01)}
	if role == "client" and enet.get_peer(1) != null:
		out["rtt_ms"] = enet.get_peer(1).get_statistic(ENetPacketPeer.PEER_ROUND_TRIP_TIME)
	return out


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

