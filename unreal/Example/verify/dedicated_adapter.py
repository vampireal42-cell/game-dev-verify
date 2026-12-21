"""L_Coop replicates visibility and movement. The deliberately broken round counter uses local tags."""
import unreal


def box(world):
    actor, = unreal.GameplayStatics.get_all_actors_with_tag(world, "GV_Box")
    return actor


def step(world, role, index, action, args):
    actor = box(world)
    if action == "unlock":
        actor.set_actor_hidden_in_game(False)
        actor.set_editor_property("tags", ["GV_Box", "Round1"])
    elif action == "advance":
        actor.set_actor_location(actor.get_actor_location() + unreal.Vector(500, 0, 0), False, False)
        actor.set_editor_property("tags", ["GV_Box", "Round2"])
    else:
        raise ValueError(action)


def state(world, role, index):
    actor = box(world)
    tags = [str(t) for t in actor.get_editor_property("tags")]
    return {"visible": not actor.get_editor_property("hidden"),
            "x_metres": round(actor.get_actor_location().x / 100, 2),
            "round": 2 if "Round2" in tags else 1 if "Round1" in tags else 0}
