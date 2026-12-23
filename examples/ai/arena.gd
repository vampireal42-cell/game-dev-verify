extends Node3D
## A floor with a walled-off pen, as two separate pieces of navigation mesh.


func _enter_tree() -> void:
	var mesh := NavigationMesh.new()
	mesh.vertices = PackedVector3Array([Vector3(-10, 0, -10), Vector3(10, 0, -10), Vector3(10, 0, 10), Vector3(-10, 0, 10),
		Vector3(-4, 0, 14), Vector3(4, 0, 14), Vector3(4, 0, 18), Vector3(-4, 0, 18)])
	mesh.add_polygon(PackedInt32Array([0, 1, 2, 3]))
	mesh.add_polygon(PackedInt32Array([4, 5, 6, 7]))
	($Floor as NavigationRegion3D).navigation_mesh = mesh
