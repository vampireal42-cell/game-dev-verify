extends GVTest
## The RPC audit on a fixture with RPCs written right and wrong, and on the addon's own co-op peer.


func _texts(audit: GVRpcAudit, check: String) -> PackedStringArray:
	var out: PackedStringArray = []
	for f: GVFinding in audit.findings:
		if f.check == check:
			out.append(f.text)
	return out


func test_fixture() -> void:
	var audit := GVRpcAudit.new()
	audit.run({"roots": ["res://tests/fixtures/net"], "skip": []})
	assert_eq(audit.counts["rpcs"], 4)
	assert_eq(audit.counts["any_peer"], 3)
	var sender: PackedStringArray = _texts(audit, "rpc_sender")
	assert_eq(sender.size(), 1, "%s" % [sender])
	assert_any_contains(sender, "take_damage(): any peer can call it")
	assert_any_contains(_texts(audit, "rpc_param"), "give_item() takes target: Node")
	assert_any_contains(_texts(audit, "rpc_objects"), "rpc_cases.gd:8 turns on allow_object_decoding")


func test_trusted_and_own_peer() -> void:
	var audit := GVRpcAudit.new()
	audit.run({"roots": ["res://tests/fixtures/net"], "skip": [], "trusted": ["take_damage"]})
	assert_eq(_texts(audit, "rpc_sender"), PackedStringArray())
	var own := GVRpcAudit.new()
	own.run({"roots": ["res://addons/game_dev_verify/coop_smoke"], "skip": []})
	assert_eq(own.findings.size(), 0, "the co-op peer checks its senders: %s" % [own.findings])
