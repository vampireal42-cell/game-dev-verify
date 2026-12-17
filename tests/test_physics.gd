extends GVTest
## Physics sanity on the example yard: each planted problem is found, quiet bodies stay quiet.


func test_yard_problems_found() -> void:
	var tool: GDScript = load("res://addons/game_dev_verify/physics/physics_check.gd") as GDScript
	var root: Node3D = (load("res://examples/physics/yard.tscn") as PackedScene).instantiate()
	stage.add_child(root)
	var bodies: Array[Node] = root.find_children("*", "RigidBody3D", true, false)
	var found: Array[GVFinding] = await tool.call("watch", root, bodies, {"seconds": 3.0, "settle": 1.5, "kill_y": -10.0, "max_speed": 20.0}, stage.get_tree())
	var by_node: Dictionary = {}
	for f: GVFinding in found:
		by_node[f.node] = f.check
	assert_eq(by_node.get("LostCrate", ""), "physics_fell")
	assert_eq(by_node.get("ShakyCrate", ""), "physics_jitter")
	assert_false(by_node.has("RestingCrate"), "a crate at rest is fine: %s" % by_node)
	var probe: Dictionary = await tool.call("tunnels", root, {"speed": 60.0, "radius": 0.05}, stage.get_tree())
	var t: Array[GVFinding] = probe["findings"]
	assert_eq(int(probe["probed"]), 3, "floor, fence and wall")
	assert_eq(t.size(), 1, "only the 2 cm fence lets the ball through")
	assert_eq(t[0].node, "ThinFence")
	root.queue_free()
