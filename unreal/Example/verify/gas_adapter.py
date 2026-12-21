"""Install the sample caster on a fresh play pawn. All observations come from GAS."""
import unreal


def step(world, action, args):
    pawn = unreal.GameplayStatics.get_player_pawn(world, 0)
    if action != "setup" or not unreal.GVAbilitySample.setup_caster(pawn):
        raise ValueError("could not set up sample abilities")
