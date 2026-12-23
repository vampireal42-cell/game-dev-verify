using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.AI;
using UnityEngine.SceneManagement;

namespace GameDevVerify
{
    /// <summary>
    /// Plays a gameplay, travel or ai plan and writes down what it saw, in reports/gv/NAME_seen.json. It judges
    /// nothing: gv-unity checks the config before and judges the file after (core/play_rules.py, shared by every
    /// engine). Keys, calls and adapters: Runtime/Reader.cs. Input is a control path ("&lt;Keyboard&gt;/e"), so the game's
    /// own bindings are tested too.
    /// </summary>
    class ObserveCheck : IPlayCheck
    {
        readonly string name;
        readonly List<Dictionary<string, object>> runs;

        public ObserveCheck(string name, Dictionary<string, object> plan)
        {
            this.name = name;
            runs = name == "travel" ? new List<Dictionary<string, object>> { plan } : Gv.Objects(plan, "runs");
        }

        public int Runs => runs.Count;

        static string Text(Dictionary<string, object> d, string key) => d.TryGetValue(key, out var v) ? v as string ?? "" : "";

        public PlayPlan Plan(int run)
        {
            var c = runs[run];
            var p = new PlayPlan { Scene = Text(c, "scene"), Seed = (int)Gv.Number(c, "seed", 1), StopOnError = false, KillY = float.NegativeInfinity, Every = int.MaxValue, Frames = int.MaxValue };
            int warmup = (int)Gv.Number(c, "warmup_frames", 5);
            Adapter adapter = null;
            IEnumerator<string> play = null;
            p.Steer = s =>
            {
                if (s.Frame < warmup) return;
                try
                {
                    if (play == null)
                    {
                        adapter = Adapter.Make(Text(c, "adapter"), out string why);
                        play = why != null ? Stop(why) : name == "gameplay" ? Gameplay(s, c, adapter) : name == "travel" ? Travel(s, c, adapter) : Ai(s, c, adapter);
                    }
                    // Each step of the player runs to its next frame; a string is why it can't go on.
                    if (play.MoveNext() && play.Current == null) return;
                    s.Extra["error"] = play.Current ?? "";
                }
                catch (Exception e) { s.Extra["error"] = Reader.Root(e); }
                s.Extra["frame"] = s.Frame - warmup;
                s.Done = true;
            };
            return p;
        }

        static IEnumerator<string> Stop(string why) { yield return why; }

        static IEnumerator<string> Gameplay(PlaySession s, Dictionary<string, object> c, Adapter adapter)
        {
            var steps = new List<object>();
            s.Extra["steps"] = steps;
            int start = s.Frame, limit = (int)(Gv.Number(c, "timeout_seconds", 60) * 60);
            foreach (var step in Gv.Objects(c, "steps"))
            {
                var expect = Gv.Objects(step, "expect");
                var before = Reader.ReadAll(expect.Where(e => Text(e, "op") == "delta").Select(e => Text(e, "key")), adapter);
                int wait = (int)Gv.Number(step, "wait_frames", 1);
                string why = null;
                if (step.ContainsKey("input"))
                {
                    string path = Text(step, "input");
                    var value = step.TryGetValue("value", out var v) ? v : 1.0;
                    if (!s.Set(path, value)) { yield return $"no control '{path}' on the keyboard, gamepad or mouse (write a path like <Keyboard>/e)"; yield break; }
                    for (int i = 0; i < (int)Gv.Number(step, "hold_frames", 1); i++) yield return null;
                    s.Set(path, value is List<object> ? new List<object> { 0.0, 0.0 } : (object)0.0);
                    wait++;  // the release reaches the game on the next frame
                }
                else why = step.ContainsKey("call") ? Reader.Call(Text(step, "call")) : adapter.Step(Text(step, "do"), Gv.Object(step, "args"));
                if (why != null) { yield return why; yield break; }
                for (int i = 0; i < wait; i++) yield return null;
                if (s.Frame - start > limit) yield break;
                steps.Add(new Dictionary<string, object> { ["frame"] = s.Frame - start, ["before"] = before, ["after"] = Reader.ReadAll(expect.Select(e => Text(e, "key")), adapter) });
            }
        }

        static IEnumerator<string> Travel(PlaySession s, Dictionary<string, object> c, Adapter adapter)
        {
            var change = Gv.Object(c, "change");
            var steps = new List<object>();
            s.Extra["steps"] = steps;
            s.Extra["initial"] = Reader.ReadAll(change.Keys, adapter);
            foreach (var kv in change)
                if (Reader.Write(kv.Key, kv.Value) is string bad) { yield return bad; yield break; }
            s.Extra["changed"] = Reader.ReadAll(change.Keys, adapter);
            foreach (var step in Gv.Objects(c, "steps"))
            {
                string to = Text(step, "to"), from = SceneManager.GetActiveScene().path;
                if (step.ContainsKey("call"))
                {
                    if (Reader.Call(Text(step, "call")) is string why) { yield return why; yield break; }
                }
                else if (!File.Exists(Path.Combine(Gv.Project, to))) { yield return "no scene " + to; yield break; }
                else EditorSceneManager.LoadSceneInPlayMode(to, new LoadSceneParameters(LoadSceneMode.Single));
                var keys = Gv.Object(step, "expect").Keys.Concat(Gv.Strings(step, "preserve")).ToList();
                var trace = new List<object>();
                steps.Add(new Dictionary<string, object> { ["from"] = from, ["trace"] = trace });
                int frames = (int)Gv.Number(step, "frames", 300), settle = Math.Max(60, (int)Gv.Number(step, "stable_frames", 5)), still = 0;
                string last = null;
                for (int frame = 1; frame <= frames; frame++)
                {
                    yield return null;
                    var now = new Dictionary<string, object> { ["scene"] = SceneManager.GetActiveScene().path, ["player"] = Player(Text(c, "player")), ["values"] = Reader.ReadAll(keys, adapter) };
                    string text = Json.Write(now);
                    still = text == last ? still + 1 : 0;
                    // Note only what changed, and the end; long after arriving nothing changes any more.
                    bool end = frame == frames || (still >= settle && (string)now["scene"] == to);
                    if (text != last || end) { now["frame"] = frame; trace.Add(now); }
                    last = text;
                    if (end) break;
                }
            }
        }

        /// <summary>The player by "tag:Player" or an object path, and its kind: the prefab it came from, else its name.</summary>
        static object Player(string spec)
        {
            if (spec == "") return null;
            var go = spec.StartsWith("tag:") ? GameObject.FindWithTag(spec.Substring(4)) : Reader.Find(spec);
            if (go == null) return null;
            return new Dictionary<string, object> { ["type"] = go.name.Replace("(Clone)", "").Trim() };
        }

        static IEnumerator<string> Ai(PlaySession s, Dictionary<string, object> c, Adapter adapter)
        {
            if (adapter?.Setup(Gv.Object(c, "args")) is string bad) { yield return bad; yield break; }
            GameObject enemy = Reader.Find(Text(c, "enemy")), target = Reader.Find(Text(c, "target"));
            if (enemy == null || target == null || enemy == target) { yield return $"expected two different objects: enemy {Text(c, "enemy")}, target {Text(c, "target")}"; yield break; }
            if (Gv.Object(c, "checks").ContainsKey("pathfinding")) s.Extra["path"] = PathTo(enemy, target);
            var trace = new List<object>();
            s.Extra["trace"] = trace;
            var keys = Gv.Strings(c, "keys").ToList();
            void Note(int frame) => trace.Add(new Dictionary<string, object> { ["frame"] = frame, ["enemy"] = Reader.Plain(enemy.transform.position), ["target"] = Reader.Plain(target.transform.position), ["values"] = Reader.ReadAll(keys, adapter) });
            Note(0);  // the moment before the game runs: damage and distance are counted from it
            for (int frame = 0; frame < (int)Gv.Number(c, "frames", 180); frame++)
            {
                if (adapter?.Tick(frame) is string why) { yield return why; yield break; }
                yield return null;
                if (enemy == null || target == null) { yield return $"the {(enemy == null ? "enemy" : "target")} was destroyed at frame {frame}"; yield break; }
                Note(frame + 1);
            }
        }

        /// <summary>The path Unity gives the enemy to its target, for the enemy's own agent type and areas.</summary>
        static Dictionary<string, object> PathTo(GameObject enemy, GameObject target)
        {
            var filter = new NavMeshQueryFilter { areaMask = NavMesh.AllAreas };
            if (enemy.TryGetComponent<NavMeshAgent>(out var agent)) { filter.agentTypeID = agent.agentTypeID; filter.areaMask = agent.areaMask; }
            var none = new Dictionary<string, object> { ["points"] = 0.0 };
            // An object's origin is often a metre above its floor.
            if (!NavMesh.SamplePosition(enemy.transform.position, out var a, 2, filter) || !NavMesh.SamplePosition(target.transform.position, out var b, 2, filter)) return none;
            var path = new NavMeshPath();
            if (!NavMesh.CalculatePath(a.position, b.position, filter, path) || path.corners.Length == 0) return none;
            Vector3 end = path.corners[path.corners.Length - 1], goal = target.transform.position;
            float gap = Mathf.Abs(end.y - goal.y) < 2 ? new Vector2(end.x - goal.x, end.z - goal.z).magnitude : Vector3.Distance(end, goal);
            return new Dictionary<string, object> { ["points"] = (double)path.corners.Length, ["gap_m"] = (double)gap, ["complete"] = path.status == NavMeshPathStatus.PathComplete };
        }

        public Result Finish(List<Dictionary<string, object>> played)
        {
            var seen = played.Select(r =>
            {
                var d = new Dictionary<string, object>(Gv.Object(r, "extra"));
                d["engine_errors"] = Gv.Objects(r, "errors").Select(e => (object)(Text(e, "text") + (Text(e, "where") == "" ? "" : " (" + Text(e, "where") + ")"))).ToList();
                return (object)d;
            }).ToList();
            var all = name == "travel" ? (Dictionary<string, object>)seen[0] : new Dictionary<string, object> { ["runs"] = seen };
            string folder = Report.Folder(Gv.Project);
            Directory.CreateDirectory(folder);
            File.WriteAllText(Path.Combine(folder, name + "_seen.json"), Json.Write(all));
            return new Result { Count = played.Count, Partial = true };
        }
    }
}
