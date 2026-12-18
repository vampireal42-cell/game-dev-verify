using System;
using System.Collections.Generic;
using System.IO;
using UnityEditor;
using UnityEngine;

namespace GameDevVerify
{
    /// <summary>
    /// A warm editor: gv-unity warm starts
    ///   Unity -batchmode -nographics -projectPath P -executeMethod GameDevVerify.Server.Start -logFile L -gvserve
    /// and the editor stays open, running one check at a time as gv-unity asks for them (Library/gv_serve/request.json),
    /// so a gate's checks share one editor start. Each check's answer goes to reply.json; its GV| lines go to the log,
    /// where gv-unity reads them as it would from an editor of its own. Before each check the editor picks up what
    /// changed (AssetDatabase.Refresh), so edits made between checks count. It quits on a "stop" request, or by itself
    /// after a while with none (idle, 300 s by default).
    /// </summary>
    [InitializeOnLoad]
    public static class Server
    {
        public static string Folder => Path.Combine(Gv.Project, "Library", "gv_serve");
        static string RequestPath => Path.Combine(Folder, "request.json");
        static string CurrentPath => Path.Combine(Folder, "current.json");
        static string ReplyPath => Path.Combine(Folder, "reply.json");
        static string ReadyPath => Path.Combine(Folder, "ready");

        /// <summary>True in an editor gv-unity warm started.</summary>
        public static bool On => Array.IndexOf(Environment.GetCommandLineArgs(), "-gvserve") >= 0 && Application.isBatchMode;

        static double lastWork;
        static string refreshedFor;  // the request this domain already picked up changes for

        static Server()
        {
            if (!On) return;
            lastWork = EditorApplication.timeSinceStartup;
            EditorApplication.update -= Poll;
            EditorApplication.update += Poll;
        }

        /// <summary>The -executeMethod entry: the static constructor did the work; this only says it's ready.</summary>
        public static void Start()
        {
            Directory.CreateDirectory(Folder);
            File.WriteAllText(ReadyPath, System.Diagnostics.Process.GetCurrentProcess().Id.ToString());
            Gv.Print("warm editor ready");
        }

        /// <summary>The arguments of the check running now (the command line's, for an editor of its own).</summary>
        public static string[] CurrentArgs()
        {
            if (!File.Exists(CurrentPath)) return new string[0];
            var doc = Json.Read(File.ReadAllText(CurrentPath)) as Dictionary<string, object>;
            var args = new List<string>();
            if (doc != null && doc.TryGetValue("args", out var a) && a is List<object> list)
                foreach (var x in list) args.Add(x?.ToString() ?? "");
            return args.ToArray();
        }

        /// <summary>The check is over: the answer goes to gv-unity, and the editor waits for the next one.</summary>
        public static void Reply(int code)
        {
            string id = "";
            if (File.Exists(CurrentPath))
            {
                var doc = Json.Read(File.ReadAllText(CurrentPath)) as Dictionary<string, object>;
                id = doc != null && doc.TryGetValue("id", out var v) ? v?.ToString() ?? "" : "";
                File.Delete(CurrentPath);
            }
            File.WriteAllText(ReplyPath + ".tmp", Json.Write(new Dictionary<string, object> { ["id"] = id, ["code"] = code }));
            if (File.Exists(ReplyPath)) File.Delete(ReplyPath);
            File.Move(ReplyPath + ".tmp", ReplyPath);
            Gv.Print("GV-DONE " + id);
            lastWork = EditorApplication.timeSinceStartup;
        }

        static void Poll()
        {
            if (File.Exists(CurrentPath) || EditorApplication.isPlayingOrWillChangePlaymode) return;  // a check is running
            if (EditorApplication.isCompiling || EditorApplication.isUpdating) return;
            if (!File.Exists(RequestPath))
            {
                var all = Environment.GetCommandLineArgs();
                int at = Array.IndexOf(all, "-gvidle");
                double idle = at >= 0 && at + 1 < all.Length && double.TryParse(all[at + 1], System.Globalization.NumberStyles.Float,
                    System.Globalization.CultureInfo.InvariantCulture, out var s) ? s : 300;
                if (EditorApplication.timeSinceStartup - lastWork > idle)
                {
                    Gv.Print("warm editor: idle, quitting");
                    Quit();
                }
                return;
            }
            Dictionary<string, object> request;
            try
            {
                request = Json.Read(File.ReadAllText(RequestPath)) as Dictionary<string, object>;
            }
            catch (IOException)
            {
                return;  // still being written
            }
            if (request == null) return;
            string id = request.TryGetValue("id", out var v) ? v?.ToString() ?? "" : "";
            var args = request.TryGetValue("args", out var a) && a is List<object> list ? list : new List<object>();
            if (args.Count > 0 && (args[0] as string) == "stop")
            {
                File.Delete(RequestPath);
                Gv.Print("warm editor: stopping");
                Quit();
                return;
            }
            if (refreshedFor != id)
            {
                // Pick up what changed since the last check. A script change compiles and reloads the domain
                // (this class starts again, refreshedFor is empty again, and the second refresh finds nothing new).
                refreshedFor = id;
                AssetDatabase.Refresh(ImportAssetOptions.ForceSynchronousImport);
                return;
            }
            File.Move(RequestPath, CurrentPath);
            if (EditorUtility.scriptCompilationFailed)
            {
                Gv.Print("NOT RUN: the project's scripts don't compile (the errors are in the log above)");
                Reply(2);
                return;
            }
            Gv.Print("GV-START " + id);
            Gv.Run();
        }

        static void Quit()
        {
            EditorApplication.update -= Poll;
            foreach (var p in new[] { ReadyPath, CurrentPath, RequestPath })
                if (File.Exists(p)) File.Delete(p);
            EditorApplication.Exit(0);
        }
    }
}
