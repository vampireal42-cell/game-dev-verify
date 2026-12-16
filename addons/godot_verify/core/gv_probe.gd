class_name GVProbe
extends RefCounted
## Physics probes with a body's real size: does a capsule get from A to B, can a real
## CharacterBody3D walk there, is a spot clear. A body is a Vector2(radius, height), height being the
## capsule's full height (Godot 4 capsules).

## Steps and kerbs up to this high (m) ride under the capsule's round end when sweeping.
const STEP_LIFT: float = 0.12
## Sweeps go in legs this long (m), so a slope is followed instead of tunnelled into.
const LEG: float = 0.25


## Can a capsule standing on the ground at `from` slide to `to` without touching anything on `mask`?
## Both points are on the floor (the capsule's bottom); the sweep follows the line between them.
static func body_passes(space: PhysicsDirectSpaceState3D, from: Vector3, to: Vector3, body: Vector2,
		mask: int = 1, exclude: Array[RID] = []) -> bool:
	var capsule := CapsuleShape3D.new()
	capsule.radius = body.x
	capsule.height = maxf(body.y, body.x * 2.0)
	var lift: float = capsule.height * 0.5 + STEP_LIFT
	var query := PhysicsShapeQueryParameters3D.new()
	query.shape = capsule
	query.collision_mask = mask
	query.exclude = exclude
	var legs: int = maxi(ceili(from.distance_to(to) / LEG), 1)
	for i: int in legs:
		var a: Vector3 = from.lerp(to, float(i) / legs)
		var b: Vector3 = from.lerp(to, float(i + 1) / legs)
		query.transform = Transform3D(Basis.IDENTITY, a + Vector3.UP * lift)
		query.motion = b - a
		var result: PackedFloat32Array = space.cast_motion(query)
		if result.size() < 2 or result[0] < 1.0:
			return false
	return true


## Nothing on `mask` inside a ball of `radius` whose bottom is `lift` above the floor point `at`.
static func spot_clear(space: PhysicsDirectSpaceState3D, at: Vector3, radius: float, lift: float = 0.3,
		mask: int = 1, exclude: Array[RID] = []) -> bool:
	var ball := SphereShape3D.new()
	ball.radius = radius
	var query := PhysicsShapeQueryParameters3D.new()
	query.shape = ball
	query.collision_mask = mask
	query.exclude = exclude
	query.transform = Transform3D(Basis.IDENTITY, at + Vector3.UP * (lift + radius))
	return space.intersect_shape(query, 1).is_empty()


## Walks a real CharacterBody3D (a capsule of `body`) from `from` towards `to` at `speed`, the way a
## player controller moves (move_and_slide, gravity, default floor angle). Returns how far from `to`
## it ended up, flat distance or height miss, whichever is worse (0 = made it).
## `grounds` are extra boxes to stand on (e.g. the level a staircase leads to), added under `parent`
## for the walk only. The walker collides with `mask`.
static func walk(parent: Node3D, from: Vector3, to: Vector3, body: Vector2, grounds: Array[AABB] = [],
		mask: int = 1, speed: float = 4.0, gravity: float = 20.0) -> float:
	var tree: SceneTree = parent.get_tree()
	var extra: Array[StaticBody3D] = []
	for box: AABB in grounds:
		extra.append(add_box(parent, box, mask))
	var walker := CharacterBody3D.new()
	var shape_node := CollisionShape3D.new()
	var capsule := CapsuleShape3D.new()
	capsule.radius = body.x
	capsule.height = maxf(body.y, body.x * 2.0)
	shape_node.shape = capsule
	shape_node.position.y = capsule.height * 0.5
	walker.add_child(shape_node)
	walker.collision_layer = 0
	walker.collision_mask = mask
	parent.add_child(walker)
	walker.global_position = from + Vector3.UP * 0.05
	await tree.physics_frame
	var delta: float = 1.0 / Engine.physics_ticks_per_second
	var limit: float = maxf(4.0, from.distance_to(to) / speed * 1.6)
	for i: int in int(limit / delta):
		var flat := Vector3(to.x - walker.global_position.x, 0.0, to.z - walker.global_position.z)
		if flat.length() <= 0.1:
			break
		var push: Vector3 = flat.normalized() * speed
		walker.velocity.x = push.x
		walker.velocity.z = push.z
		walker.velocity.y = 0.0 if walker.is_on_floor() else walker.velocity.y - gravity * delta
		walker.move_and_slide()
		await tree.physics_frame
	var end: Vector3 = walker.global_position
	var miss: float = Vector2(to.x - end.x, to.z - end.z).length()
	miss = maxf(miss, absf(end.y - to.y) - 0.1)
	walker.queue_free()
	for box_body: StaticBody3D in extra:
		box_body.queue_free()
	await tree.physics_frame
	return maxf(miss, 0.0)


## A static box on the collision layers in `layer`, added under `parent` (world space box).
static func add_box(parent: Node3D, box: AABB, layer: int = 1) -> StaticBody3D:
	var body := StaticBody3D.new()
	body.collision_layer = layer
	var shape_node := CollisionShape3D.new()
	var cube := BoxShape3D.new()
	cube.size = box.size
	shape_node.shape = cube
	body.add_child(shape_node)
	parent.add_child(body)
	body.global_position = box.get_center()
	return body


static func vec_text(v: Vector3) -> String:
	return "(%.2f, %.2f, %.2f)" % [v.x, v.y, v.z]
