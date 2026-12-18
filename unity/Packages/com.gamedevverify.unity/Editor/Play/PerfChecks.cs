using System;
using System.Collections.Generic;
using System.Linq;
using UnityEngine;
using UnityEngine.Profiling;

namespace GameDevVerify
{
    /// <summary>What perf and soak share: a run of the scene in play mode, fed the monkey's random inputs
    /// (from the seed) or none, with a hook each frame that measures.</summary>
    static class Measure
    {
        public static PlayPlan Plan(Dictionary<string, object> c, int frames, Action<PlaySession> each)
        {
            int seed = (int)Gv.Number(c, "seed", 1);
            var p = Play.Plan(c, seed);
            p.Frames = frames;
            p.StopOnError = false;  // a long run keeps going: errors are reported, not a reason to stop measuring
            p.Events = (c.TryGetValue("inputs", out var i) ? i as string : "monkey") == "none" ? new List<PlayEvent>() : Play.Monkey(c, seed, frames);
            p.Steer = each;
            return p;
        }

        public static double Percentile(List<double> xs, double q)
        {
            if (xs.Count == 0) return 0;
            var s = xs.OrderBy(x => x).ToList();
            return s[Math.Min(s.Count - 1, (int)Math.Floor(q * (s.Count - 1) + 0.5))];
        }

        public static List<double> Doubles(Dictionary<string, object> run, string key) =>
            run.TryGetValue("extra", out var e) && e is Dictionary<string, object> extra && extra.TryGetValue(key, out var v) && v is List<object> l
                ? l.Select(Convert.ToDouble).ToList() : new List<double>();

        public static void Errors(Result r, string check, Dictionary<string, object> run)
        {
            foreach (var e in Play.Dicts(run, "errors").Take(3))
                r.Findings.Add(new Finding(check + "_error", Finding.Fail, "code", Play.Error(e)).On(e["where"] as string));
        }
    }

    /// <summary>
    /// gv-unity perf CONFIG: the main thread's time per frame in play mode (the game's scripts, physics,
    /// animation, UI; batch mode has no rendering, so the GPU isn't measured), garbage made per frame, and
    /// hitches. Config: {"scene": "Assets/Scenes/Main.unity", "frames": 900, "warmup": 60, "seed": 1,
    /// "inputs": "monkey" | "none", "budget_ms": 16.7 (the slowest 5% of frames), "hitch_ms": 50,
    /// "max_hitches": 2, "gc_kb_per_frame": 20 (the editor's own ~11 KB included)}.
    /// Findings: perf_budget (fail), perf_hitches (fail), perf_garbage (note), perf_error (fail).
    /// </summary>
    class PerfCheck : IPlayCheck
    {
        readonly Dictionary<string, object> c;

        public PerfCheck(string[] args, Dictionary<string, object> config) { c = config; }

        public int Runs => 1;

        public PlayPlan Plan(int run)
        {
            var ms = new List<object>();
            var kb = new List<object>();
            long lastMem = 0, lastOwnBytes = 0;
            double last = 0, lastOwn = 0;
            ms.Capacity = kb.Capacity = (int)Gv.Number(c, "frames", 900) + 1;  // no garbage of our own while measuring
            return Measure.Plan(c, (int)Gv.Number(c, "frames", 900), s =>
            {
                double now = Time.realtimeSinceStartupAsDouble;
                long mem = GC.GetTotalMemory(false);
                if (last > 0)  // minus what the runner itself spent since the last frame
                {
                    ms.Add(Math.Max(0, (now - last) - (s.OwnSeconds - lastOwn)) * 1000.0);
                    kb.Add(Math.Max(0, (mem - lastMem) - (s.OwnBytes - lastOwnBytes)) / 1024.0);  // a collection makes it fall: nothing
                }
                last = now;
                lastMem = mem;
                lastOwn = s.OwnSeconds;
                lastOwnBytes = s.OwnBytes;
                s.Extra["ms"] = ms;
                s.Extra["kb"] = kb;
                s.Extra["gc"] = (double)GC.CollectionCount(0);
            });
        }

        public Result Finish(List<Dictionary<string, object>> runs)
        {
            var r = new Result();
            var run = runs[0];
            int warm = (int)Gv.Number(c, "warmup", 60);
            var ms = Measure.Doubles(run, "ms").Skip(warm).ToList();
            var kb = Measure.Doubles(run, "kb").Skip(warm).ToList();
            if (ms.Count < 30)
            {
                r.Error = $"only {ms.Count} frame(s) measured after the warmup: raise \"frames\" (or the scene stopped early)";
                return r;
            }
            r.Count = ms.Count;
            double budget = Gv.Number(c, "budget_ms", 16.7), hitch = Gv.Number(c, "hitch_ms", 50);
            double avg = ms.Average(), p95 = Measure.Percentile(ms, 0.95), worst = ms.Max(), garbage = kb.Count > 0 ? kb.Average() : 0;
            int hitches = ms.Count(x => x > hitch);
            string scene = c.TryGetValue("scene", out var sc) ? sc as string : "the scene";
            r.Lines.Add($"{System.IO.Path.GetFileName(scene)}: {ms.Count} frame(s) after {warm} of warmup");
            r.Lines.Add($"  frame (main thread, no rendering)  average {avg:0.00} ms, slowest 5% {p95:0.00} ms, worst {worst:0.0} ms");
            r.Lines.Add($"  garbage                             {garbage:0.00} KB a frame (the editor's own included)");
            r.Data["avg_ms"] = avg; r.Data["p95_ms"] = p95; r.Data["worst_ms"] = worst; r.Data["hitches"] = hitches; r.Data["gc_kb_per_frame"] = garbage;
            if (p95 > budget)
                r.Findings.Add(new Finding("perf_budget", Finding.Fail, "code", $"{scene}: the slowest 5% of frames take {p95:0.0} ms on the main thread (budget {budget} ms) before any rendering"));
            if (hitches > (int)Gv.Number(c, "max_hitches", 2))
            {
                int at = ms.FindIndex(x => x > hitch) + warm;
                r.Findings.Add(new Finding("perf_hitches", Finding.Fail, "code", $"{scene}: {hitches} frame(s) over {hitch} ms (the first at frame {at}; worst {worst:0} ms): a stutter the player sees"));
            }
            // Garbage is measured for the whole editor in play mode: in batch mode it makes about 11 KB a frame of
            // its own, with no game running, which can't be told apart from the game's. Hence a note above that.
            if (garbage > Gv.Number(c, "gc_kb_per_frame", 20))
                r.Findings.Add(new Finding("perf_garbage", Finding.Note, "code", $"{scene}: {garbage:0.0} KB of garbage a frame, the editor's share (about 11 KB in batch mode) included: allocations in Update (new lists, strings, LINQ, closures) make the collector stop the game now and then; a build with the Profiler says exactly"));
            Measure.Errors(r, "perf", run);
            r.LookedAt = $"Looked at {ms.Count} frame(s) of {System.IO.Path.GetFileName(scene)}.";
            return r;
        }
    }

    /// <summary>
    /// gv-unity soak CONFIG: plays the scene for a long time (in game time: 60 frames a second, as fast as the
    /// machine goes) and samples memory, live GameObjects and frame times, to find leaks and slowdowns that
    /// only come late. Config: {"scene": ..., "seconds": 600, "min_seconds": 600, "sample_every": 10,
    /// "warmup": 30, "warn_share": 0.2, "min_ms_growth": 1, "min_mb_growth": 50, "hitch_ms": 50, "max_hitches": 0, "seed": 1, "inputs": "monkey"}.
    /// GameObjects climbing steadily is a FAIL (something spawns and never goes); memory or frame time
    /// climbing steadily, or growing more than warn_share, are concerns (warn). A run shorter than
    /// min_seconds is never a pass (not run).
    /// </summary>
    class SoakCheck : IPlayCheck
    {
        readonly Dictionary<string, object> c;
        readonly double seconds;

        public SoakCheck(string[] args, Dictionary<string, object> config)
        {
            c = config;
            seconds = Gv.Arg(args, "--seconds") is string s && double.TryParse(s, System.Globalization.NumberStyles.Float, System.Globalization.CultureInfo.InvariantCulture, out var v)
                ? v : Gv.Number(config, "seconds", 600);
        }

        public int Runs => 1;

        public PlayPlan Plan(int run)
        {
            int every = Math.Max(1, (int)(Gv.Number(c, "sample_every", 10) * 60));
            var samples = new List<object>();
            var window = new List<double>();
            double last = 0, worst = 0;
            int hitches = 0;
            double hitch = Gv.Number(c, "hitch_ms", 50), warm = Gv.Number(c, "warmup", 30);
            return Measure.Plan(c, (int)(seconds * 60), s =>
            {
                double now = Time.realtimeSinceStartupAsDouble;
                if (last > 0)
                {
                    double ms = (now - last) * 1000.0;
                    window.Add(ms);
                    if (s.Frame / 60.0 >= warm)
                    {
                        worst = Math.Max(worst, ms);
                        if (ms > hitch) hitches++;
                    }
                }
                last = now;
                if (s.Frame > 0 && s.Frame % every == 0)
                {
                    samples.Add(new Dictionary<string, object>
                    {
                        ["t"] = s.Frame / 60.0,
                        ["mono_mb"] = Profiler.GetMonoUsedSizeLong() / 1048576.0,
                        ["memory_mb"] = Profiler.GetTotalAllocatedMemoryLong() / 1048576.0,
                        ["objects"] = (double)UnityEngine.Object.FindObjectsByType<GameObject>(FindObjectsSortMode.None).Length,
                        ["ms"] = window.Count > 0 ? window.Average() : 0.0,
                    });
                    window.Clear();
                }
                s.Extra["samples"] = samples;
                s.Extra["hitches"] = (double)hitches;
                s.Extra["worst"] = worst;
            });
        }

        public Result Finish(List<Dictionary<string, object>> runs)
        {
            var r = new Result();
            var run = runs[0];
            var all = run.TryGetValue("extra", out var e) && e is Dictionary<string, object> extra && extra.TryGetValue("samples", out var sv) && sv is List<object> l
                ? l.OfType<Dictionary<string, object>>().ToList() : new List<Dictionary<string, object>>();
            double ran = Convert.ToInt32(run["frames"]) / 60.0, min = Gv.Number(c, "min_seconds", 600), warm = Gv.Number(c, "warmup", 30);
            var after = all.Where(x => Convert.ToDouble(x["t"]) >= warm).ToList();
            string scene = System.IO.Path.GetFileName(c.TryGetValue("scene", out var sc) ? sc as string : "the scene");
            r.Count = after.Count;
            r.Lines.Add($"{scene}: {ran:0} s of game time, {after.Count} sample(s) after {warm:0} s of warmup");
            foreach (var key in new[] { "objects", "memory_mb", "mono_mb", "ms" })
            {
                if (after.Count < 2) break;
                var xs = after.Select(x => Convert.ToDouble(x[key])).ToList();
                r.Lines.Add($"  {key,-10} {xs.First():0.##} -> {xs.Last():0.##}");
            }
            Measure.Errors(r, "soak", run);
            if (ran < min || after.Count < 3)
            {
                r.Error = after.Count < 3 ? $"only {after.Count} sample(s) after the warmup: a longer run, or a shorter sample_every"
                    : $"ran {ran:0} s, shorter than min_seconds {min:0}: a short soak is never a pass (NOT ASSESSED)";
                r.LookedAt = $"Looked at {after.Count} sample(s) over {ran:0} s of {scene}.";
                return r;
            }
            double share = Gv.Number(c, "warn_share", 0.2);
            foreach (var key in new[] { "objects", "memory_mb", "mono_mb", "ms" })
            {
                var xs = after.Select(x => Convert.ToDouble(x[key])).ToList();
                int rises = Enumerable.Range(1, xs.Count - 1).Count(i => xs[i] > xs[i - 1] * 1.001);
                bool steady = rises >= 0.8 * (xs.Count - 1);
                double growth = (xs.Last() - xs.First()) / Math.Max(xs.First(), 1e-6);
                if (key == "objects" && steady && xs.Last() > xs.First())
                    r.Findings.Add(new Finding("soak_objects", Finding.Fail, "code", $"{scene}: GameObjects climb steadily, {xs.First():0} to {xs.Last():0} over {ran:0} s: something is made and never destroyed"));
                else if (key != "objects" && xs.Last() - xs.First() >= (key == "ms" ? Gv.Number(c, "min_ms_growth", 1.0) : Gv.Number(c, "min_mb_growth", 50))
                         && (steady || growth > share) && growth > 0.05)  // a smaller rise is noise
                    r.Findings.Add(new Finding("soak_" + (key == "ms" ? "slowdown" : "memory"), Finding.Warn, "code",
                        $"{scene}: {key} grows {growth * 100:0}% after the warmup ({xs.First():0.##} to {xs.Last():0.##}){(steady ? ", steadily" : "")}: a leak or a slowdown that only shows late"));
            }
            int h = (int)Convert.ToDouble(((Dictionary<string, object>)run["extra"])["hitches"]);
            if (h > (int)Gv.Number(c, "max_hitches", 0))
                r.Findings.Add(new Finding("soak_hitches", Finding.Fail, "code", $"{scene}: {h} frame(s) over {Gv.Number(c, "hitch_ms", 50)} ms after the warmup"));
            r.Data["samples"] = all.Cast<object>().ToList();
            r.LookedAt = $"Looked at {after.Count} sample(s) over {ran:0} s of {scene}.";
            return r;
        }
    }
}
