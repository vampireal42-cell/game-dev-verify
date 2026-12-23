extends GVPlayAdapter
## Names the room's own functions for examples/gameplay/gameplay.json. It holds no rules of its own.


func step(scene: Node, action: String, args: Dictionary) -> Variant:
	match action:
		"equip", "open_chest", "loot", "claim":
			scene.call(action)
		"fire":
			scene.call("fire", int(args["power"]), int(args.get("shots", 1)), bool(args.get("armoured", false)))
		_:
			return super.step(scene, action, args)
	return null


func state(scene: Node) -> Dictionary:
	var items: Array = scene.get("items") as Array
	return {"ammo": scene.get("ammo"), "items": items, "keys": items.count("key"), "completed": scene.get("completed")}
