using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using UnityEngine;

namespace GameDevVerify
{
    /// <summary>Shared by the play checks: the config's plan, random inputs, reading runs back.</summary>
    static class Play
    {
        public static PlayPlan Plan(Dictionary<string, object> c, int seed)
        {
            var p = new PlayPlan
            {
                Scene = c.TryGetValue("scene", out var s) ? s as string : null,
                Frames = (int)Gv.Number(c, "frames", 600),
                Seed = seed,
                Every = Math.Max(1, (int)Gv.Number(c, "every", 10)),
                KillY = (float)Gv.Number(c, "kill_y", -50),
                Track = Gv.Strings(c, "track"),
            };
            return p;
        }

        /// <summary>Random presses of the bound controls, from the seed alone (the game can't change them):
        /// at most two held at once, each for "hold" [min, max] frames; "skip" leaves paths out (globs).</summary>
        public static List<PlayEvent> Monkey(Dictionary<string, object> c, int seed, int frames)
        {
            var skip = Gv.Strings(c, "skip");
            var paths = (Gv.Strings(c, "controls").Count > 0 ? Gv.Strings(c, "controls") : PlayRunner.BoundPaths())
                .Where(p => !skip.Any(k => Gv.Glob(p.Replace("<", "").Replace(">", ""), k.Replace("<", "").Replace(">", "")))).ToList();
            var hold = c.TryGetValue("hold", out var h) && h is List<object> hl && hl.Count == 2
                ? (Convert.ToInt32(hl[0]), Convert.ToInt32(hl[1])) : (5, 40);
            var rng = new System.Random(seed);
            var events = new List<PlayEvent>();
            var held = new List<(string path, int until)>();
            if (paths.Count == 0) return events;
            for (int f = 0; f < frames; f++)
            {
                foreach (var x in held.Where(x => x.until <= f).ToList())
                {
                    events.Add(new PlayEvent { Frame = f, Path = x.path, Value = Stick(x.path) ? (object)new List<object> { 0.0, 0.0 } : 0.0 });
                    held.Remove(x);
                }
                if (held.Count < 2 && rng.NextDouble() < 0.2)
                {
                    string path = paths[rng.Next(paths.Count)];
                    if (held.Any(x => x.path == path)) continue;
                    double angle = rng.NextDouble() * Math.PI * 2;
                    object value = Stick(path) ? new List<object> { Math.Round(Math.Cos(angle), 3), Math.Round(Math.Sin(angle), 3) } : (object)1.0;
                    events.Add(new PlayEvent { Frame = f, Path = path, Value = value });
                    held.Add((path, f + rng.Next(hold.Item1, hold.Item2 + 1)));
                }
            }
            return events;
        }

        /// <summary>Two-axis controls take a direction; the rest a press.</summary>
        static bool Stick(string path)
        {
            string p = path.ToLowerInvariant();
            return p.EndsWith("stick") || p.EndsWith("/dpad") || p.EndsWith("/position") || p.EndsWith("/delta") || p.EndsWith("/scroll");
        }

        public static List<Dictionary<string, object>> Dicts(Dictionary<string, object> run, string key) =>
            run.TryGetValue(key, out var v) && v is List<object> l ? l.OfType<Dictionary<string, object>>().ToList() : new List<Dictionary<string, object>>();

        public static string Error(Dictionary<string, object> e) =>
            $"frame {e["frame"]}: {e["text"]}{((e["where"] as string ?? "").Length > 0 ? $" (at {e["where"]})" : "")}";

        public static Vector3 V(object o)
        {
            var l = (List<object>)o;
            return new Vector3(Convert.ToSingle(l[0]), Convert.ToSingle(l[1]), Convert.ToSingle(l[2]));
        }

        /// <summary>Writes a replay file: the inputs that were played and where things ended, for gv-unity replay.</summary>
        public static string SaveReplay(string rel, Dictionary<string, object> run)
        {
            string path = Path.Combine(Gv.Project, rel);
            Directory.CreateDirectory(Path.GetDirectoryName(path));
            File.WriteAllText(path, Json.Write(new Dictionary<string, object>
            {
                ["scene"] = run["scene"], ["seed"] = run["seed"], ["frames"] = run["frames"], ["events"] = run["events"], ["end"] = run["end"],
            }));
            return rel.Replace('\\', '/');
        }

        public static void Lines(Result r, string label, Dictionary<string, object> run) =>
            r.Lines.Add($"{label,-14} {run["frames"]} frame(s), {Dicts(run, "events").Count} input(s), {Dicts(run, "errors").Count} error(s), {Dicts(run, "problems").Count} problem(s)");
    }

    /// <summary>
    /// gv-unity monkey CONFIG: presses the project's bound controls at random, one run per seed, and reports what
    /// breaks: monkey_error (an error or exception logged), monkey_nan (a position not a number), monkey_out (fell
    /// out of the world). The inputs of each run are saved as a replay (reports/gv/monkey/SCENE_seedN.json):
    /// gv-unity replay on it plays the same thing again.
    /// Config: {"scene": "Assets/Scenes/Level1.unity", "seeds": [1, 2, 3], "frames": 900, "kill_y": -50,
    ///          "track": ["Player"], "skip": ["*Mouse*position"], "controls": [] (default: every bound path), "hold": [5, 40]}
    /// </summary>
    class MonkeyCheck : IPlayCheck
    {
        readonly Dictionary<string, object> c;
        readonly List<int> seeds;

        public MonkeyCheck(string[] args, Dictionary<string, object> config)
        {
            c = config;
            seeds = config.TryGetValue("seeds", out var s) && s is List<object> l ? l.Select(Convert.ToInt32).ToList() : new List<int> { 1, 2, 3 };
        }

        public int Runs => seeds.Count;

        public PlayPlan Plan(int run)
        {
            var p = Play.Plan(c, seeds[run]);
            p.Events = Play.Monkey(c, p.Seed, p.Frames);
            return p;
        }

        public Result Finish(List<Dictionary<string, object>> runs)
        {
            var r = new Result();
            string scene = Path.GetFileNameWithoutExtension(c.TryGetValue("scene", out var s) ? s as string : "scene");
            foreach (var run in runs)
            {
                r.Count++;
                int seed = Convert.ToInt32(run["seed"]);
                Play.Lines(r, $"seed {seed}", run);
                var errors = Play.Dicts(run, "errors");
                var problems = Play.Dicts(run, "problems");
                if (errors.Count == 0 && problems.Count == 0) continue;
                string replay = Play.SaveReplay($"reports/gv/monkey/{scene}_seed{seed}.json", run);
                foreach (var e in errors.Take(3))
                    r.Findings.Add(new Finding("monkey_error", Finding.Fail, "code", $"seed {seed}, {Play.Error(e)}; replay it: gv-unity replay {replay}").On(e["where"] as string));
                foreach (var p in problems)
                    r.Findings.Add(new Finding("monkey_" + p["kind"], Finding.Fail, "code", $"seed {seed}, frame {p["frame"]}: {p["text"]}; replay it: gv-unity replay {replay}").On(p["key"] as string));
            }
            r.LookedAt = $"Played {runs.Count} run(s) of random inputs, {runs.Sum(x => Convert.ToInt32(x["frames"]))} frame(s) in all.";
            if (runs.All(x => Play.Dicts(x, "events").Count == 0))
                r.Findings.Add(new Finding("monkey_no_inputs", Finding.Warn, "", "no inputs were played: the project binds no controls in an .inputactions asset (or \"skip\" left none)"));
            return r;
        }
    }

    /// <summary>
    /// gv-unity determinism CONFIG: plays the same seeded inputs twice and compares the tracked objects every
    /// "every" frames. determinism_split: the first frame and object where the runs differ by more than
    /// "tolerance" metres (an unseeded random, wall-clock time, or order that depends on something else).
    /// Config: {"scene": ..., "seed": 1, "frames": 600, "every": 10, "tolerance": 0.001, "track": ["Player"],
    ///          "replay": "verify/replays/run.json" (play these inputs instead of random ones)}
    /// </summary>
    class DeterminismCheck : IPlayCheck
    {
        readonly Dictionary<string, object> c;

        public DeterminismCheck(string[] args, Dictionary<string, object> config) => c = config;

        public int Runs => 2;

        public PlayPlan Plan(int run)
        {
            var p = Play.Plan(c, (int)Gv.Number(c, "seed", 1));
            p.StopOnError = false;
            string replay = c.TryGetValue("replay", out var rp) ? rp as string : null;
            if (replay != null)
            {
                var doc = Json.Read(File.ReadAllText(Path.Combine(Gv.Project, replay))) as Dictionary<string, object>;
                p.Events = Gv.Objects(doc, "events").Select(PlayEvent.FromJson).ToList();
                if (p.Scene == null) p.Scene = doc["scene"] as string;
            }
            else p.Events = Play.Monkey(c, p.Seed, p.Frames);
            return p;
        }

        public Result Finish(List<Dictionary<string, object>> runs)
        {
            var r = new Result { Count = 1 };
            double tol = Gv.Number(c, "tolerance", 0.001);
            Play.Lines(r, "run 1", runs[0]);
            Play.Lines(r, "run 2", runs[1]);
            var a = (Dictionary<string, object>)runs[0]["snapshots"];
            var b = (Dictionary<string, object>)runs[1]["snapshots"];
            foreach (string frame in a.Keys.Where(b.ContainsKey).OrderBy(k => int.Parse(k)))
            {
                var sa = (Dictionary<string, object>)a[frame];
                var sb = (Dictionary<string, object>)b[frame];
                string key = sa.Keys.Where(sb.ContainsKey).FirstOrDefault(k => Vector3.Distance(Play.V(sa[k]), Play.V(sb[k])) > tol);
                string missing = sa.Keys.Concat(sb.Keys).FirstOrDefault(k => !sa.ContainsKey(k) || !sb.ContainsKey(k));
                if (key == null && missing == null) continue;
                string text = key != null
                    ? $"the two runs split at frame {frame}: {key} is at {Fmt(sa[key])} in one and {Fmt(sb[key])} in the other (an unseeded random, time of day, or an order that changes between runs?)"
                    : $"the two runs split at frame {frame}: {missing} exists in only one of them";
                r.Findings.Add(new Finding("determinism_split", Finding.Fail, "code", text).On(key ?? missing));
                break;
            }
            foreach (var e in runs.SelectMany(x => Play.Dicts(x, "errors")).Take(3))
                r.Findings.Add(new Finding("determinism_error", Finding.Warn, "code", Play.Error(e)).On(e["where"] as string));
            r.LookedAt = $"Compared {a.Count} snapshot(s) of two runs.";
            return r;
        }

        static string Fmt(object o)
        {
            var v = Play.V(o);
            return $"({v.x:0.###}, {v.y:0.###}, {v.z:0.###})";
        }
    }

    /// <summary>
    /// gv-unity replay CONFIG|REPLAY.json: plays recorded inputs again (from the recorder in the editor, or a
    /// monkey run) and checks the game ends where it did when they were recorded. replay_error: an error logged.
    /// replay_diverged: an object ends more than "tolerance" metres (default 0.05) from where it ended.
    /// Config: {"replays": ["verify/replays/*.json"], "tolerance": 0.05}, or a replay file itself. A replay with no
    /// "end" (written by hand) gets this run's end saved into it, as a first screenshot becomes the baseline.
    /// </summary>
    class ReplayCheck : IPlayCheck
    {
        readonly List<(string path, Dictionary<string, object> doc)> replays = new List<(string, Dictionary<string, object>)>();
        readonly double tol;

        public ReplayCheck(string[] args, Dictionary<string, object> config)
        {
            tol = Gv.Number(config, "tolerance", 0.05);
            if (config.ContainsKey("events"))
                replays.Add((Gv.Arg(args, "--config"), config));
            else
                foreach (string p in Gv.Strings(config, "replays").SelectMany(g => Expand(g)))
                    replays.Add((p, Json.Read(File.ReadAllText(Path.Combine(Gv.Project, p))) as Dictionary<string, object>));
        }

        static IEnumerable<string> Expand(string glob)
        {
            if (!glob.Contains("*")) return new[] { glob };
            string dir = Path.GetDirectoryName(glob) ?? "";
            string full = Path.Combine(Gv.Project, dir);
            return Directory.Exists(full)
                ? Directory.GetFiles(full, Path.GetFileName(glob)).Select(f => Path.Combine(dir, Path.GetFileName(f)).Replace('\\', '/')).OrderBy(f => f)
                : Enumerable.Empty<string>();
        }

        public int Runs => replays.Count;

        public PlayPlan Plan(int run)
        {
            var doc = replays[run].doc;
            var p = Play.Plan(doc, Convert.ToInt32(doc.TryGetValue("seed", out var s) ? s : 1));
            p.Frames = Convert.ToInt32(doc["frames"]) + 1;
            p.StopOnError = false;
            p.Events = Gv.Objects(doc, "events").Select(PlayEvent.FromJson).ToList();
            p.Watch = Gv.Objects(doc, "watch");
            return p;
        }

        public Result Finish(List<Dictionary<string, object>> runs)
        {
            var r = new Result();
            for (int i = 0; i < runs.Count; i++)
            {
                r.Count++;
                var run = runs[i];
                string name = replays[i].path;
                Play.Lines(r, Path.GetFileNameWithoutExtension(name), run);
                foreach (var e in Play.Dicts(run, "errors").Take(3))
                    r.Findings.Add(new Finding("replay_error", Finding.Fail, "code", $"{name}: {Play.Error(e)}").On(e["where"] as string));
                if (!replays[i].doc.TryGetValue("end", out var endObj) || !(endObj is Dictionary<string, object> want))
                {
                    // A hand-written or new replay: where it ends now, and the route there, become what later
                    // runs are compared with.
                    var doc = new Dictionary<string, object>(replays[i].doc) { ["end"] = run["end"], ["route"] = run["snapshots"] };
                    if (run.TryGetValue("watched", out var watched) && watched is Dictionary<string, object> wd && wd.Count > 0) doc["watched"] = wd;
                    if (!string.IsNullOrEmpty(name)) File.WriteAllText(Path.Combine(Gv.Project, name), Json.Write(doc));
                    r.Findings.Add(new Finding("replay_new_end", Finding.Warn, "", $"{name}: no recorded end yet, so this run's end and route were saved into it: later runs are compared with them"));
                    continue;
                }
                // The route on the way: a change can leave the end where it was and still change what happens
                // (a jump that no longer goes as high lands in the same place). The first frame that's off says it.
                if (replays[i].doc.TryGetValue("route", out var routeObj) && routeObj is Dictionary<string, object> route
                    && run["snapshots"] is Dictionary<string, object> now)
                {
                    foreach (var frame in route.Keys.OrderBy(k => int.TryParse(k, out var n) ? n : 0))
                    {
                        if (!(route[frame] is Dictionary<string, object> was) || !now.TryGetValue(frame, out var nowObj) || !(nowObj is Dictionary<string, object> at))
                            continue;
                        var off = was.Where(kv => at.ContainsKey(kv.Key)).Select(kv => (kv.Key, d: Vector3.Distance(Play.V(kv.Value), Play.V(at[kv.Key])), was: kv.Value, now: at[kv.Key]))
                            .Where(x => x.d > tol).OrderByDescending(x => x.d).FirstOrDefault();
                        if (off.Key == null) continue;
                        r.Findings.Add(new Finding("replay_diverged", Finding.Fail, "code",
                            $"{name}: {off.Key} left the recorded route at frame {frame}: {Fmt(off.now)}, was {Fmt(off.was)} ({off.d:0.##} m off): the same inputs no longer do the same thing").On(off.Key));
                        break;
                    }
                }
                var got = (Dictionary<string, object>)run["end"];
                foreach (var kv in want)
                {
                    if (!got.TryGetValue(kv.Key, out var g))
                    {
                        r.Findings.Add(new Finding("replay_diverged", Finding.Fail, "code", $"{name}: {kv.Key} was there at the end of the recording and isn't now").On(kv.Key));
                        continue;
                    }
                    float d = Vector3.Distance(Play.V(kv.Value), Play.V(g));
                    if (d > tol)
                        r.Findings.Add(new Finding("replay_diverged", Finding.Fail, "code",
                            $"{name}: {kv.Key} ends {d:0.##} m from where it ended when recorded ({Fmt(g)}, was {Fmt(kv.Value)}): the same inputs no longer do the same thing").On(kv.Key));
                }
            }
            r.LookedAt = $"Replayed {runs.Count} recording(s).";
            return r;
        }

        static string Fmt(object o)
        {
            var v = Play.V(o);
            return $"{v.x:0.##}, {v.y:0.##}, {v.z:0.##}";
        }
    }
}
