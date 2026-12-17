extends GVTest
## The co-op smoke harness: real host and client processes on this machine (each run starts 2-3
## small headless Godot processes for a few seconds), plus the expectation rules on their own.

const PEER: GDScript = preload("res://addons/game_dev_verify/coop_smoke/coop_peer.gd")


func test_example_three_peers_pass() -> void:
	var result: Dictionary = await GVCoopSmoke.new(stage).run("res://examples/coop/smoke.json")
	assert_true(bool(result["ok"]), "the example passes: %s" % result["problems"])
	assert_eq((result["peers"] as Dictionary).size(), 3, "host + 2 clients")
	var lines: PackedStringArray = GVCoopSmoke.step_lines(result)
	assert_eq(lines.size(), 3, "three steps judged")
	assert_any_contains(lines, "everyone moves: ok", "clients see each other move through the host")


func test_missing_replication_is_caught() -> void:
	var result: Dictionary = await GVCoopSmoke.new(stage).run("res://tests/fixtures/coop_host_only_moves.json")
	assert_false(bool(result["ok"]), "only the host moved, so the host can't see the client move")
	var lines: PackedStringArray = GVCoopSmoke.step_lines(result)
	assert_any_contains(lines, "host: others_min_x is 0", "the host saw the client stand still")
	assert_none_contains(lines, "client1: others_min_x", "the client did see the host move")
	assert_false(str(result["dir"]).begins_with("("), "a failing run keeps its logs")


func test_bad_adapter_fails_cleanly() -> void:
	var result: Dictionary = await GVCoopSmoke.new(stage).run("res://tests/fixtures/coop_bad_adapter.json")
	assert_false(bool(result["ok"]))
	assert_any_contains(result["problems"] as PackedStringArray, "not found or does not extend GVSmokeAdapter")


func test_client_count_override() -> void:
	var result: Dictionary = await GVCoopSmoke.new(stage).run("res://tests/fixtures/coop_host_only_moves.json", 2)
	assert_eq((result["peers"] as Dictionary).size(), 3, "--clients 2 overrides the config's 1")


func test_expectations() -> void:
	var states: Dictionary = {"host": {"players": 2, "pos": {"x": 5.0}, "tags": ["a"]}, "client1": {"players": 1, "pos": {"x": 0.0}, "tags": []}}
	var step: Dictionary = {"expect": [{"on": "all", "key": "players", "op": "==", "value": 2}]}
	var verdict: Dictionary = PEER.judge(step, states, 1)
	assert_eq((verdict["problems"] as PackedStringArray).size(), 1, "only client1 fails")
	assert_any_contains(verdict["problems"] as PackedStringArray, "client1: players is 1")
	var host_only: Dictionary = {"expect": [{"on": "host", "key": "pos.x", "op": ">=", "value": 4.9}]}
	assert_eq(PEER.judge(host_only, states, 1)["problems"], PackedStringArray(), "dotted key, host only")
	var missing: Dictionary = PEER.judge({}, {"host": {}}, 1)
	assert_any_contains(missing["problems"] as PackedStringArray, "client1 never finished the step")
	var errors: Dictionary = PEER.judge({}, {"host": {"engine_errors": 2}, "client1": {}}, 1)
	assert_any_contains(errors["problems"] as PackedStringArray, "host had 2 engine error(s)")
	assert_true(PEER.compare(["a"], "has", "a"))
	assert_true(PEER.compare(null, "missing", null))
	assert_false(PEER.compare("3", ">", 2), "no numeric comparison on strings")
	assert_true(PEER.compare(2, "==", 2.0), "ints and floats compare as numbers")


func test_bad_network_leave_and_late_joins() -> void:
	var result: Dictionary = await GVCoopSmoke.new(stage).run("res://examples/coop/smoke_net.json")
	var lines: PackedStringArray = GVCoopSmoke.step_lines(result)
	assert_true(bool(result["ok"]), "passes through lag and loss: %s / %s" % [result["problems"], lines])
	assert_eq(lines.size(), 7)
	assert_any_contains(lines, "client3 joins late: ok")
	assert_any_contains(lines, "client2 rejoins: ok")
	assert_any_contains(lines, "(kbps: host ")
	assert_true(int((result["relay"] as Dictionary)["forwarded"]) > 50, "traffic went through the relay: %s" % result["relay"])
	assert_eq((result["peers"] as Dictionary).size(), 4, "host, client1, client2 (rejoined), client3")


func test_bandwidth_budget() -> void:
	var result: Dictionary = await GVCoopSmoke.new(stage).run("res://tests/fixtures/coop_tight_budget.json")
	assert_false(bool(result["ok"]))
	assert_any_contains(GVCoopSmoke.step_lines(result), "kbps in the step (budget 0.01)")


func test_judge_with_labels_and_drops() -> void:
	var states: Dictionary = {"host": {"net": {"sent_kbps": 3.0, "recv_kbps": 2.0}}, "client3": {}}
	var verdict: Dictionary = PEER.judge({"max_kbps": 4}, states, PackedStringArray(["host", "client3"]))
	assert_any_contains(verdict["problems"] as PackedStringArray, "host used 5.0 kbps")
	assert_eq((verdict["problems"] as PackedStringArray).size(), 1, "client3 reported; client1 isn't expected")
	assert_eq((verdict["net"] as Dictionary)["host"], 5.0)


func test_desync_found() -> void:
	var host_state: Dictionary = {"world": {"doors": {"gate": true}, "crates": [[1.0, 0.0], [4.0, 2.0]]}}
	var same_state: Dictionary = {"world": {"doors": {"gate": true}, "crates": [[1.0, 0.0], [4.0, 2.004]]}}
	var drifted: Dictionary = {"world": {"doors": {"gate": false}, "crates": [[1.0, 0.0], [4.0, 2.0]]}}
	var step: Dictionary = {"same": [{"key": "world", "tolerance": 0.01}]}
	var ok: Dictionary = PEER.judge(step, {"host": host_state, "client1": same_state}, 1)
	assert_eq((ok["problems"] as PackedStringArray).size(), 0, str(ok["problems"]))
	var bad: Dictionary = PEER.judge(step, {"host": host_state, "client1": drifted}, 1)
	assert_eq(bad["problems"], PackedStringArray(["client1 is out of sync with the host: world.doors.gate is false, the host true"]))
	var unreported: Dictionary = PEER.judge({"same": ["nothing"]}, {"host": host_state, "client1": host_state}, 1)
	assert_eq((unreported["problems"] as PackedStringArray).size(), 1, "a key nobody reports isn't 'in sync'")
