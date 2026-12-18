using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.Profiling;

namespace GameDevVerify
{
    /// <summary>
    /// gv-unity startup [CONFIG]: opens each scene after unloading what the last one left, and measures how long
    /// the load took, how much memory it added, roughly how much texture memory it needs, and which files it
    /// pulls in are biggest. Players wait through every one of these loads, on slower disks than yours.
    /// The editor's load is not a build's (no Awake or Start runs, assets come from the editor's import cache):
    /// a guide to compare scenes and to catch a scene that suddenly got heavy, not a promise.
    /// Config (verify/startup.json; optional: the build's first scene by default):
    ///   {"scenes": ["Assets/Scenes/Main.unity"], "budget_ms": 3000, "memory_mb": 1024, "texture_mb": 512,
    ///    "big_file_mb": 50, "biggest": 5, "repeats": 2 (the fastest counts)}
    /// Findings: startup_scene (fail), startup_slow (fail), startup_memory (fail), startup_textures (warn),
    /// startup_big_file (note). The same as Godot's.
    /// </summary>
    public static class StartupCheck
    {
        public static Result Run(string[] args, Dictionary<string, object> c)
        {
            var r = new Result();
            var scenes = Gv.Strings(c, "scenes");
            if (scenes.Count == 0)
                scenes = EditorBuildSettings.scenes.Where(s => s.enabled).Select(s => s.path).Take(1).ToList();
            if (scenes.Count == 0)
            {
                r.Error = "no scenes: list them in \"scenes\" (the build settings list none)";
                return r;
            }
            double budget = Gv.Number(c, "budget_ms", 3000), memBudget = Gv.Number(c, "memory_mb", 1024), texBudget = Gv.Number(c, "texture_mb", 512);
            foreach (var path in scenes)
            {
                string name = Path.GetFileName(path);
                if (AssetDatabase.LoadAssetAtPath<SceneAsset>(path) == null)
                {
                    r.Findings.Add(new Finding("startup_scene", Finding.Fail, "", $"can't find {path}").On(path));
                    continue;
                }
                double best = double.MaxValue, memory = 0;
                for (int i = 0; i < Math.Max(1, (int)Gv.Number(c, "repeats", 2)); i++)
                {
                    EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Single);
                    EditorUtility.UnloadUnusedAssetsImmediate();
                    GC.Collect();
                    long before = Profiler.GetTotalAllocatedMemoryLong();
                    var watch = System.Diagnostics.Stopwatch.StartNew();
                    EditorSceneManager.OpenScene(path, OpenSceneMode.Single);
                    watch.Stop();
                    if (watch.Elapsed.TotalMilliseconds < best)
                    {
                        best = watch.Elapsed.TotalMilliseconds;
                        memory = Math.Max(0, Profiler.GetTotalAllocatedMemoryLong() - before) / 1048576.0;
                    }
                }
                r.Count++;
                var deps = AssetDatabase.GetDependencies(path, true)  // what the scene loads: scripts are compiled code, not files it reads
                    .Where(d => d != path && File.Exists(Path.Combine(Gv.Project, d)) && AssetDatabase.GetMainAssetTypeAtPath(d) != typeof(MonoScript))
                    .Select(d => (path: d, mb: new FileInfo(Path.Combine(Gv.Project, d)).Length / 1048576.0)).ToList();
                double tex = 0;
                foreach (var d in deps)
                    if (AssetDatabase.GetMainAssetTypeAtPath(d.path) is Type t && typeof(Texture).IsAssignableFrom(t))
                        tex += Profiler.GetRuntimeMemorySizeLong(AssetDatabase.LoadAssetAtPath<Texture>(d.path)) / 1048576.0;
                double disk = deps.Sum(d => d.mb);
                r.Lines.Add($"{name,-24} load {best,6:0} ms, +{memory:0.0} MB memory, ~{tex:0.00} MB textures, {deps.Count} file(s) {disk:0.00} MB on disk");
                foreach (var d in deps.OrderByDescending(d => d.mb).Take((int)Gv.Number(c, "biggest", 5)))
                {
                    r.Lines.Add($"    {d.mb * 1024,9:0.0} KB  {d.path}");
                    if (d.mb >= Gv.Number(c, "big_file_mb", 50))
                        r.Findings.Add(new Finding("startup_big_file", Finding.Note, "art", $"{name} pulls in {d.path}, {d.mb:0.0} MB on disk").On(d.path));
                }
                if (best > budget)
                    r.Findings.Add(new Finding("startup_slow", Finding.Fail, "code", $"{name} takes {best:0} ms to load in the editor, budget {budget:0} ms").On(path));
                if (memory > memBudget)
                    r.Findings.Add(new Finding("startup_memory", Finding.Fail, "code", $"{name} adds {memory:0} MB of memory, budget {memBudget:0} MB").On(path));
                if (tex > texBudget)
                    r.Findings.Add(new Finding("startup_textures", Finding.Warn, "art", $"{name}'s textures need about {tex:0} MB, budget {texBudget:0} MB (smaller or compressed textures, fewer 4K maps)").On(path));
                r.Data[path] = new Dictionary<string, object> { ["load_ms"] = Math.Round(best, 1), ["memory_mb"] = Math.Round(memory, 1), ["texture_mb"] = Math.Round(tex, 1), ["files"] = deps.Count, ["disk_mb"] = Math.Round(disk, 2) };
            }
            r.LookedAt = $"Looked at {r.Count} scene(s), each opened after unloading the last.";
            return r;
        }
    }
}
