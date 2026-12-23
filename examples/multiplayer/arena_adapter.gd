extends GVPlayAdapter
## What each peer can do in the example arena, for multiplayer.json and dedicated.json.


func step(scene: Node, action: String, args: Dictionary) -> Variant:
	var door: Node3D = scene.get_node("Door") as Node3D
	match action:
		"open_door":
			door.set("open", true)
		"ask_open":
			scene.rpc_id(1, &"ask_open")
		"force_open":
			door.set("open", not bool(door.get("open")))  # a cheat: this peer's copy only
		"rename":
			scene.rpc_id(1, &"ask_name", str(args["name"]))
		"hide_hud":
			for runner: Node in scene.get_node("Runners").get_children():
				if str(runner.get("player_name")) == str(args["name"]):
					scene.rpc_id(int(runner.get("peer")), &"hide_hud")
		"alert":
			for runner: Node in scene.get_node("Runners").get_children():
				if str(runner.get("player_name")) == str(args["name"]):
					scene.rpc(&"alert", int(runner.get("peer")))
		"start_match":
			scene.set("painted", true)
			scene.set("locked", true)
		"drift":
			(scene.get_node("Runners").get_child(0) as Node3D).position.x += 12.0
		"move_copy":
			door.position.x += 9.0
		"unlock":
			door.set("open", true)
			scene.rpc(&"next_round", 1)
		"advance":
			door.position.x = 5.0
			scene.rpc(&"next_round", 2)
		_:
			return super.step(scene, action, args)
	return null


func state(scene: Node) -> Dictionary:
	return {"painted": scene.get("painted"), "hud": scene.get("hud"), "alerted": scene.get("alerted"), "round": scene.get("round_number"),
		"open": scene.get_node("Door").get("open"), "door_x": (scene.get_node("Door") as Node3D).position.x}
