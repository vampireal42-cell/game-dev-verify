extends Node3D
## A tiny game for the gameplay check: a guard to shoot, a locked chest with a key, and a reward for the key.
## Its bugs: a burst pays for one round, armour does nothing, the interact button isn't connected to the chest, the
## chest can be looted again, and the reward is paid every time.

var ammo: int = 0
var items: Array[String] = []
var gold: int = 0
var completed: bool = false
@onready var guard: Node3D = $Guard
@onready var chest: Node3D = $Chest


func equip() -> void:
	ammo = 3


func fire(power: int, shots: int, armoured: bool) -> void:
	var fired: int = mini(shots, ammo)
	if fired == 0:
		return
	ammo -= 1  # planted: should be fired
	var damage: int = power * fired
	if armoured:
		damage = damage  # planted: armour should halve it
	guard.set("health", maxi(0, int(guard.get("health")) - damage))


func open_chest() -> void:
	if int(guard.get("health")) <= 0:
		chest.set("opened", true)


func loot() -> void:
	if bool(chest.get("opened")):
		items.append("key")  # planted: again and again


func claim() -> void:
	if items.has("key"):
		completed = true
		gold += 10  # planted: pays again


func _unhandled_input(event: InputEvent) -> void:
	if event.is_action_pressed(&"ui_accept"):
		pass  # planted: should call open_chest()
	if event.is_action_pressed(&"ui_focus_next"):
		equip()
