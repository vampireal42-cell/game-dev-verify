extends Node
## Fixture for test_rpc_audit.gd: RPCs written right and wrong.

var hp: int = 10


func _ready() -> void:
	multiplayer.allow_object_decoding = true


@rpc("any_peer", "call_remote", "reliable")
func take_damage(amount: int) -> void:
	hp -= amount


@rpc("any_peer", "reliable")
func request_door(door_id: int) -> void:
	var sender: int = multiplayer.get_remote_sender_id()
	if sender != 0:
		print(door_id)


@rpc("any_peer")
func give_item(target: Node, item_id: int) -> void:
	if multiplayer.get_remote_sender_id() == 1:
		print(target, item_id)


@rpc("authority", "call_local")
func show_banner(text: String) -> void:
	print(text)
