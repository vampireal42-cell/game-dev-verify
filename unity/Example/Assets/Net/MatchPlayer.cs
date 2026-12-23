using System.Linq;
using Unity.Collections;
using Unity.Netcode;
using UnityEngine;

/// <summary>A player of the example match. The server names it.</summary>
public class MatchPlayer : NetworkBehaviour
{
    public NetworkVariable<FixedString32Bytes> playerName = new NetworkVariable<FixedString32Bytes>("Runner");

    public static MatchPlayer[] All() => FindObjectsByType<MatchPlayer>(FindObjectsSortMode.None).OrderBy(r => r.OwnerClientId).ToArray();

    public override void OnNetworkSpawn() => transform.position = new Vector3(OwnerClientId * 2f, 0, 0);
}
