"""The co-op smoke adapter for the example (see gv_unreal/coop.py). L_Coop holds a box tagged GV_Box that
replicates with its movement and starts hidden. Python can't spawn actors into a play world, so "spawn" shows the
box (its hidden flag replicates); a game's adapter would call the Blueprint function that spawns instead
(actor.call_method("SpawnThing")). "move" moves it: every client should see it move. "paint" tags the host's
copy: tags don't replicate, a desync the smoke is there to catch."""
import unreal

TAG = "GV_Box"


def all_boxes(world):
    return sorted(unreal.GameplayStatics.get_all_actors_with_tag(world, TAG), key=lambda a: a.get_actor_label())


def shown(world):
    return [b for b in all_boxes(world) if not b.get_editor_property("hidden")]


def step(world, role, index, action, args):
    if role != "host":
        return
    if action == "spawn":
        for b in all_boxes(world):
            b.set_actor_hidden_in_game(False)
    elif action == "move":
        for b in shown(world):
            b.set_actor_location(b.get_actor_location() + unreal.Vector(500, 0, 0), False, False)
    elif action == "paint":
        for b in shown(world):
            b.set_editor_property("tags", [TAG, "Painted"])


def state(world, role, index):
    gs = unreal.GameplayStatics.get_game_state(world)
    found = shown(world)
    return {"players": len(list(gs.get_editor_property("player_array"))) if gs else 0,
            "boxes": len(found),
            "box_x": [round(b.get_actor_location().x / 100, 2) for b in found],
            "painted": sum(1 for b in found if "Painted" in [str(t) for t in b.get_editor_property("tags")])}
