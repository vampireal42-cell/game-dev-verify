extends Node3D
## Fixture for test_soak.gd: keeps a new node out of the tree every frame and never frees it.

var _kept: Array[Node] = []


func _process(_delta: float) -> void:
	_kept.append(Node.new())


func _exit_tree() -> void:
	for node: Node in _kept:
		node.free()
	_kept.clear()
