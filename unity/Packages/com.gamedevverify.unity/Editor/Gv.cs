using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using UnityEditor;
using UnityEngine;

namespace GameDevVerify
{
    /// <summary>
    /// The command-line entry: gv-unity (bin/gv-unity.py) starts
    ///   Unity -batchmode -nographics -projectPath P -executeMethod GameDevVerify.Gv.Run -logFile L -gv COMMAND [args]
    /// and Unity quits with the check's exit code: 0 passed, 1 failed, 2 not run.
    /// Lines meant for the person start with "GV| " in the log; the wrapper prints only those.
    /// </summary>
    public static class Gv
    {
        public const string Prefix = "GV| ";
        static readonly Dictionary<string, Func<string[], Dictionary<string, object>, Result>> Checks =
            new Dictionary<string, Func<string[], Dictionary<string, object>, Result>>
            {
                ["load"] = LoadCheck.Run,
                ["physics"] = PhysicsCheck.Run,
                ["input"] = InputCheck.Run,
                ["level"] = LevelCheck.Run,
                ["anim"] = AnimCheck.Run,
                ["save"] = SaveCheck.Run,
                ["shots"] = ShotsCheck.Run,
                ["assets"] = AssetsCheck.Run,
                ["audio"] = AudioCheck.Run,
                ["measure"] = MeasureCheck.Run,
                ["startup"] = StartupCheck.Run,
                ["pieces"] = PiecesCheck.Run,
                ["sheet"] = SheetCheck.Run,
                ["anim2d"] = AnimCheck2D.Run,
                ["fit"] = FitCheck.Run,
                ["fitapply"] = FitCheck.Apply,
                ["coopbuild"] = CoopBuild.Run,
#if GV_PHYSICS2D
                ["level2d"] = LevelCheck2D.Run,
#endif
#if GV_TILEMAP
                ["tiles"] = TilesCheck.Run,
#endif
            };

        /// <summary>Checks in other assemblies (compiled only when their package is there) add themselves here.</summary>
        public static void Register(string name, Func<string[], Dictionary<string, object>, Result> check) => Checks[name] = check;

        /// <summary>Checks that run in play mode: they start, return, and finish later themselves (PlayRunner).</summary>
        static readonly Dictionary<string, Action<string[], Dictionary<string, object>>> PlayChecks =
            new Dictionary<string, Action<string[], Dictionary<string, object>>>();

        public static void RegisterPlay(string name, Action<string[], Dictionary<string, object>> start) => PlayChecks[name] = start;

        /// <summary>RunCommand's answer for a check that is still running: Run doesn't exit Unity.</summary>
        public const int Pending = -1;

        public static string Project => Path.GetDirectoryName(Application.dataPath);

        public static void Print(string line) =>
            Debug.LogFormat(LogType.Log, LogOption.NoStacktrace, null, "{0}{1}", Prefix, line);

        public static void Run()
        {
            int code;
            try
            {
                code = RunCommand(Args());
            }
            catch (Exception e)
            {
                Print("  " + e);
                Print("NOT RUN: the check stopped with an exception");
                code = 2;
            }
            if (code != Pending) Done(code);
        }

        /// <summary>The check is over: Unity quits with its exit code, or a warm editor replies and waits for the next.</summary>
        public static void Done(int code)
        {
            if (Server.On) Server.Reply(code);
            else EditorApplication.Exit(code);
        }

        /// <summary>Everything after -gv on Unity's command line.</summary>
        public static string[] Args()
        {
            if (Server.On) return Server.CurrentArgs();
            var all = Environment.GetCommandLineArgs();
            int at = Array.IndexOf(all, "-gv");
            return at < 0 ? new string[0] : all.Skip(at + 1).ToArray();
        }

        public static int RunCommand(string[] args)
        {
            if (args.Length > 0 && args[0] == "ui" && !Checks.ContainsKey("ui"))
            {
                Print("UI NOT RUN: the ui check needs the uGUI package (com.unity.ugui) in the project");
                return 2;
            }
            if (args.Length > 0 && (args[0] == "level2d" || args[0] == "tiles") && !Checks.ContainsKey(args[0]))
            {
                Print($"{args[0].ToUpperInvariant()} NOT RUN: it needs the {(args[0] == "tiles" ? "Tilemap" : "Physics 2D")} built-in package (Package Manager, Built-in)");
                return 2;
            }
            var play = new[] { "monkey", "determinism", "replay", "bot", "perf", "soak" };
            if (args.Length > 0 && play.Contains(args[0]) && !PlayChecks.ContainsKey(args[0]))
            {
                Print($"{args[0].ToUpperInvariant()} NOT RUN: the play checks drive the game through the Input System: add com.unity.inputsystem (it ships with Unity 6) and set Active Input Handling to Input System or Both");
                return 2;
            }
            if (args.Length == 0 || !(Checks.ContainsKey(args[0]) || PlayChecks.ContainsKey(args[0])))
            {
                Print("unknown command: " + (args.Length > 0 ? args[0] : "(none)") + "; known: " + string.Join(", ", Checks.Keys.Concat(PlayChecks.Keys)));
                return 2;
            }
            string name = args[0];
            var rest = args.Skip(1).ToArray();
            var config = new Dictionary<string, object>();
            string configPath = Arg(rest, "--config");
            if (configPath != null)
            {
                string path = Path.IsPathRooted(configPath) ? configPath : Path.Combine(Project, configPath);
                try
                {
                    config = Json.Read(File.ReadAllText(path)) as Dictionary<string, object> ?? throw new FormatException("not a JSON object");
                }
                catch (Exception e)
                {
                    Print($"  can't read {configPath}: {e.Message}");
                    Print(name.ToUpperInvariant() + " NOT RUN");
                    return 2;
                }
            }
            if (PlayChecks.TryGetValue(name, out var start))
            {
                start(rest, config);
                return Pending;
            }
            var result = Checks[name](rest, config);
            string outPath = Arg(rest, "--out");
            if (outPath != null && !Path.IsPathRooted(outPath)) outPath = Path.Combine(Project, outPath);
            return Report.Finish(name, result, config, Project, outPath);
        }

        public static string Arg(string[] args, string name, string fallback = null)
        {
            int at = Array.IndexOf(args, name);
            return at >= 0 && at + 1 < args.Length ? args[at + 1] : fallback;
        }

        public static List<string> Strings(Dictionary<string, object> config, string key) =>
            config.TryGetValue(key, out var v) && v is List<object> list ? list.Select(x => x?.ToString() ?? "").ToList() : new List<string>();

        public static List<Dictionary<string, object>> Objects(Dictionary<string, object> config, string key) =>
            config.TryGetValue(key, out var v) && v is List<object> list ? list.OfType<Dictionary<string, object>>().ToList() : new List<Dictionary<string, object>>();

        public static Dictionary<string, object> Object(Dictionary<string, object> config, string key) =>
            config.TryGetValue(key, out var v) && v is Dictionary<string, object> d ? d : new Dictionary<string, object>();

        /// <summary>Glob match on asset paths: * within a folder name, ** across folders, ? one character.
        /// A pattern with no folder part matches the file name anywhere.</summary>
        public static bool Glob(string path, string pattern)
        {
            if (!pattern.Contains("/")) path = path.Substring(path.LastIndexOf('/') + 1);
            string rx = "^" + System.Text.RegularExpressions.Regex.Escape(pattern).Replace("\\*\\*/", "(.*/)?").Replace("\\*\\*", ".*")
                .Replace("\\*", "[^/]*").Replace("\\?", "[^/]") + "$";
            return System.Text.RegularExpressions.Regex.IsMatch(path, rx, System.Text.RegularExpressions.RegexOptions.IgnoreCase);
        }

        public static bool AnyGlob(string path, IEnumerable<string> patterns) => patterns.Any(p => Glob(path, p));

        /// <summary>Asset paths under Assets matching any pattern (relative to the project, like "Assets/Art/**/*.fbx").</summary>
        public static List<string> Find(IEnumerable<string> patterns) =>
            UnityEditor.AssetDatabase.GetAllAssetPaths().Where(p => p.StartsWith("Assets/") && AnyGlob(p, patterns)).OrderBy(p => p).ToList();

        public static double Number(Dictionary<string, object> config, string key, double fallback) =>
            config.TryGetValue(key, out var v) && v is double d ? d : fallback;
    }
}
