"""Game actions for the sample listen server. Each call touches only its assigned PIE world."""
import unreal

FIXED_LATER = []  # [frames left, the controller that lost its HUD by mistake]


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
    elif action == "hide_hud_leaky":
        # planted: the server tells both clients, then gives the wrong one its HUD back a moment later
        for state_ in unreal.GameplayStatics.get_game_state(world).get_editor_property("player_array"):
            other = state_.get_player_controller()
            if other != pc:
                other.client_set_hud(None)
                if state_.get_player_name() == args["wrong"]:
                    FIXED_LATER.append([10, other])
    elif action == "show_hud":
        for state_ in unreal.GameplayStatics.get_game_state(world).get_editor_property("player_array"):
            other = state_.get_player_controller()
            if other != pc and state_.get_player_name() != args["not"]:
                other.client_set_hud(unreal.HUD)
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
    if role == "host":
        for entry in list(FIXED_LATER):
            entry[0] -= 1
            if entry[0] <= 0:
                entry[1].client_set_hud(unreal.HUD)
                FIXED_LATER.remove(entry)
    pc = unreal.GameplayStatics.get_player_controller(world, 0)
    return {"has_hud": bool(pc.get_hud()), "painted": box(world).actor_has_tag("Painted")}
