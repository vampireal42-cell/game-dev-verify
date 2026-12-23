using System;
using System.Collections.Generic;
using UnityEngine;

/// <summary>Sets up each encounter in verify/ai.json: most break the sentry on purpose. "blink": the frame on which the
/// player's health can't be read, so nobody knows whether a hit landed.</summary>
public class SentryAdapter
{
    int blink = -1, now;

    public void Tick(int frame) => now = frame;

    public Dictionary<string, object> State() => now == blink ? new Dictionary<string, object>()
        : new Dictionary<string, object> { ["player_health"] = GameObject.Find("Player").GetComponent<RoomGuard>().health };

    public void Setup(Dictionary<string, object> args)
    {
        var sentry = UnityEngine.Object.FindAnyObjectByType<Sentry>();
        if (args.TryGetValue("speed", out var speed)) sentry.speed = Convert.ToSingle(speed);
        if (args.TryGetValue("sight", out var sight)) sentry.sight = Convert.ToSingle(sight);
        if (args.TryGetValue("reach", out var reach)) sentry.reach = Convert.ToSingle(reach);
        if (args.TryGetValue("state", out var state)) sentry.state = Enum.Parse<Sentry.Mood>((string)state);
        if (args.TryGetValue("blink", out var at)) blink = Convert.ToInt32(at);
        if (args.ContainsKey("pen")) GameObject.Find("Player").transform.position = new Vector3(0, 0, 16);
    }
}
