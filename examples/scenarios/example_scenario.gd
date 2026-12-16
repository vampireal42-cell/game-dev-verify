extends Node3D
## An example scenario: set something up, let it run, check a fact, quit 0 (pass) or 1 (fail).
## Scenarios run headless as their own process (bin/gv.sh scenarios), so they print what went wrong
## on a line starting with FAIL and always quit, with a time limit of their own as a safety net.
## Here: a box dropped from 3 m comes to rest on the floor.

const LIMIT_SECONDS: float = 10.0


func _ready() -> void:
	_run.call_deferred()


func _run() -> void:
	var floor_body := StaticBody3D.new()
	var floor_shape := CollisionShape3D.new()
	var slab := BoxShape3D.new()
	slab.size = Vector3(10.0, 1.0, 10.0)
	floor_shape.shape = slab
	floor_shape.position.y = -0.5
	floor_body.add_child(floor_shape)
	add_child(floor_body)
	var box := RigidBody3D.new()
	var box_shape := CollisionShape3D.new()
	var cube := BoxShape3D.new()
	cube.size = Vector3.ONE
	box_shape.shape = cube
	box.add_child(box_shape)
	box.position.y = 3.0
	add_child(box)
	var started: int = Time.get_ticks_msec()
	# Wait for the condition with a time limit, never a fixed number of frames.
	while not box.sleeping and (Time.get_ticks_msec() - started) < LIMIT_SECONDS * 1000.0:
		await get_tree().physics_frame
	if not box.sleeping or absf(box.position.y - 0.5) > 0.05:
		print("FAIL the box did not come to rest on the floor: y = %.2f, sleeping = %s" % [box.position.y, box.sleeping])
		get_tree().quit(1)
		return
	print("SCENARIO example_scenario: box at rest at y = %.2f" % box.position.y)
	get_tree().quit(0)
