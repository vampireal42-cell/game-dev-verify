using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using UnityEngine;
using UnityEngine.AI;

namespace GameDevVerify
{
    /// <summary>
    /// gv-unity bot CONFIG: plays the level with the real controls, heading for each goal in turn. A NavMesh is
    /// baked in memory from the colliders when the run starts; the bot pushes the move stick along the path, and
    /// presses jump when it's blocked or the path climbs.
    ///   bot_stuck    no closer to a goal for stuck_seconds: says where it stopped           FAIL
    ///   bot_timeout  goals left when timeout_seconds ran out                                FAIL
    ///   bot_error    an error logged while it played                                        FAIL
    ///   bot_missing  no goal or no body found                                               FAIL
    /// A stuck bot hasn't proven the goal can't be reached: check the level with gv-unity level (reach).
    /// "effects": {"Goal_Door": [{"object": "Door", "property": "position.y", "equals": 3}], "Coin": [{"object": "Player",
    /// "property": "PlayerScore.coins"}]}, "effect_seconds": 1: what reaching a goal should change. Read when the bot
    /// sets off for the goal and effect_seconds after it arrives; unchanged (or not "equals") is bot_no_effect, FAIL.
    /// property: position, position.x/y/z, active, or Component.member (a field or property, by reflection).
    /// The route is saved as a replay in reports/gv/bot/.
    /// "runs": [{"name": "level_1", "scene": "Assets/Scenes/Level_1.unity", "goals": ["Coin_5", "Goal_Exit"]}, ...]: several
    /// runs in one config (every level of a game), each with its own keys over the shared ones. Goals are played in
    /// the order listed (names matching one prefix, by name).
    /// Platformer extras: "jump_hold": 0.3 (seconds jump is held: long enough for the game's full jump),
    /// "hazards": ["Hazards", "Enemies"] (objects whose colliders hurt: spikes, enemies; their
    /// rectangles are jumped like gaps, seen up to three reaches ahead), "movers": ["Movers"] (moving platforms that
    /// close gaps: at a gap with one nearby the bot waits until it closes the gap, walks on, rides it and walks off).
    /// "mode": "platformer": a side-on 2D game (x right, y up; Rigidbody2D and Collider2D). No NavMesh: the bot pushes
    /// the stick left or right toward the goal and holds jump (0.3 s) when it's on the ground and blocked, the goal is
    /// above and near, or there's no floor a step ahead; with no progress for half the stuck time it backs off.
    /// Config: {"scene": ..., "body": "Player", "goals": ["Goal_"] (names, or prefixes ending in _), "reach": 1.0,
    ///          "move": "&lt;Gamepad&gt;/leftStick", "jump": "&lt;Gamepad&gt;/buttonSouth", "camera_relative": false,
    ///          "stuck_seconds": 4, "timeout_seconds": 60, "agent": {"radius": 0.3, "height": 2, "climb": 0.25, "slope": 45}}
    /// </summary>
    class BotCheck : IPlayCheck
    {
        readonly Dictionary<string, object> config;
        readonly List<Dictionary<string, object>> runs;

        public BotCheck(string[] args, Dictionary<string, object> config)
        {
            this.config = config;
            runs = Gv.Objects(config, "runs");
            if (runs.Count == 0) runs = new List<Dictionary<string, object>> { new Dictionary<string, object>() };
        }

        public int Runs => runs.Count;

        /// <summary>Run `i`'s config: the shared keys, with the run's own over them.</summary>
        Dictionary<string, object> Cfg(int i)
        {
            var merged = new Dictionary<string, object>(config);
            merged.Remove("runs");
            foreach (var kv in runs[i]) merged[kv.Key] = kv.Value;
            return merged;
        }

        string RunName(int i)
        {
            var c = Cfg(i);
            return c.TryGetValue("name", out var n) && n is string ns ? ns : Path.GetFileNameWithoutExtension(c.TryGetValue("scene", out var sc) ? sc as string ?? "scene" : "scene");
        }

        public PlayPlan Plan(int run)
        {
            var c = Cfg(run);
            var p = Play.Plan(c, (int)Gv.Number(c, "seed", 1));
            p.StopOnError = false;
            p.Frames = (int)(Gv.Number(c, "timeout_seconds", 60) * 60);
            string body = c.TryGetValue("body", out var b) ? b as string : "Player";
            if (!p.Track.Contains(body)) p.Track.Add(body);
            string move = c.TryGetValue("move", out var m) ? m as string : "<Gamepad>/leftStick";
            string jump = c.TryGetValue("jump", out var j) ? j as string : "<Gamepad>/buttonSouth";
            bool cameraRelative = c.TryGetValue("camera_relative", out var cr) && cr is bool crb && crb;
            bool platformer = c.TryGetValue("mode", out var md) && md as string == "platformer";
            int escape = 0, escapeDir = 1, waited = 0, jumpHold = (int)(Gv.Number(c, "jump_hold", 0.3) * 60);
            var hazards = Gv.Strings(c, "hazards").ToList();
            var movers = Gv.Strings(c, "movers").ToList();
            float reach = (float)Gv.Number(c, "reach", 1.0), climb = (float)Gv.Number(Gv.Object(c, "agent"), "climb", 0.25);
            int stuckFrames = (int)(Gv.Number(c, "stuck_seconds", 4) * 60);
            var goalNames = Gv.Strings(c, "goals").DefaultIfEmpty("Goal_").ToList();

            GameObject player = null;
            List<Transform> goals = null;
            var results = new List<object>();
            int at = 0, bestFrame = 0, jumpUntil = -1, lastPathFrame = -100;
            float best = float.MaxValue;
            Vector3[] corners = new Vector3[0];
            var recent = new Queue<Vector3>();
            bool jumping = false;
            var effects = Gv.Object(c, "effects");
            List<Dictionary<string, object>> watches = new List<Dictionary<string, object>>(), pending = null;
            List<object> baseline = new List<object>();
            int legOf = -1, pendingUntil = 0;
            Vector2 lastStick = new Vector2(9, 9);
            p.Steer = s =>
            {
                if (goals == null)
                {
                    player = GameObject.Find(body);
                    var all = UnityEngine.Object.FindObjectsByType<Transform>(FindObjectsInactive.Exclude, FindObjectsSortMode.None);
                    goals = goalNames.SelectMany(g => all.Where(t => g.EndsWith("_") ? t.name.StartsWith(g) : t.name == g).OrderBy(t => t.name)).Distinct().ToList();
                    if (player == null || goals.Count == 0)
                    {
                        s.Extra["missing"] = player == null ? $"no object called {body} (set \"body\")" : $"no goal called {string.Join(" or ", goalNames)} (set \"goals\")";
                        s.Done = true;
                        return;
                    }
                    if (!platformer) LevelCheck.Bake(Gv.Object(c, "agent"), -1);
                }
                if (at >= goals.Count)
                {
                    s.Done = true;
                    return;
                }
                if (pending != null)
                {
                    if (s.Frame < pendingUntil) return;
                    var checks = new List<object>();
                    for (int i = 0; i < pending.Count; i++)
                        checks.Add(new Dictionary<string, object> { ["watch"] = pending[i], ["before"] = baseline[i], ["after"] = Watch(pending[i]) });
                    ((Dictionary<string, object>)results[results.Count - 1])["effects"] = checks;
                    pending = null;
                    at++;
                }
                if (at >= goals.Count)
                {
                    s.Done = true;
                    return;
                }
                var goal = goals[at];
                if (legOf != at)
                {
                    legOf = at;
                    watches = Gv.Objects(effects, goal.name);
                    baseline = watches.Select(Watch).ToList();
                }
                Vector3 pos = player.transform.position;
                float dist = platformer ? Vector2.Distance(pos, goal.position)
                    : Vector3.Distance(Flat(pos), Flat(goal.position)) + Mathf.Max(0, goal.position.y - pos.y - climb);
                void Next(string outcome)
                {
                    results.Add(new Dictionary<string, object>
                    {
                        ["goal"] = goal.name, ["outcome"] = outcome, ["frame"] = s.Frame, ["at"] = new List<object> { (double)pos.x, (double)pos.y, (double)pos.z },
                        ["left"] = (double)dist,
                    });
                    s.Extra["goals"] = results;
                    if (outcome == "reached" && watches.Count > 0)
                    {
                        pending = watches;
                        pendingUntil = s.Frame + (int)(Gv.Number(c, "effect_seconds", 1.0) * 60);
                        s.Set(move, new List<object> { 0.0, 0.0 });
                        lastStick = Vector2.zero;
                    }
                    else at++;
                    best = float.MaxValue;
                    bestFrame = s.Frame;
                    lastPathFrame = -100;
                }
                if (dist <= reach)
                {
                    Next("reached");
                    return;
                }
                if (dist < best - 0.25f)
                {
                    best = dist;
                    bestFrame = s.Frame;
                }
                else if (s.Frame - bestFrame > stuckFrames)
                {
                    Next("stuck");
                    return;
                }
                if (platformer)
                {
                    if (SteerPlatformer(s, player, goal.position, reach, move, jump, recent, ref lastStick, ref jumpUntil, ref jumping,
                        ref escape, ref escapeDir, s.Frame - bestFrame, stuckFrames, hazards, movers, ref waited, jumpHold))
                        bestFrame = s.Frame;  // waiting for a moving platform isn't being stuck
                    return;
                }
                if (s.Frame - lastPathFrame >= 15)
                {
                    lastPathFrame = s.Frame;
                    var path = new NavMeshPath();
                    if (NavMesh.SamplePosition(pos, out var from, 2f, NavMesh.AllAreas) && NavMesh.SamplePosition(goal.position, out var to, 3f, NavMesh.AllAreas))
                        NavMesh.CalculatePath(from.position, to.position, NavMesh.AllAreas, path);
                    corners = path.corners.Length > 0 ? path.corners : new[] { goal.position };
                    if (path.status != NavMeshPathStatus.PathComplete) corners = corners.Concat(new[] { goal.position }).ToArray();
                }
                Vector3 target = corners.FirstOrDefault(k => Vector3.Distance(Flat(k), Flat(pos)) > 0.4f);
                if (target == default) target = goal.position;
                Vector3 dir = Flat(target) - Flat(pos);
                if (cameraRelative && Camera.main != null)
                    dir = Quaternion.Euler(0, -Camera.main.transform.eulerAngles.y, 0) * dir;
                Vector2 stick = new Vector2(dir.x, dir.z).normalized;
                // Only changes are sent (and saved in the route): a turn of more than about 3 degrees.
                if (Vector2.Distance(stick, lastStick) > 0.05f)
                {
                    lastStick = stick;
                    s.Set(move, new List<object> { Math.Round(stick.x, 3), Math.Round(stick.y, 3) });
                }
                // Jump when barely moving for half a second while pushing, or the next corner is a step up.
                recent.Enqueue(pos);
                if (recent.Count > 30) recent.Dequeue();
                bool blocked = recent.Count == 30 && Vector3.Distance(Flat(recent.Peek()), Flat(pos)) < 0.3f;
                bool climbs = target.y > pos.y + climb + 0.3f;
                if (!string.IsNullOrEmpty(jump) && !jumping && (blocked || climbs) && s.Frame > jumpUntil + 20)
                {
                    s.Set(jump, 1.0);
                    jumping = true;
                    jumpUntil = s.Frame + 6;
                }
                else if (jumping && s.Frame >= jumpUntil)
                {
                    s.Set(jump, 0.0);
                    jumping = false;
                }
            };
            return p;
        }

        static Vector3 Flat(Vector3 v) => new Vector3(v.x, 0, v.z);

        /// <summary>Godot's platformer bot, in Unity: left or right toward the goal; jump when it's needed; wait at a gap a
        /// moving platform crosses. Returns true while it waits.</summary>
        static bool SteerPlatformer(PlaySession s, GameObject player, Vector3 goal, float reach, string move, string jump, Queue<Vector3> recent,
            ref Vector2 lastStick, ref int jumpUntil, ref bool jumping, ref int escape, ref int escapeDir, int sinceBest, int stuckFrames,
            List<string> hazards, List<string> movers, ref int waited, int jumpHold)
        {
            Vector3 pos = player.transform.position;
            float dx = goal.x - pos.x;
            int dir = Mathf.Abs(dx) > reach * 0.3f ? (int)Mathf.Sign(dx) : 0;
            int half = Math.Max(1, stuckFrames / 2);
            if (escape == 0 && sinceBest >= half && sinceBest % half == 0)
            {
                escape = 24;
                escapeDir = -escapeDir;
            }
            if (escape > 0)
            {
                dir = dir == 0 ? escapeDir : -dir;
                escape--;
            }
            bool onGround = OnGround2D(player);
            bool gap = dir != 0 && onGround && !jumping && GapAhead2D(player, dir, reach, hazards);
            bool wait = gap && escape == 0 && movers.Count > 0 && waited < 15 * 60 && MoverNear2D(player, dir, reach, movers);
            waited = wait ? waited + 1 : (gap ? waited : 0);
            var stick = new Vector2(wait ? 0 : dir, 0);
            if (stick != lastStick)
            {
                lastStick = stick;
                s.Set(move, new List<object> { (double)stick.x, 0.0 });
            }
            recent.Enqueue(pos);
            if (recent.Count > 12) recent.Dequeue();
            if (wait)
            {
                recent.Clear();  // standing still on purpose: not blocked when the way opens
                return true;
            }
            bool blocked = recent.Count == 12 && Vector2.Distance(recent.Peek(), pos) < reach * 0.1f;
            if (string.IsNullOrEmpty(jump)) return false;
            if (jumping)
            {
                if (s.Frame >= jumpUntil)
                {
                    s.Set(jump, 0.0);
                    jumping = false;
                }
                return false;
            }
            bool wantsUp = goal.y > pos.y + reach && Mathf.Abs(dx) < reach * 4f;
            if (onGround && (blocked || wantsUp || gap))
            {
                s.Set(jump, 1.0);
                jumping = true;
                jumpUntil = s.Frame + jumpHold;
            }
            return false;
        }

        static bool OnGround2D(GameObject player)
        {
#if GV_PHYSICS2D
            var col = player.GetComponent<Collider2D>();
            if (col == null) return true;
            var b = col.bounds;
            foreach (float x in new[] { b.min.x + 0.02f, b.center.x, b.max.x - 0.02f })
                foreach (var hit in Physics2D.RaycastAll(new Vector2(x, b.min.y + 0.02f), Vector2.down, 0.08f))
                    if (hit.collider != null && !hit.collider.isTrigger && hit.collider.attachedRigidbody != col.attachedRigidbody) return true;
            return false;
#else
            return true;
#endif
        }

        /// <summary>No floor a step ahead, or something harmful ("hazards") on the way there: a gap to jump.</summary>
        static bool GapAhead2D(GameObject player, int dir, float reach, List<string> hazards)
        {
#if GV_PHYSICS2D
            var col = player.GetComponent<Collider2D>();
            if (col == null) return false;
            var b = col.bounds;
            // From the middle, as Godot's bot: a drop deeper than about six reaches below the middle is a gap to jump.
            var from = new Vector2(b.center.x + dir * reach * 1.5f, b.center.y);
            float floor = float.NaN;
            foreach (var hit in Physics2D.RaycastAll(from, Vector2.down, reach * 6f))
                if (hit.collider != null && !hit.collider.isTrigger && hit.collider.attachedRigidbody != col.attachedRigidbody && !IsUnder(hit.collider, hazards))
                {
                    floor = hit.point.y;
                    break;
                }
            if (float.IsNaN(floor)) return true;
            // The stretch ahead (up to 3 reaches), from the player's middle down to that floor: anything harmful there
            // (spikes, an enemy walking this way) is a gap to jump.
            float x0 = b.center.x + dir * reach * 0.5f, x1 = b.center.x + dir * reach * 3f;
            var ahead = new Rect(Mathf.Min(x0, x1), floor - reach, Mathf.Abs(x1 - x0), b.center.y + reach - (floor - reach));
            return Rects2D(hazards).Any(r => r.Overlaps(ahead));
#else
            return false;
#endif
        }

        /// <summary>A moving platform ("movers") within 12 reaches ahead, or under the player, at about its height.</summary>
        static bool MoverNear2D(GameObject player, int dir, float reach, List<string> movers)
        {
            var p = player.transform.position;
            float span = reach * 12f;
            var ahead = new Rect(dir > 0 ? p.x - reach : p.x - span, p.y - reach * 5f, span + reach, reach * 10f);
            return Rects2D(movers).Any(r => r.Overlaps(ahead));
        }

        /// <summary>World rectangles of the enabled colliders under the named objects (an object's name, or a path).</summary>
        static List<Rect> Rects2D(List<string> names)
        {
            var o = new List<Rect>();
#if GV_PHYSICS2D
            foreach (var name in names)
            {
                var go = GameObject.Find(name);
                if (go == null) continue;
                foreach (var c in go.GetComponentsInChildren<Collider2D>())
                    if (c.enabled) o.Add(new Rect(c.bounds.min, c.bounds.size));
            }
#endif
            return o;
        }

#if GV_PHYSICS2D
        static bool IsUnder(Collider2D c, List<string> names) =>
            names.Any(n => { var go = GameObject.Find(n); return go != null && c.transform.IsChildOf(go.transform); });
#endif

        /// <summary>The watched value now, as JSON: a number, a bool, a string or null (object or member gone).</summary>
        public static object Watch(Dictionary<string, object> w)
        {
            var go = GameObject.Find(w.TryGetValue("object", out var o) ? o as string ?? "" : "");
            string prop = w.TryGetValue("property", out var pv) ? pv as string ?? "" : "";
            if (go == null) return null;
            var t = go.transform;
            switch (prop)
            {
                case "active": return go.activeInHierarchy;
                case "position": return new List<object> { Math.Round(t.position.x, 3), Math.Round(t.position.y, 3), Math.Round(t.position.z, 3) };
                case "position.x": return Math.Round(t.position.x, 3);
                case "position.y": return Math.Round(t.position.y, 3);
                case "position.z": return Math.Round(t.position.z, 3);
            }
            int dot = prop.IndexOf('.');
            if (dot < 0) return null;
            var comp = go.GetComponents<Component>().FirstOrDefault(k => k != null && k.GetType().Name == prop.Substring(0, dot));
            if (comp == null) return null;
            string member = prop.Substring(dot + 1);
            const System.Reflection.BindingFlags all = System.Reflection.BindingFlags.Instance | System.Reflection.BindingFlags.Public | System.Reflection.BindingFlags.NonPublic;
            object v = comp.GetType().GetField(member, all)?.GetValue(comp) ?? comp.GetType().GetProperty(member, all)?.GetValue(comp);
            if (v is float f) return Math.Round(f, 4);
            if (v is double d) return Math.Round(d, 4);
            if (v is int i) return (double)i;
            if (v is bool b) return b;
            return v?.ToString();
        }

        static bool Same(object a, object b)
        {
            if (a is double x && b is double y) return Math.Abs(x - y) < 1e-4;
            if (a is List<object> la && b is List<object> lb) return la.Count == lb.Count && la.Zip(lb, Same).All(k => k);
            if (a != null && b != null && (a is double || b is double)) return double.TryParse(a.ToString(), out var p) && double.TryParse(b.ToString(), out var q) && Math.Abs(p - q) < 1e-4;
            return Equals(a, b);
        }

        public Result Finish(List<Dictionary<string, object>> results)
        {
            if (results.Count == 1) return FinishRun(0, results[0], "");
            var r = new Result();
            int frames = 0, played = 0;
            for (int i = 0; i < results.Count; i++)
            {
                var one = FinishRun(i, results[i], RunName(i) + ": ");
                r.Count += one.Count;
                r.Findings.AddRange(one.Findings);
                r.Lines.AddRange(one.Lines.Select(l => $"{RunName(i),-12} {l}"));
                frames += Convert.ToInt32(results[i]["frames"]);
                played += one.Lines.Count - 1;
            }
            r.LookedAt = $"Played {results.Count} runs towards {played} goal(s) in {frames / 60.0:0.0} s of game time.";
            return r;
        }

        Result FinishRun(int index, Dictionary<string, object> run, string label)
        {
            var c = Cfg(index);
            var r = new Result();
            var extra = run.TryGetValue("extra", out var e) ? e as Dictionary<string, object> : new Dictionary<string, object>();
            if (extra.TryGetValue("missing", out var missing))
            {
                r.Count = 1;
                r.Findings.Add(new Finding("bot_missing", Finding.Fail, "", label + missing as string));
                r.LookedAt = "Found nothing to play towards.";
                return r;
            }
            string scene = runs.Count > 1 ? RunName(index) : Path.GetFileNameWithoutExtension(run["scene"] as string ?? "scene");
            string route = Play.SaveReplay($"reports/gv/bot/{scene}.json", run);
            var goals = Play.Dicts(extra, "goals");
            foreach (var g in goals)
            {
                r.Count++;
                var pos = Play.V(g["at"]);
                double seconds = Convert.ToDouble(g["frame"]) / 60.0;
                r.Lines.Add($"{g["goal"],-20} {g["outcome"],-8} after {seconds:0.0} s");
                if ((string)g["outcome"] == "stuck")
                    r.Findings.Add(new Finding("bot_stuck", Finding.Fail, "layout",
                        $"{label}{g["goal"]}: the bot got no closer for {Gv.Number(c, "stuck_seconds", 4):0} s; it stopped at ({pos.x:0.#}, {pos.y:0.#}, {pos.z:0.#}), {Convert.ToDouble(g["left"]):0.#} m away (blocked, or no way there? check gv-unity level)").On(g["goal"] as string));
                foreach (var fx in g.TryGetValue("effects", out var ev) && ev is List<object> el ? el.OfType<Dictionary<string, object>>() : Enumerable.Empty<Dictionary<string, object>>())
                {
                    var w = (Dictionary<string, object>)fx["watch"];
                    string watched = $"{w["object"]}.{w["property"]}";
                    if (w.TryGetValue("equals", out var want))
                    {
                        if (!Same(fx["after"], want is long l ? (double)l : want))
                            r.Findings.Add(new Finding("bot_no_effect", Finding.Fail, "gameplay", $"{label}reached {g["goal"]}, but {watched} is {Json.Write(fx["after"]).Trim()}, wanted {Json.Write(want).Trim()}").On(g["goal"] as string));
                    }
                    else if (Same(fx["before"], fx["after"]))
                        r.Findings.Add(new Finding("bot_no_effect", Finding.Fail, "gameplay", $"{label}reached {g["goal"]}, but {watched} didn't change (still {Json.Write(fx["after"]).Trim()} {Gv.Number(c, "effect_seconds", 1.0):0.#} s later): the goal does nothing").On(g["goal"] as string));
                }
            }
            if (goals.Count == 0 || Convert.ToInt32(run["frames"]) >= (int)(Gv.Number(c, "timeout_seconds", 60) * 60))
            {
                r.Count++;
                r.Findings.Add(new Finding("bot_timeout", Finding.Fail, "layout", $"{label}{Gv.Number(c, "timeout_seconds", 60):0} s ran out with goals left (after {goals.Count} goal(s))"));
            }
            foreach (var err in Play.Dicts(run, "errors").Take(3))
                r.Findings.Add(new Finding("bot_error", Finding.Fail, "code", Play.Error(err)).On(err["where"] as string));
            r.Lines.Add($"route: {route} (gv-unity replay plays it again)");
            r.LookedAt = $"Played towards {goals.Count} goal(s) in {Convert.ToInt32(run["frames"]) / 60.0:0.0} s of game time.";
            return r;
        }
    }
}
