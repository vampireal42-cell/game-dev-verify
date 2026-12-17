class_name GVUdpRelay
extends Node
## A bad network between clients and the host, on this machine: clients connect to listen_port, and
## every UDP packet in either direction is delayed by latency/2 ± jitter/2 one way, or dropped with
## probability `loss`. Packets can arrive out of order, as on a real network. Poll it every frame (it
## does so itself while in the tree).

var target_port: int
var listen_port: int
var latency_ms: float
var jitter_ms: float
var loss: float
var forwarded: int = 0
var dropped: int = 0

var _server := UDPServer.new()
var _pairs: Array[Dictionary] = []
var _queue: Array[Dictionary] = []
var _rng := RandomNumberGenerator.new()


func _init(host_port: int, relay_port: int, network: Dictionary) -> void:
	target_port = host_port
	listen_port = relay_port
	latency_ms = float(network.get("latency_ms", 0.0))
	jitter_ms = float(network.get("jitter_ms", 0.0))
	loss = clampf(float(network.get("loss", 0.0)), 0.0, 0.9)
	_rng.seed = int(network.get("seed", 1))
	name = "GVUdpRelay"


func start() -> Error:
	return _server.listen(listen_port, "127.0.0.1")


func _process(_delta: float) -> void:
	poll()


func poll() -> void:
	_server.poll()
	while _server.is_connection_available():
		var client: PacketPeerUDP = _server.take_connection()
		var up := PacketPeerUDP.new()
		up.connect_to_host("127.0.0.1", target_port)
		_pairs.append({"client": client, "up": up})
	for pair: Dictionary in _pairs:
		var client: PacketPeerUDP = pair["client"]
		var up: PacketPeerUDP = pair["up"]
		while client.get_available_packet_count() > 0:
			_send(up, client.get_packet())
		while up.get_available_packet_count() > 0:
			_send(client, up.get_packet())
	var now: int = Time.get_ticks_usec()
	var keep: Array[Dictionary] = []
	for item: Dictionary in _queue:
		if int(item["due"]) <= now:
			(item["to"] as PacketPeerUDP).put_packet(item["data"] as PackedByteArray)
			forwarded += 1
		else:
			keep.append(item)
	_queue = keep


func _send(to: PacketPeerUDP, data: PackedByteArray) -> void:
	if _rng.randf() < loss:
		dropped += 1
		return
	var one_way: float = latency_ms / 2.0 + _rng.randf_range(-jitter_ms / 2.0, jitter_ms / 2.0)
	_queue.append({"due": Time.get_ticks_usec() + int(maxf(one_way, 0.0) * 1000.0), "to": to, "data": data})


func stop() -> void:
	_server.stop()
	for pair: Dictionary in _pairs:
		(pair["client"] as PacketPeerUDP).close()
		(pair["up"] as PacketPeerUDP).close()
	_pairs.clear()
