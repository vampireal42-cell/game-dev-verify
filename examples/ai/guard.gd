extends Node3D
## A guard: idle until it sees the player, then walks to them and hits once per second.

@export var speed: float = 4.0
@export var sight: float = 15.0
@export var reach: float = 1.2
var state: StringName = &"idle"
var enemy: Node3D = null
var _cooldown: float = 0.0
@onready var _agent: NavigationAgent3D = $Agent


func _physics_process(delta: float) -> void:
	_cooldown = maxf(0.0, _cooldown - delta)
	if state == &"off":
		return
	var player := get_node_or_null("../Player") as Node3D
	enemy = player if player != null and global_position.distance_to(player.global_position) <= sight else null
	if enemy == null:
		state = &"idle"
		return
	var gap: float = global_position.distance_to(enemy.global_position)
	if gap <= reach:
		state = &"attack"
		if _cooldown <= 0.0:
			_cooldown = 1.0
			enemy.set("health", int(enemy.get("health")) - 15)
		return
	state = &"chase"
	_agent.target_position = enemy.global_position
	var next: Vector3 = _agent.get_next_path_position()
	global_position = global_position.move_toward(Vector3(next.x, global_position.y, next.z), speed * delta)
