extends Node2D
## A pickup that disappears the moment the player touches it, as coins and keys do: the bot counts it reached.

@export var radius: float = 40.0  # wider than the bot's reach: it goes before the bot counts it reached


func _physics_process(_delta: float) -> void:
	var player := get_parent().get_node_or_null("Player") as Node2D
	if player != null and player.global_position.distance_to(global_position) < radius:
		player.set("coins", int(player.get("coins")) + 1)
		queue_free()
