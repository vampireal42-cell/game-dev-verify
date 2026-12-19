extends Node3D
## The startup example's slow level: it builds its props one node at a time in _ready (a common way a
## level gets slow to open) instead of saving them in the scene or using a MultiMesh.

@export var props: int = 100000


func _ready() -> void:
	for i: int in props:
		var prop := Node3D.new()
		prop.position = Vector3(i % 200, 0.0, i / 200)
		add_child(prop)
