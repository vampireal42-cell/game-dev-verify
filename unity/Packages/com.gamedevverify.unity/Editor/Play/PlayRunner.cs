using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.InputSystem;
using UnityEngine.InputSystem.LowLevel;
using UnityEngine.LowLevel;

namespace GameDevVerify
{
    /// <summary>A play check: one or more runs of the game in play mode, each playing a list of input events.</summary>
    public interface IPlayCheck
    {
        int Runs { get; }
        PlayPlan Plan(int run);
        Result Finish(List<Dictionary<string, object>> runs);
    }

    /// <summary>What one run plays: the scene, the frames, the seed, the inputs (frame, control path, value).</summary>
    public class PlayPlan
    {
        public string Scene;
        public int Frames = 600, Seed = 1, Every = 10;
        public float KillY = -50f;
        public bool StopOnError = true;
        public List<string> Track = new List<string>();
        /// <summary>Values sampled with each snapshot ({"object", "property"}, as the bot's effects): a replay's "watch".</summary>
        public List<Dictionary<string, object>> Watch = new List<Dictionary<string, object>>();
        public List<PlayEvent> Events = new List<PlayEvent>();
        /// <summary>Called each frame after the inputs are queued (the bot steers here); null for a fixed list.</summary>
        public Action<PlaySession> Steer;
    }

    public class PlayEvent
    {
        public int Frame;
        public string Path;
        public object Value;  // a float, or a List<object> of two numbers for a stick

        public Dictionary<string, object> ToJson() => new Dictionary<string, object> { ["frame"] = Frame, ["path"] = Path, ["value"] = Value };

        public static PlayEvent FromJson(Dictionary<string, object> d) =>
            new PlayEvent { Frame = Convert.ToInt32(d["frame"]), Path = d["path"] as string, Value = d["value"] };
    }

    /// <summary>
    /// Runs play checks in batch mode. Entering play mode reloads the scripts, so the run's state lives in a file
    /// (Temp/gv_play.json) and this class picks it up again after each reload. Each run: open the scene, enter play
    /// mode, fix the frame time (Time.captureFramerate 60) and the seed, add a virtual keyboard, gamepad and mouse,
    /// play the inputs at their frames, watch for errors logged, NaN positions and things falling out of the
    /// world, take snapshots of the tracked objects, leave play mode. After the last run the check writes its report.
    /// </summary>
    [InitializeOnLoad]
    public static class PlayRunner
    {
        static readonly Dictionary<string, Func<string[], Dictionary<string, object>, IPlayCheck>> Factories =
            new Dictionary<string, Func<string[], Dictionary<string, object>, IPlayCheck>>();

        static string StatePath => Path.Combine(Gv.Project, "Temp", "gv_play.json");
        static PlaySession session;

        static PlayRunner()
        {
            Register("monkey", (a, c) => new MonkeyCheck(a, c));
            Register("determinism", (a, c) => new DeterminismCheck(a, c));
            Register("replay", (a, c) => new ReplayCheck(a, c));
            Register("bot", (a, c) => new BotCheck(a, c));
            Register("perf", (a, c) => new PerfCheck(a, c));
            Register("soak", (a, c) => new SoakCheck(a, c));
            foreach (string name in new[] { "gameplay", "travel", "ai" }) Register(name, (a, c) => new ObserveCheck(name, c));
            // Only a batch run started by gv-unity carries on: an editor someone works in never does.
            if (Application.isBatchMode && Gv.Args().Length > 0 && File.Exists(StatePath))
                EditorApplication.update += Tick;
        }

        static void Register(string name, Func<string[], Dictionary<string, object>, IPlayCheck> make)
        {
            Factories[name] = make;
            Gv.RegisterPlay(name, (args, config) => Begin(name));
        }

        // The state, read from the file once per domain (a reload clears this) and written through on every change.
        // Tick runs on every editor update, every frame in play mode: reading the file there, with every finished
        // run's data in it, made each run slower than the last (1400, 70, 22 frames a second on three runs).
        static Dictionary<string, object> cached;

        static Dictionary<string, object> Load() =>
            cached ?? (cached = File.Exists(StatePath) ? Json.Read(File.ReadAllText(StatePath)) as Dictionary<string, object> : null);

        static void Save(Dictionary<string, object> st)
        {
            cached = st;
            File.WriteAllText(StatePath, Json.Write(st));
        }

        static void Forget()
        {
            cached = null;
            File.Delete(StatePath);
        }

        static IPlayCheck Make(string name, out Dictionary<string, object> config)
        {
            var args = Gv.Args().Skip(1).ToArray();
            config = new Dictionary<string, object>();
            string path = Gv.Arg(args, "--config");
            if (path != null) config = Json.Read(File.ReadAllText(Path.IsPathRooted(path) ? path : Path.Combine(Gv.Project, path))) as Dictionary<string, object>;
            return Factories[name](args, config);
        }

        static void Begin(string name)
        {
            Directory.CreateDirectory(Path.GetDirectoryName(StatePath));
            Save(new Dictionary<string, object> { ["name"] = name, ["run"] = 0, ["stage"] = "next", ["runs"] = new List<object>() });
            EditorApplication.update += Tick;
        }

        static void Tick()
        {
            var st = Load();
            if (st == null) return;
            string name = (string)st["name"], stage = (string)st["stage"];
            int run = Convert.ToInt32(st["run"]);
            try
            {
                if (stage == "next" && !EditorApplication.isPlayingOrWillChangePlaymode)
                {
                    var check = Make(name, out _);
                    if (run >= check.Runs)
                    {
                        Finish(st, check);
                        return;
                    }
                    var plan = check.Plan(run);
                    if (string.IsNullOrEmpty(plan.Scene) || !File.Exists(Path.Combine(Gv.Project, plan.Scene)))
                        throw new Exception($"scene not found: {plan.Scene} (set \"scene\" in the config)");
                    EditorSceneManager.OpenScene(plan.Scene, OpenSceneMode.Single);
                    st["stage"] = "entering";
                    Save(st);
                    Gv.Print($"  run {run + 1} of {check.Runs}: {plan.Scene}, {(plan.Frames < int.MaxValue ? plan.Frames + " frames, " : "")}seed {plan.Seed}");
                    EditorApplication.EnterPlaymode();
                }
                else if (stage == "entering" && EditorApplication.isPlaying && session == null)
                {
                    var check = Make(name, out _);
                    st["stage"] = "running";
                    Save(st);
                    session = new PlaySession(check.Plan(run), data =>
                    {
                        var s = Load();
                        ((List<object>)s["runs"]).Add(data);
                        s["stage"] = "leaving";
                        Save(s);
                        EditorApplication.ExitPlaymode();
                    });
                }
                else if (stage == "leaving" && !EditorApplication.isPlayingOrWillChangePlaymode)
                {
                    session = null;
                    st["run"] = run + 1;
                    st["stage"] = "next";
                    Save(st);
                }
                else if (stage == "running" && !EditorApplication.isPlayingOrWillChangePlaymode && session == null)
                    throw new Exception("play mode ended before the run finished");
            }
            catch (Exception e)
            {
                EditorApplication.update -= Tick;
                Forget();
                Gv.Print("  " + e.Message);
                Gv.Print(name.ToUpperInvariant() + " NOT RUN");
                Gv.Done(2);
            }
        }

        static void Finish(Dictionary<string, object> st, IPlayCheck check)
        {
            EditorApplication.update -= Tick;
            Forget();
            Make((string)st["name"], out var config);
            var runs = ((List<object>)st["runs"]).Cast<Dictionary<string, object>>().ToList();
            var result = check.Finish(runs);
            Gv.Done(Report.Finish((string)st["name"], result, config, Gv.Project));
        }

        /// <summary>The input paths the project's .inputactions assets bind, for the monkey to press.</summary>
        public static List<string> BoundPaths()
        {
            var paths = new SortedSet<string>();
            foreach (string f in Directory.GetFiles(Path.Combine(Gv.Project, "Assets"), "*.inputactions", SearchOption.AllDirectories))
            {
                var doc = Json.Read(File.ReadAllText(f)) as Dictionary<string, object>;
                foreach (var map in Gv.Objects(doc ?? new Dictionary<string, object>(), "maps"))
                    foreach (var b in Gv.Objects(map, "bindings"))
                        if (b.TryGetValue("path", out var p) && p is string s && s.StartsWith("<")) paths.Add(s);
            }
            return paths.ToList();
        }
    }

    /// <summary>One run in play mode, driven from the player loop once per frame.</summary>
    public class PlaySession
    {
        public readonly PlayPlan Plan;
        public int Frame;
        public readonly List<Dictionary<string, object>> Errors = new List<Dictionary<string, object>>();
        public readonly Dictionary<string, object> Snapshots = new Dictionary<string, object>();
        public readonly Dictionary<string, object> Watched = new Dictionary<string, object>();
        public readonly List<Dictionary<string, object>> Problems = new List<Dictionary<string, object>>();
        public readonly List<PlayEvent> Played = new List<PlayEvent>();
        /// <summary>Set by a steering check when it has nothing left to do; Extra goes into the run's data.</summary>
        public bool Done;
        public readonly Dictionary<string, object> Extra = new Dictionary<string, object>();
        /// <summary>Time and garbage the runner itself spent each frame so far (its snapshots, the steering):
        /// perf takes them off what it measures, so only the game's own cost is reported.</summary>
        public double OwnSeconds;
        public long OwnBytes;
        readonly List<InputDevice> devices = new List<InputDevice>();
        readonly Dictionary<InputControl, object> pending = new Dictionary<InputControl, object>();
        readonly Action<Dictionary<string, object>> done;
        readonly PlayerLoopSystem original;
        readonly InputSettings oldSettings;
        int next;
        bool finished;

        public PlaySession(PlayPlan plan, Action<Dictionary<string, object>> done)
        {
            Plan = plan;
            this.done = done;
            UnityEngine.Random.InitState(plan.Seed);
            Time.captureFramerate = 60;
            // Inputs go to the game though no Game view has focus (batch mode has none).
            oldSettings = InputSystem.settings;
            var settings = oldSettings != null ? ScriptableObject.Instantiate(oldSettings) : ScriptableObject.CreateInstance<InputSettings>();
            settings.editorInputBehaviorInPlayMode = InputSettings.EditorInputBehaviorInPlayMode.AllDeviceInputAlwaysGoesToGameView;
            settings.backgroundBehavior = InputSettings.BackgroundBehavior.IgnoreFocus;
            InputSystem.settings = settings;
            devices.Add(InputSystem.AddDevice<Keyboard>("GV Keyboard"));
            devices.Add(InputSystem.AddDevice<Gamepad>("GV Gamepad"));
            devices.Add(InputSystem.AddDevice<Mouse>("GV Mouse"));
            Application.logMessageReceived += OnLog;
            original = PlayerLoop.GetCurrentPlayerLoop();
            var loop = original;
            var list = loop.subSystemList.ToList();
            int last = list.FindIndex(s => s.type == typeof(UnityEngine.PlayerLoop.PostLateUpdate));
            var post = list[last];
            var subs = post.subSystemList.ToList();
            subs.Add(new PlayerLoopSystem { type = typeof(PlaySession), updateDelegate = OnFrame });
            post.subSystemList = subs.ToArray();
            list[last] = post;
            loop.subSystemList = list.ToArray();
            PlayerLoop.SetPlayerLoop(loop);
        }

        void OnLog(string text, string stack, LogType type)
        {
            if (type == LogType.Log || type == LogType.Warning || text.StartsWith(Gv.Prefix)) return;
            // The first frame in the project's own code ("Runner.Update () (at Assets/Scripts/Runner.cs:37)"), else the first.
            var frames = (stack ?? "").Split('\n').Select(l => l.Trim()).Where(l => l.Length > 0).ToList();
            string where = frames.FirstOrDefault(l => l.Contains("(at Assets/")) ?? frames.FirstOrDefault() ?? "";
            var at = System.Text.RegularExpressions.Regex.Match(where, @"^(\S+?)\s*\(.*\(at (Assets/[^)]+)\)$");
            if (at.Success) where = $"{at.Groups[1].Value} in {at.Groups[2].Value}";
            Errors.Add(new Dictionary<string, object> { ["frame"] = Frame, ["text"] = text.Split('\n')[0], ["where"] = where });
        }

        /// <summary>Sets a control (a binding path like "&lt;Keyboard&gt;/space") on the virtual devices from the next frame.</summary>
        public bool Set(string path, object value)
        {
            foreach (var d in devices)
            {
                var c = InputControlPath.TryFindControl(d, path);
                if (c == null) continue;
                pending[c] = value;
                Played.Add(new PlayEvent { Frame = Frame, Path = path, Value = value });
                return true;
            }
            return false;
        }

        void Flush()
        {
            foreach (var group in pending.GroupBy(kv => kv.Key.device).ToList())
            {
                using (StateEvent.From(group.Key, out var ptr))
                {
                    foreach (var kv in group)
                    {
                        if (kv.Key is InputControl<float> f) f.WriteValueIntoEvent(Convert.ToSingle(kv.Value is List<object> l ? l[0] : kv.Value), ptr);
                        else if (kv.Key is InputControl<Vector2> v)
                        {
                            var xy = kv.Value as List<object>;
                            v.WriteValueIntoEvent(xy != null ? new Vector2(Convert.ToSingle(xy[0]), Convert.ToSingle(xy[1])) : Vector2.zero, ptr);
                        }
                    }
                    InputSystem.QueueEvent(ptr);
                }
            }
            pending.Clear();
        }

        /// <summary>Positions of every Rigidbody, CharacterController and tracked object, by path.</summary>
        public Dictionary<string, object> Snapshot() => Snapshot(Plan.Track);

        public static Dictionary<string, object> Snapshot(List<string> track)
        {
            var snap = new Dictionary<string, object>();
            var things = UnityEngine.Object.FindObjectsByType<Rigidbody>(FindObjectsSortMode.InstanceID).Select(r => r.gameObject)
                .Concat(UnityEngine.Object.FindObjectsByType<CharacterController>(FindObjectsSortMode.InstanceID).Select(c => c.gameObject))
#if GV_PHYSICS2D
                .Concat(UnityEngine.Object.FindObjectsByType<Rigidbody2D>(FindObjectsSortMode.InstanceID).Where(b => b.bodyType != RigidbodyType2D.Static).Select(b => b.gameObject))
#endif
                .Concat(track.Select(GameObject.Find).Where(g => g != null)).Distinct();
            foreach (var go in things)
            {
                var p = go.transform.position;
                string key = LoadCheck.PathOf(go);
                while (snap.ContainsKey(key)) key += "+";
                snap[key] = new List<object> { (double)p.x, (double)p.y, (double)p.z };
            }
            return snap;
        }

        void OnFrame()
        {
            if (finished || !Application.isPlaying) return;
            double t0 = Time.realtimeSinceStartupAsDouble;
            long m0 = GC.GetTotalMemory(false);
            try
            {
                while (next < Plan.Events.Count && Plan.Events[next].Frame <= Frame)
                {
                    var e = Plan.Events[next++];
                    Set(e.Path, e.Value);
                }
                Plan.Steer?.Invoke(this);
                Flush();
                var snap = Snapshot();
                if (Frame % Plan.Every == 0)
                {
                    Snapshots[Frame.ToString()] = snap;
                    if (Plan.Watch.Count > 0)
                        Watched[Frame.ToString()] = Plan.Watch.ToDictionary(
                            w => (w.TryGetValue("object", out var o) ? o : "") + ":" + (w.TryGetValue("property", out var pr) ? pr : ""), w => BotCheck.Watch(w));
                }
                foreach (var kv in snap)
                {
                    var p = (List<object>)kv.Value;
                    double x = (double)p[0], y = (double)p[1], z = (double)p[2];
                    if (double.IsNaN(x) || double.IsNaN(y) || double.IsNaN(z) || double.IsInfinity(x) || double.IsInfinity(y) || double.IsInfinity(z))
                        Problem("nan", kv.Key, $"{kv.Key}'s position is not a number ({x}, {y}, {z})");
                    else if (y < Plan.KillY)
                        Problem("out", kv.Key, $"{kv.Key} fell out of the world (y {y:0.#} < kill_y {Plan.KillY})");
                }
                Frame++;
                OwnSeconds += Time.realtimeSinceStartupAsDouble - t0;
                OwnBytes += Math.Max(0, GC.GetTotalMemory(false) - m0);
                if (Done || Frame >= Plan.Frames || (Plan.StopOnError && (Errors.Count > 0 || Problems.Count > 0))) End();
            }
            catch (Exception e)
            {
                Errors.Add(new Dictionary<string, object> { ["frame"] = Frame, ["text"] = "gv: " + e.Message, ["where"] = "" });
                End();
            }
        }

        void Problem(string kind, string key, string text)
        {
            if (Problems.Any(p => (string)p["kind"] == kind && (string)p["key"] == key)) return;
            Problems.Add(new Dictionary<string, object> { ["frame"] = Frame, ["kind"] = kind, ["key"] = key, ["text"] = text });
        }

        void End()
        {
            finished = true;
            var data = new Dictionary<string, object>
            {
                ["scene"] = Plan.Scene, ["seed"] = Plan.Seed, ["frames"] = Frame, ["errors"] = Errors.Cast<object>().ToList(),
                ["problems"] = Problems.Cast<object>().ToList(), ["snapshots"] = Snapshots, ["watched"] = Watched, ["end"] = Snapshot(),
                ["events"] = Played.Select(e => (object)e.ToJson()).ToList(), ["extra"] = Extra,
            };
            Application.logMessageReceived -= OnLog;
            try
            {
                PlayerLoop.SetPlayerLoop(original);
                foreach (var d in devices) InputSystem.RemoveDevice(d);
                if (oldSettings != null) InputSystem.settings = oldSettings;
                Time.captureFramerate = 0;
            }
            catch (Exception e)
            {
                Debug.LogWarning("gv: cleaning up after the run: " + e.Message);
            }
            done(data);
        }
    }
}
