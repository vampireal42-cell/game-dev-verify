using System.Collections.Generic;
using System.IO;
using System.Linq;
using UnityEditor;
using UnityEditor.Build.Reporting;

namespace GameDevVerify
{
    /// <summary>gv-unity coop builds the player its peers run, with this: the coop config's "scenes" (the first is
    /// the one that starts), for this machine (Windows, macOS or Linux), into builds/gv-coop/.</summary>
    public static class CoopBuild
    {
        public static Result Run(string[] args, Dictionary<string, object> config)
        {
            var r = new Result();
            var scenes = Gv.Strings(config, "scenes");
            if (scenes.Count == 0) { r.Error = "set \"scenes\" in the coop config (the first one starts)"; return r; }
            var missing = scenes.Where(s => !File.Exists(Path.Combine(Gv.Project, s))).ToList();
            if (missing.Count > 0) { r.Error = "no scene " + string.Join(", ", missing); return r; }
            string exe = Gv.Arg(args, "--exe");
            var target = EditorUserBuildSettings.activeBuildTarget;
            var report = BuildPipeline.BuildPlayer(new BuildPlayerOptions
            {
                scenes = scenes.ToArray(), locationPathName = exe, target = target, options = BuildOptions.None,
                // GV_COOP_BUILD lets a project leave out what the smoke doesn't need (an asmdef's define constraint
                // "!GV_COOP_BUILD"), such as the example's scripts with a planted build-breaking bug.
                extraScriptingDefines = new[] { "GV_COOP_BUILD" },
            });
            r.Count = 1;
            if (report.summary.result != BuildResult.Succeeded)
            {
                r.Error = $"the build failed ({report.summary.result}, {report.summary.totalErrors} error(s)): see the Unity log";
                return r;
            }
            r.Lines.Add($"built {exe} ({report.summary.totalSize / 1048576.0:0.0} MB) from {string.Join(", ", scenes)}");
            r.LookedAt = "Built the player for the co-op smoke.";
            return r;
        }
    }
}
