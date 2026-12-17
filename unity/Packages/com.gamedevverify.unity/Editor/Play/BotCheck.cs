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
    /// The route is saved as a replay in reports/gv/bot/.
    /// Config: {"scene": ..., "body": "Player", "goals": ["Goal_"] (names, or prefixes ending in _), "reach": 1.0,
    ///          "move": "&lt;Gamepad&gt;/leftStick", "jump": "&lt;Gamepad&gt;/buttonSouth", "camera_relative": false,
    ///          "stuck_seconds": 4, "timeout_seconds": 60, "agent": {"radius": 0.3, "height": 2, "climb": 0.25, "slope": 45}}
    /// </summary>
    class BotCheck : IPlayCheck
    {
        readonly Dictionary<string, object> c;

        public BotCheck(string[] args, Dictionary<string, object> config) => c = config;

        public int Runs => 1;

        public PlayPlan Plan(int run)
        {
            var p = Play.Plan(c, (int)Gv.Number(c, "seed", 1));
            p.StopOnError = false;
            p.Frames = (int)(Gv.Number(c, "timeout_seconds", 60) * 60);
            string body = c.TryGetValue("body", out var b) ? b as string : "Player";
            if (!p.Track.Contains(body)) p.Track.Add(body);
            string move = c.TryGetValue("move", out var m) ? m as string : "<Gamepad>/leftStick";
            string jump = c.TryGetValue("jump", out var j) ? j as string : "<Gamepad>/buttonSouth";
            bool cameraRelative = c.TryGetValue("camera_relative", out var cr) && cr is bool crb && crb;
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
            Vector2 lastStick = new Vector2(9, 9);
            p.Steer = s =>
            {
                if (goals == null)
                {
                    player = GameObject.Find(body);
                    goals = UnityEngine.Object.FindObjectsByType<Transform>(FindObjectsInactive.Exclude, FindObjectsSortMode.None)
                        .Where(t => goalNames.Any(g => g.EndsWith("_") ? t.name.StartsWith(g) : t.name == g)).OrderBy(t => t.name).ToList();
                    if (player == null || goals.Count == 0)
                    {
                        s.Extra["missing"] = player == null ? $"no object called {body} (set \"body\")" : $"no goal called {string.Join(" or ", goalNames)} (set \"goals\")";
                        s.Done = true;
                        return;
                    }
                    LevelCheck.Bake(Gv.Object(c, "agent"), -1);
                }
                if (at >= goals.Count)
                {
                    s.Done = true;
                    return;
                }
                var goal = goals[at];
                Vector3 pos = player.transform.position;
                float dist = Vector3.Distance(Flat(pos), Flat(goal.position)) + Mathf.Max(0, goal.position.y - pos.y - climb);
                void Next(string outcome)
                {
                    results.Add(new Dictionary<string, object>
                    {
                        ["goal"] = goal.name, ["outcome"] = outcome, ["frame"] = s.Frame, ["at"] = new List<object> { (double)pos.x, (double)pos.y, (double)pos.z },
                        ["left"] = (double)dist,
                    });
                    s.Extra["goals"] = results;
                    at++;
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

        public Result Finish(List<Dictionary<string, object>> runs)
        {
            var r = new Result();
            var run = runs[0];
            var extra = run.TryGetValue("extra", out var e) ? e as Dictionary<string, object> : new Dictionary<string, object>();
            if (extra.TryGetValue("missing", out var missing))
            {
                r.Count = 1;
                r.Findings.Add(new Finding("bot_missing", Finding.Fail, "", missing as string));
                r.LookedAt = "Found nothing to play towards.";
                return r;
            }
            string scene = Path.GetFileNameWithoutExtension(run["scene"] as string ?? "scene");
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
                        $"{g["goal"]}: the bot got no closer for {Gv.Number(c, "stuck_seconds", 4):0} s; it stopped at ({pos.x:0.#}, {pos.y:0.#}, {pos.z:0.#}), {Convert.ToDouble(g["left"]):0.#} m away (blocked, or no way there? check gv-unity level)").On(g["goal"] as string));
            }
            if (goals.Count == 0 || Convert.ToInt32(run["frames"]) >= (int)(Gv.Number(c, "timeout_seconds", 60) * 60))
            {
                r.Count++;
                r.Findings.Add(new Finding("bot_timeout", Finding.Fail, "layout", $"{Gv.Number(c, "timeout_seconds", 60):0} s ran out with goals left (after {goals.Count} goal(s))"));
            }
            foreach (var err in Play.Dicts(run, "errors").Take(3))
                r.Findings.Add(new Finding("bot_error", Finding.Fail, "code", Play.Error(err)).On(err["where"] as string));
            r.Lines.Add($"route: {route} (gv-unity replay plays it again)");
            r.LookedAt = $"Played towards {goals.Count} goal(s) in {Convert.ToInt32(run["frames"]) / 60.0:0.0} s of game time.";
            return r;
        }
    }
}
