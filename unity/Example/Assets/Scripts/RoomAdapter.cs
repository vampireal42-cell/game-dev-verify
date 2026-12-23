using System;
using System.Collections.Generic;
using System.Linq;

/// <summary>Names the room's own methods for verify/gameplay.json. It holds no rules of its own.</summary>
public class RoomAdapter
{
    static Room Room => UnityEngine.Object.FindAnyObjectByType<Room>();

    public void Step(string action, Dictionary<string, object> args)
    {
        switch (action)
        {
            case "equip": Room.Equip(); break;
            case "open_chest": Room.OpenChest(); break;
            case "loot": Room.Loot(); break;
            case "claim": Room.Claim(); break;
            case "fire":
                Room.Fire(Convert.ToInt32(args["power"]), args.TryGetValue("shots", out var n) ? Convert.ToInt32(n) : 1, args.ContainsKey("armoured"));
                break;
            default: throw new ArgumentException("no action " + action);
        }
    }

    public Dictionary<string, object> State() => new Dictionary<string, object>
    {
        ["ammo"] = Room.ammo, ["items"] = Room.items, ["keys"] = Room.items.Count(i => i == "key"), ["completed"] = Room.completed,
    };
}
