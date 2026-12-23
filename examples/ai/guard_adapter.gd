extends GVPlayAdapter
## Sets up each encounter in examples/ai/ai.json: most break the guard on purpose. "blink": the frame on which the
## player's health can't be read, so nobody knows whether a hit landed.

var blink: int = -1
var now: int = 0


func setup(scene: Node, args: Dictionary) -> void:
	var guard: Node = scene.get_node("Guard")
	for key: String in ["speed", "sight", "reach", "state"]:
		if args.has(key):
			guard.set(key, args[key])
	blink = int(args.get("blink", -1))
	if args.has("pen"):
		(scene.get_node("Player") as Node3D).position = Vector3(0, 0, 16)


func tick(_scene: Node, frame: int) -> void:
	now = frame


func state(scene: Node) -> Dictionary:
	return {} if now == blink else {"player_health": scene.get_node("Player").get("health")}
