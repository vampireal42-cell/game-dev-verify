using System.Collections.Generic;
using System.Linq;
using Unity.Netcode;
using UnityEngine;

/// <summary>
/// The co-op smoke adapter for the example (game-dev-verify's CoopPeer calls it on every peer): the host spawns boxes
/// and moves them, and every client should see the same. "paint" sets a plain field on the host's copy only: it isn't
/// networked, a desync the smoke is there to catch.
/// </summary>
public class CoopBoxes : MonoBehaviour
{
    public GameObject boxPrefab;

    void Awake()
    {
        // Before the network starts, on every peer. Singleton isn't set until the NetworkManager's own Awake.
        var nm = FindAnyObjectByType<NetworkManager>();
        if (nm != null && boxPrefab != null)
            nm.AddNetworkPrefab(boxPrefab);
        else
            Debug.LogError("CoopBoxes: no NetworkManager or no box prefab to register");
    }

    static List<CoopBox> Boxes() => FindObjectsByType<CoopBox>(FindObjectsSortMode.None).OrderBy(b => b.transform.position.z).ToList();

    public void SmokeStep(string action)
    {
        var nm = NetworkManager.Singleton;
        if (!nm.IsServer) return;
        if (action == "spawn")
        {
            var box = Instantiate(boxPrefab, new Vector3(0, 1, 3 * Boxes().Count), Quaternion.identity);
            box.GetComponent<NetworkObject>().Spawn();
        }
        else if (action == "move")
            foreach (var b in Boxes()) b.transform.position += new Vector3(5, 0, 0);
        else if (action == "paint")
            foreach (var b in Boxes()) b.painted = true;
    }

    public Dictionary<string, object> SmokeState()
    {
        var boxes = Boxes();
        return new Dictionary<string, object>
        {
            ["boxes"] = (double)boxes.Count,
            ["box_x"] = boxes.Select(b => (object)System.Math.Round(b.transform.position.x, 2)).ToList(),
            ["painted"] = (double)boxes.Count(b => b.painted),
        };
    }
}
