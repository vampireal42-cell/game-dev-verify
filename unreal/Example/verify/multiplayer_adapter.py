"""Game actions for the sample listen server. Each call touches only its assigned PIE world."""
import unreal


def box(world):
    actor, = unreal.GameplayStatics.get_all_actors_with_tag(world, "GV_Box")
    return actor


def step(world, role, index, action, args):
    pc = unreal.GameplayStatics.get_player_controller(world, 0)
    if action == "show":
        box(world).set_actor_hidden_in_game(False)
    elif action == "rename":
        pc.call_method("ServerChangeName", (args["name"],))
    elif action == "hide_hud":
        # Locate the connection by its replicated name. PlayerArray ordering differs across clients.
        players = unreal.GameplayStatics.get_game_state(world).get_editor_property("player_array")
        owner, = [p for p in players if p.get_player_name() == args["name"]]
        owner.get_player_controller().client_set_hud(None)
    elif action == "guarded_hide":
        if box(world).has_authority():
            box(world).set_actor_hidden_in_game(True)
    elif action == "unguarded_hide":
        box(world).set_actor_hidden_in_game(True)  # planted: the client changes a protected flag
    elif action == "paint":
        box(world).set_editor_property("tags", ["GV_Box", "Painted"])  # tags do not replicate
    elif action == "drift":
        players = unreal.GameplayStatics.get_game_state(world).get_editor_property("player_array")
        pawn = next(p.get_pawn() for p in players if not p.get_pawn().is_locally_controlled())
        pawn.set_actor_location(unreal.Vector(1200, 0, 100), False, True)
    elif action == "move_copy":
        box(world).set_actor_location(unreal.Vector(900, 0, 50), False, True)
    else:
        raise ValueError("unknown multiplayer action " + action)


def state(world, role, index):
    pc = unreal.GameplayStatics.get_player_controller(world, 0)
    return {"has_hud": bool(pc.get_hud()), "painted": box(world).actor_has_tag("Painted")}
