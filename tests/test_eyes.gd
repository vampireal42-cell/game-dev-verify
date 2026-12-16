extends GVTest
## Eyes: the bridge answers over a real localhost socket, refuses a wrong token, and drives the demo.


func _demo() -> Node3D:
	var demo := (load("res://examples/eyes/eyes_demo.tscn") as PackedScene).instantiate() as Node3D
	stage.add_child(demo)
	return demo


func test_requests_in_process() -> void:
	var demo: Node3D = _demo()
	var eyes := GVEyesServer.new("secret")
	stage.add_child(eyes)
	var mover: String = str(demo.get_node("Mover").get_path())
	var bad: Dictionary = await eyes.handle_line(JSON.stringify({"token": "nope", "id": 1, "cmd": "ping"}))
	assert_false(bool(bad["ok"]))
	assert_eq(bad["error"], "bad token")
	var ping: Dictionary = await eyes.handle_line(JSON.stringify({"token": "secret", "id": 2, "cmd": "ping"}))
	assert_true(bool(ping["ok"]))
	assert_true(bool((ping["result"] as Dictionary)["headless"]))
	var called: Dictionary = await eyes.handle_line(JSON.stringify({"token": "secret", "id": 3, "cmd": "call", "path": mover, "method": "ping", "args": ["hi"]}))
	assert_eq(called["result"], "pong: hi")
	var set_reply: Dictionary = await eyes.handle_line(JSON.stringify({"token": "secret", "id": 4, "cmd": "set", "path": mover, "prop": "position", "value": [1, 0, 0]}))
	assert_eq(set_reply["result"], [1.0, 0.0, 0.0], "lists become vectors for vector properties")
	var held: Dictionary = await eyes.handle_line(JSON.stringify({"token": "secret", "id": 5, "cmd": "hold", "action": "ui_right", "seconds": 0.3}))
	assert_true(bool(held["ok"]))
	var snap: Dictionary = await eyes.handle_line(JSON.stringify({"token": "secret", "id": 6, "cmd": "snapshot", "paths": [mover]}))
	var state: Dictionary = (snap["result"] as Dictionary)[mover] as Dictionary
	assert_true(float((state["position"] as Array)[0]) > 1.3, "moved right while held: %s" % [state])
	assert_eq((state["animation"] as Dictionary)["playing"], "bob")
	var tree: Dictionary = await eyes.handle_line(JSON.stringify({"token": "secret", "id": 7, "cmd": "tree", "path": str(demo.get_path()), "depth": 1}))
	assert_eq(((tree["result"] as Dictionary)["children"] as Array).size(), 5, "floor, mover, two cameras, sun")
	var shot: Dictionary = await eyes.handle_line(JSON.stringify({"token": "secret", "id": 8, "cmd": "screenshot"}))
	assert_any_contains(PackedStringArray([str(shot.get("error", ""))]), "headless", "no screenshots headless, and it says why")


func test_socket_round_trip() -> void:
	_demo()
	var eyes := GVEyesServer.new("tok")
	stage.add_child(eyes)
	assert_eq(eyes.start(0), OK)
	assert_true(eyes.port > 0)
	var peer := StreamPeerTCP.new()
	peer.connect_to_host("127.0.0.1", eyes.port)
	var reply: String = ""
	var sent: bool = false
	for i: int in 300:
		await stage.get_tree().process_frame
		peer.poll()
		if peer.get_status() == StreamPeerTCP.STATUS_CONNECTED and not sent:
			peer.put_data((JSON.stringify({"token": "tok", "id": 9, "cmd": "wait", "frames": 2}) + "\n").to_utf8_buffer())
			sent = true
		if sent and peer.get_available_bytes() > 0:
			reply += peer.get_utf8_string(peer.get_available_bytes())
			if reply.ends_with("\n"):
				break
	var parsed: Dictionary = JSON.parse_string(reply) as Dictionary
	assert_eq(parsed["id"], 9.0)
	assert_true(bool(parsed["ok"]))
	peer.disconnect_from_host()


func test_record_and_replay() -> void:
	_demo()
	var eyes := GVEyesServer.new("t")
	stage.add_child(eyes)
	await eyes.run("record_start", {"file": "user://eyes_test/input.json"})
	var ev := InputEventAction.new()
	ev.action = "ui_right"
	ev.pressed = true
	Input.parse_input_event(ev)
	await stage.get_tree().process_frame
	await stage.get_tree().process_frame
	var stopped: Dictionary = await eyes.run("record_stop", {}) as Dictionary
	assert_true(int(stopped["events"]) >= 1, "recorded %s" % [stopped])
	var replayed: Dictionary = await eyes.run("replay", {"file": "user://eyes_test/input.json"}) as Dictionary
	assert_eq(replayed["played"], stopped["events"])
	Input.action_release("ui_right")


func test_to_json() -> void:
	assert_eq(GVEyesServer.to_json(Vector3(1, 2, 3)), [1.0, 2.0, 3.0])
	assert_eq(GVEyesServer.to_json({"a": Vector2(1, 0)}), {"a": [1.0, 0.0]})
	assert_eq(GVEyesServer.from_json([1, 2, 3], TYPE_VECTOR3), Vector3(1, 2, 3))
