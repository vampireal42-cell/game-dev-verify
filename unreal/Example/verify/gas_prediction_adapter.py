"""Only install the replicated example component. The client receives its grants over the network."""
import unreal


def setup(server_pawn):
    if not unreal.GVPredictionSample.grant_sample_abilities(server_pawn):
        raise ValueError("could not grant sample abilities to the remote player's pawn")
