extends GVTest
## gv.sh measure: player bodies and rigs read from scenes.


func test_body_size_and_values() -> void:
	var tool: Node = (load("res://addons/game_dev_verify/measure/measure.gd") as GDScript).new()
	var root: Node = (load("res://examples/replay/walker.tscn") as PackedScene).instantiate()
	var b: Dictionary = tool.call("_body", "walker.tscn", root, root.get_node("Player"))
	assert_eq(b["size"], {"kind": "rect", "height": 40.0, "radius": 10.0})
	assert_eq(b["values"], {"speed": 200.0})
	root.free()
	tool.free()


func test_rig_feet_hands_height_clips() -> void:
	var tool: Node = (load("res://addons/game_dev_verify/measure/measure.gd") as GDScript).new()
	var root: Node = (load("res://examples/fit/holder.tscn") as PackedScene).instantiate()
	var r: Dictionary = tool.call("_rig", "holder.tscn", root, root.get_node("Skeleton3D"))
	assert_eq(r["feet"], PackedStringArray(["LeftFoot", "RightFoot"]))
	assert_eq(r["hands"], PackedStringArray(["LeftHand", "RightHand"]))
	assert_almost(float(r["height"]), 1.55, 0.05)
	assert_true((r["clips"] as PackedStringArray).has("hold"))
	root.free()
	tool.free()
