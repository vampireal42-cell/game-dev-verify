using System.Collections;
using System.Linq;
using Unity.Collections;
using Unity.Netcode;

/// <summary>
/// A tiny networked game for the multiplayer and dedicated checks: a runner per player, and a door every peer can see.
/// Its bugs: an alert for one player reaches everyone for a moment, the paint never replicates, any client can still rename itself after the roster is locked, and the round
/// number reaches only the peers connected when it changed.
/// </summary>
public class Match : NetworkBehaviour
{
    public bool painted, locked, hud = true, alerted;
    public int round;

    /// <summary>A client asks the server for another name.</summary>
    [Rpc(SendTo.Server)]
    public void AskNameRpc(FixedString32Bytes wanted, RpcParams from = default)
    {
        // planted: doesn't look at locked
        var runner = MatchPlayer.All().FirstOrDefault(r => r.OwnerClientId == from.Receive.SenderClientId);
        if (runner != null) runner.playerName.Value = wanted;
    }

    /// <summary>The server tells one client to hide its HUD.</summary>
    [Rpc(SendTo.SpecifiedInParams, InvokePermission = RpcInvokePermission.Server)]
    public void HideHudRpc(RpcParams to = default) => hud = false;

    /// <summary>The server alerts one player.</summary>
    [Rpc(SendTo.NotServer, InvokePermission = RpcInvokePermission.Server)]
    public void AlertRpc(ulong who)
    {
        alerted = true;  // planted: before asking who it's for
        if (who != NetworkManager.LocalClientId) StartCoroutine(CalmDown());
    }

    IEnumerator CalmDown()
    {
        for (int i = 0; i < 3; i++) yield return null;
        alerted = false;
    }

    [Rpc(SendTo.Everyone, InvokePermission = RpcInvokePermission.Server)]
    public void NextRoundRpc(int number) => round = number;  // planted: a client that joins later never hears of it
}
