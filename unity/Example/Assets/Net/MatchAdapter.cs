using System;
using System.Collections.Generic;
using System.Linq;
using Unity.Netcode;
using UnityEngine;

/// <summary>What each peer can do in the example match, for verify/multiplayer.json and verify/dedicated.json.</summary>
public class MatchAdapter
{
    static Match Match => UnityEngine.Object.FindAnyObjectByType<Match>();
    static MatchDoor Door => UnityEngine.Object.FindAnyObjectByType<MatchDoor>();

    public void Step(string action, Dictionary<string, object> args)
    {
        switch (action)
        {
            case "open_door": Door.Open(); break;
            case "force_open": Door.open = !Door.open; break;  // a cheat: this peer's copy only
            case "rename": Match.AskNameRpc((string)args["name"]); break;
            case "hide_hud":
                var runner = MatchPlayer.All().First(r => r.playerName.Value.ToString() == (string)args["name"]);
                Match.HideHudRpc(Match.RpcTarget.Single(runner.OwnerClientId, RpcTargetUse.Temp));
                break;
            case "alert": Match.AlertRpc(MatchPlayer.All().First(r => r.playerName.Value.ToString() == (string)args["name"]).OwnerClientId); break;
            case "start_match": Match.painted = true; Match.locked = true; break;
            case "drift": MatchPlayer.All()[0].transform.position += Vector3.right * 12; break;
            case "move_copy": Door.transform.position += Vector3.right * 9; break;
            case "unlock": Door.Open(); Match.NextRoundRpc(1); break;
            case "advance": Door.Move(5); Match.NextRoundRpc(2); break;
            default: throw new ArgumentException("no action " + action);
        }
    }

    public Dictionary<string, object> State() => new Dictionary<string, object>
    {
        ["painted"] = Match.painted, ["hud"] = Match.hud, ["alerted"] = Match.alerted, ["round"] = Match.round, ["open"] = Door.open, ["door_x"] = Door.transform.position.x,
    };
}
