using System.Collections.Generic;
using System.Linq;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;

namespace GameDevVerify
{
    /// <summary>
    /// gv-unity load [CONFIG] [--skip Assets/A,Assets/B]: opens every scene and prefab and loads every other
    /// asset under Assets/, and reports what a player or the build would hit:
    ///   load_error             an error or exception logged while it loaded                       FAIL
    ///   load_missing_script    a GameObject with a script that no longer exists                   FAIL
    ///   load_missing_reference a field that points at an object that was deleted                  FAIL
    ///   load_broken_asset      an asset file that doesn't load                                    FAIL
    ///   load_missing_shader    a material whose shader is missing (it renders pink)               FAIL
    /// Config (verify/load.json, optional): {"skip": ["Assets/ThirdParty"], "assets": true}
    /// --only-file FILE (gv-unity changed): only the paths listed in FILE and every asset that depends on one.
    /// </summary>
    public static class LoadCheck
    {
        public static Result Run(string[] args, Dictionary<string, object> config)
        {
            var r = new Result();
            var skip = Gv.Strings(config, "skip");
            string skipArg = Gv.Arg(args, "--skip");
            if (skipArg != null) skip.AddRange(skipArg.Split(','));
            string onlyFile = Gv.Arg(args, "--only-file");
            HashSet<string> only = onlyFile != null && System.IO.File.Exists(onlyFile)
                ? new HashSet<string>(System.IO.File.ReadAllLines(onlyFile).Select(l => l.Trim()).Where(l => l.Length > 0))
                : null;
            // An asset is wanted when it changed or depends on something that did (a scene using a changed script).
            bool Wanted(string path) => only == null || only.Contains(path) || AssetDatabase.GetDependencies(path, true).Any(only.Contains);
            bool Skipped(string path) => skip.Any(s => s.Length > 0 && path.StartsWith(s)) || !Wanted(path);
            if (EditorUtility.scriptCompilationFailed)
                r.Findings.Add(new Finding("load_compile", Finding.Fail, "code", "scripts have compile errors: Unity can't enter play mode or build"));

            var errors = new List<string>();
            void OnLog(string message, string stack, LogType type)
            {
                if ((type == LogType.Error || type == LogType.Exception || type == LogType.Assert) && !message.StartsWith(Gv.Prefix))
                    lock (errors) errors.Add(message.Split('\n')[0]);
            }
            Application.logMessageReceivedThreaded += OnLog;
            try
            {
                int scenes = 0, prefabs = 0, assets = 0;
                foreach (string path in Find("t:Scene").Where(p => !Skipped(p)))
                {
                    errors.Clear();
                    var scene = EditorSceneManager.OpenScene(path, OpenSceneMode.Single);
                    foreach (var root in scene.GetRootGameObjects()) Inspect(root, path, r);
                    Logged(path, errors, r);
                    scenes++;
                }
                EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Single);
                foreach (string path in Find("t:Prefab").Where(p => !Skipped(p)))
                {
                    errors.Clear();
                    GameObject root = null;
                    try { root = PrefabUtility.LoadPrefabContents(path); }
                    catch (System.Exception e) { errors.Add(e.Message); }
                    if (root != null)
                    {
                        Inspect(root, path, r);
                        PrefabUtility.UnloadPrefabContents(root);
                    }
                    else if (errors.Count == 0)
                        r.Findings.Add(new Finding("load_broken_asset", Finding.Fail, "code", $"{path} doesn't load as a prefab").On(path));
                    Logged(path, errors, r);
                    prefabs++;
                }
                if (!(config.TryGetValue("assets", out var a) && a is bool b && !b))
                {
                    foreach (string path in AssetDatabase.GetAllAssetPaths().Where(p => p.StartsWith("Assets/") && !Skipped(p)).OrderBy(p => p))
                    {
                        if (AssetDatabase.IsValidFolder(path) || path.EndsWith(".unity") || path.EndsWith(".prefab") || path.EndsWith(".cs"))
                            continue;
                        errors.Clear();
                        var main = AssetDatabase.LoadMainAssetAtPath(path);
                        if (main == null)
                            r.Findings.Add(new Finding("load_broken_asset", Finding.Fail, "code", $"{path} doesn't load (a ScriptableObject whose script is gone, or a broken import)").On(path));
                        else if (main is Material m && (m.shader == null || m.shader.name == "Hidden/InternalErrorShader"))
                            r.Findings.Add(new Finding("load_missing_shader", Finding.Fail, "art", $"{path}'s shader is missing: it renders pink").On(path));
                        Logged(path, errors, r);
                        assets++;
                    }
                }
                r.Count = scenes + prefabs + assets;
                r.Lines.Add($"{scenes} scene(s), {prefabs} prefab(s), {assets} other asset(s)"
                            + (only != null ? $", from {only.Count} changed file(s) and what depends on them" : ""));
                r.LookedAt = $"Looked at {scenes} scene(s), {prefabs} prefab(s) and {assets} other asset(s).";
            }
            finally
            {
                Application.logMessageReceivedThreaded -= OnLog;
            }
            return r;
        }

        static IEnumerable<string> Find(string filter) =>
            AssetDatabase.FindAssets(filter, new[] { "Assets" }).Select(AssetDatabase.GUIDToAssetPath).Distinct().OrderBy(p => p);

        static void Logged(string path, List<string> errors, Result r)
        {
            foreach (string e in errors.Distinct().Take(5))
                r.Findings.Add(new Finding("load_error", Finding.Fail, "code", $"{path}: {e}").On(path));
        }

        /// <summary>Missing scripts and deleted references on a GameObject and everything under it.</summary>
        public static void Inspect(GameObject go, string asset, Result r)
        {
            string where = $"{asset} {PathOf(go)}";
            int missing = GameObjectUtility.GetMonoBehavioursWithMissingScriptCount(go);
            if (missing > 0)
                r.Findings.Add(new Finding("load_missing_script", Finding.Fail, "code", $"{where} has {missing} missing script(s): the script was deleted or renamed").On(PathOf(go)));
            foreach (var c in go.GetComponents<Component>())
            {
                if (c == null) continue;
                var so = new SerializedObject(c);
                var p = so.GetIterator();
                while (p.NextVisible(true))
                {
                    if (p.propertyType == SerializedPropertyType.ObjectReference && p.objectReferenceValue == null && Points(p))
                        r.Findings.Add(new Finding("load_missing_reference", Finding.Fail, "code",
                            $"{where}: {c.GetType().Name}.{p.propertyPath} points at an object that was deleted").On(PathOf(go)));
                }
            }
            foreach (Transform child in go.transform) Inspect(child.gameObject, asset, r);
        }

        /// <summary>The field holds a reference (to an object that no longer loads), rather than being empty.</summary>
        static bool Points(SerializedProperty p)
        {
#if UNITY_6000_3_OR_NEWER
            return p.objectReferenceEntityIdValue.IsValid();
#else
            return p.objectReferenceInstanceIDValue != 0;
#endif
        }

        public static string PathOf(GameObject go)
        {
            string path = go.name;
            for (var t = go.transform.parent; t != null; t = t.parent) path = t.name + "/" + path;
            return path;
        }
    }
}
