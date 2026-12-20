"""Tiny sample game for L_Save. These rules belong to the example, never to the verifier.
Game tracks the opponent's health and the player's gold. Chest_1 holds the key.
Each PIE run gets its own module. A project's adapter would call its existing game functions.
"""
import unreal

from gv_unreal import save

ammo = 0
items = []
completed = False


def step(world, action, args):
    global ammo, completed
    if action == "equip":
        ammo = 3
        save.write(world, "Game:Health", 100.0)
        save.write(world, "Game:Gold", 0)
    elif action == "fire":
        shots = min(ammo, args.get("shots", 1))
        if shots:
            ammo -= 1  # planted: a burst pays for only one shot
            target = save.find(world, "Game")
            pawn = unreal.GameplayStatics.get_player_pawn(world, 0)
            damage = unreal.GameplayStatics.apply_damage(target, shots * args["power"], pawn.get_controller(), pawn, unreal.DamageType)
            # Planted: armour should halve damage.
            save.write(world, "Game:Health", max(0.0, save.read(world, "Game:Health") - damage))
    elif action == "open":
        if save.read(world, "Game:Health") <= 0:
            save.write(world, "Chest_1:Opened", True)
    elif action == "loot":
        if save.read(world, "Chest_1:Opened"):
            items.append("key")  # planted: the same chest can be looted repeatedly
    elif action == "claim":
        if "key" in items:
            completed = True
            save.write(world, "Game:Gold", save.read(world, "Game:Gold") + 10)  # planted: pays again
    else:
        raise ValueError("unknown action %s" % action)


def state(world):
    return {"ammo": ammo, "items": items, "keys": items.count("key"), "completed": completed}
