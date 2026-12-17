class_name GVCoopSmoke
extends RefCounted
## Starts a host and N clients as separate headless Godot processes on this machine (real ENet on
## 127.0.0.1), waits for them under a time limit, stops any left running, and gathers each peer's
## result. The peers run coop_peer.tscn with the config's adapter (see GVSmokeAdapter).
##
## Config (JSON object):
##   "adapter": "res://path/to/your_adapter.gd"    extends GVSmokeAdapter (required)
##   "clients": 2                                    clients besides the host (default 1)
##   "port": 0                                       0 = a random free-looking port per run
##   "connect_timeout": 15, "step_timeout": 15, "total_timeout": 90   seconds
##   "keep_logs": false                              keep the run folder even when it passes
##   "steps": [{"name": "spawn", "do": {"host": "spawn"}, "wait": 0.5,
##              "expect": [{"on": "all", "key": "players", "op": "==", "value": 3}]}]
## "do" keys: "all", "host", "clients", or "client1".."clientN" (the most specific wins).
## "same": ["world", {"key": "players", "tolerance": 0.1}]   desync: each client's state under the key
##                                                  must match the host's (numbers within tolerance)
## "op": == != > >= < <= has missing. Every step also fails if a peer didn't report or had engine errors.
##   "network": {"latency_ms": 120, "jitter_ms": 20, "loss": 0.02}   clients reach the host through a
##                                                  relay that delays, reorders and drops packets
##   "bandwidth": {"max_kbps": 256}                  per peer, sent + received, in every step
##   "joins": [{"client": 3, "before_step": 4}]      a client that connects late (reuse the number of
##                                                  one that left with "_gv_leave" for a rejoin)
## A client leaves on purpose with the step action "_gv_leave"; one that drops without it fails.

const PEER_SCENE: String = "res://addons/game_dev_verify/coop_smoke/coop_peer.tscn"
const PORT_LOW: int = 24000
const PORT_SPAN: int = 6000

var host: Node


func _init(host_node: Node) -> void:
	host = host_node


## Runs one smoke. Returns {"ok": bool, "problems": PackedStringArray, "port": int, "dir": String,
## "peers": {label: result Dictionary}, "seconds": float}.
func run(config_path: String, client_override: int = -1) -> Dictionary:
	var errors: PackedStringArray = []
	var config: Dictionary = GVConfig.load_json(config_path, errors)
	var problems: PackedStringArray = []
	var started: int = Time.get_ticks_msec()
	var out: Dictionary = {"ok": false, "problems": problems, "port": 0, "dir": "", "peers": {}, "seconds": 0.0}
	if not errors.is_empty():
		problems.append_array(errors)
		return out
	var clients: int = client_override if client_override > 0 else int(config.get("clients", 1))
	var port: int = int(config.get("port", 0))
	if port <= 0:
		port = PORT_LOW + randi() % PORT_SPAN
	var dir: String = ProjectSettings.globalize_path("user://gv_smoke").path_join("%d_%d" % [Time.get_unix_time_from_system(), randi() % 100000])
	DirAccess.make_dir_recursive_absolute(dir)
	out["port"] = port
	out["dir"] = dir
	var total: float = float(config.get("total_timeout", 90.0))
	var pids: Dictionary[String, int] = {}
	var connect_port: int = port
	var relay: GVUdpRelay = null
	if config.has("network"):
		connect_port = port + 1
		relay = GVUdpRelay.new(port, connect_port, config["network"] as Dictionary)
		host.add_child(relay)
		if relay.start() != OK:
			problems.append("the lag relay could not listen on port %d" % connect_port)
	out["connect_port"] = connect_port
	pids["host"] = _launch("host", 0, port, clients, config_path, dir, connect_port)
	# Clients start once the host is listening (it writes host.ready), not after a fixed sleep.
	var ready_limit: float = float(config.get("connect_timeout", 15.0))
	while not FileAccess.file_exists(dir.path_join("host.ready")) and OS.is_process_running(pids["host"]) \
			and (Time.get_ticks_msec() - started) < ready_limit * 1000.0:
		await host.get_tree().process_frame
	if FileAccess.file_exists(dir.path_join("host.ready")):
		for k: int in clients:
			pids["client%d" % (k + 1)] = _launch("client", k + 1, port, clients, config_path, dir, connect_port)
	else:
		problems.append("the host never started listening on port %d" % port)
	var labels: Dictionary[String, bool] = {}
	while _any_running(pids) and (Time.get_ticks_msec() - started) < total * 1000.0:
		await host.get_tree().process_frame
		# Late joiners: the host asks for them with join_<k>.go when their step comes.
		for item: Variant in config.get("joins", []) as Array:
			var k: int = int((item as Dictionary).get("client", 0))
			var go: String = dir.path_join("join_%d.go" % k)
			if not labels.has(go) and FileAccess.file_exists(go):
				labels[go] = true
				var label: String = "client%d" % k
				if pids.has(label) and OS.is_process_running(pids[label]):
					problems.append("%s should rejoin but is still running" % label)
				else:
					if pids.has(label):
						_keep_first_result(dir, label)
					pids[label] = _launch("client", k, port, clients, config_path, dir, connect_port)
	if relay != null:
		out["relay"] = {"forwarded": relay.forwarded, "dropped": relay.dropped}
		relay.stop()
		relay.queue_free()
	for label: String in pids:
		if pids[label] > 0 and OS.is_process_running(pids[label]):
			OS.kill(pids[label])
			problems.append("%s still running after %.0f s: stopped" % [label, total])
	var peers: Dictionary = {}
	for label: String in pids:
		var path: String = dir.path_join(label + ".json")
		var result: Dictionary = GVConfig.load_json(path, PackedStringArray()) if FileAccess.file_exists(path) else {}
		peers[label] = result
		if result.is_empty():
			problems.append("%s left no result (crashed or stopped); its log: %s" % [label, dir.path_join(label + ".log")])
		elif not bool(result.get("ok", false)):
			problems.append("%s: %s" % [label, result.get("reason", "failed")])
	out["peers"] = peers
	out["ok"] = problems.is_empty()
	out["seconds"] = (Time.get_ticks_msec() - started) / 1000.0
	# A passing run's logs are deleted; a failing run keeps them for diagnosis.
	if out["ok"] and not bool(config.get("keep_logs", false)):
		for file: String in DirAccess.get_files_at(dir):
			DirAccess.remove_absolute(dir.path_join(file))
		DirAccess.remove_absolute(dir)
		out["dir"] = "(deleted: passed)"
	return out


func _launch(role: String, index: int, port: int, clients: int, config_path: String, dir: String, connect_port: int) -> int:
	var label: String = "host" if role == "host" else "client%d" % index
	var log_name: String = label + ".log"
	if FileAccess.file_exists(dir.path_join(log_name)):
		log_name = label + "_rejoin.log"
	var args: PackedStringArray = ["--headless", "--path", ProjectSettings.globalize_path("res://"),
		"--log-file", dir.path_join(log_name), PEER_SCENE, "--",
		"--role", role, "--index", str(index), "--port", str(port), "--clients", str(clients),
		"--config", config_path, "--dir", dir, "--connect-port", str(connect_port)]
	return OS.create_process(OS.get_executable_path(), args)


## A client that left and rejoins writes its result again: keep the first one beside it.
static func _keep_first_result(dir: String, label: String) -> void:
	var path: String = dir.path_join(label + ".json")
	if FileAccess.file_exists(path):
		DirAccess.rename_absolute(path, dir.path_join(label + "_first.json"))


static func _any_running(pids: Dictionary[String, int]) -> bool:
	for label: String in pids:
		if pids[label] > 0 and OS.is_process_running(pids[label]):
			return true
	return false


## The step lines of a result, for printing: "step: ok" or "step: problems".
static func step_lines(result: Dictionary) -> PackedStringArray:
	var lines: PackedStringArray = []
	var host_result: Dictionary = (result.get("peers", {}) as Dictionary).get("host", {}) as Dictionary
	for item: Variant in host_result.get("steps", []) as Array:
		var verdict: Dictionary = item as Dictionary
		var problems: Array = verdict.get("problems", []) as Array
		var net: Dictionary = verdict.get("net", {}) as Dictionary
		var kbps: PackedStringArray = []
		for label: Variant in net:
			kbps.append("%s %s" % [label, net[label]])
		lines.append("%s: %s%s" % [verdict.get("name", "?"), "ok" if problems.is_empty() else "; ".join(PackedStringArray(problems)),
			("  (kbps: %s)" % ", ".join(kbps)) if not kbps.is_empty() else ""])
	return lines
