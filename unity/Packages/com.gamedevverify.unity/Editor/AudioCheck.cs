using System.Collections.Generic;
using System.IO;
using System.Linq;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;

namespace GameDevVerify
{
    /// <summary>
    /// gv-unity audio CONFIG: Unity's side of the audio check. Hands each sound's samples to core/audio.py, which
    /// measures loudness and peaks per category (the same as Godot's audio audit), and checks what only Unity
    /// knows: every AudioSource in the scenes and prefabs, and which sounds nothing uses.
    ///   audio_heard_everywhere  a 3D source with Logarithmic rolloff is still loud at its max distance; Unity
    ///                           stops lowering it there, so the whole level hears it                    FAIL
    ///   audio_range             a 3D source heard nearer or farther than range_3d                       WARN
    ///   audio_bus               a source isn't on the mixer group bus_for asks for                      WARN
    ///   audio_unused            a sound nothing refers to (no scene, prefab, asset, or name in code)    NOTE
    /// Config (verify/audio.json): "files": ["Assets/Audio/**"], "scenes": ["Assets/Scenes/*.unity"] (default
    /// all), "categories": {...} (see core/audio.py), "bus_for": {"*click*": "UI"}, "range_3d": [5, 120],
    /// "audible_db": -40, "max_seconds": 30.
    /// </summary>
    public static class AudioCheck
    {
        public static Result Run(string[] args, Dictionary<string, object> config)
        {
            var r = new Result { Partial = true };
            var files = Gv.Find(Gv.Strings(config, "files").DefaultIfEmpty("Assets/**/*.wav").ToList())
                .Where(p => AssetDatabase.GetMainAssetTypeAtPath(p) == typeof(AudioClip)).ToList();
            string folder = Path.Combine(Gv.Project, "reports", "gv", "audio");
            Directory.CreateDirectory(folder);
            foreach (var f in Directory.GetFiles(folder, "*.f32")) File.Delete(f);
            float maxSeconds = (float)Gv.Number(config, "max_seconds", 30);
            var sounds = new List<object>();
            foreach (string path in files)
            {
                var clip = AssetDatabase.LoadAssetAtPath<AudioClip>(path);
                if (clip.length > maxSeconds)
                {
                    r.Lines.Add($"{Path.GetFileName(path),-30} not measured (longer than {maxSeconds:0} s)");
                    continue;
                }
                if (clip.loadState != AudioDataLoadState.Loaded) clip.LoadAudioData();
                var data = new float[clip.samples * clip.channels];
                if (data.Length == 0 || !clip.GetData(data, 0))
                {
                    r.Lines.Add($"{Path.GetFileName(path),-30} not measured (Unity gave no samples: its Load Type is {(AssetImporter.GetAtPath(path) as AudioImporter)?.defaultSampleSettings.loadType})");
                    continue;
                }
                string name = sounds.Count + ".f32";
                var bytes = new byte[data.Length * 4];
                System.Buffer.BlockCopy(data, 0, bytes, 0, bytes.Length);
                File.WriteAllBytes(Path.Combine(folder, name), bytes);
                sounds.Add(new Dictionary<string, object>
                {
                    ["path"] = path, ["samples"] = name, ["rate"] = clip.frequency, ["channels"] = clip.channels, ["seconds"] = clip.length,
                });
            }
            Unused(files, r);
            int sources = Sources(config, r);
            r.Count = sources;
            r.LookedAt = $"Looked at {files.Count} sound(s) and {sources} AudioSource(s).";
            File.WriteAllText(Path.Combine(folder, "engine.json"), Json.Write(new Dictionary<string, object>
            {
                ["count"] = r.Count, ["lines"] = r.Lines.Cast<object>().ToList(), ["looked_at"] = r.LookedAt, ["sounds"] = sounds,
                ["findings"] = r.Findings.Select(f => (object)new Dictionary<string, object>
                {
                    ["check"] = f.Check, ["level"] = f.Level, ["fixer"] = f.Fixer, ["text"] = f.Text, ["node"] = f.Node,
                }).ToList(),
            }));
            r.Lines.Clear();
            r.Findings.Clear();  // core/audio.py prints them with its own
            return r;
        }

        /// <summary>Sounds no scene, prefab or other asset depends on, and whose name the code never mentions.</summary>
        static void Unused(List<string> files, Result r)
        {
            var users = AssetDatabase.GetAllAssetPaths().Where(p => p.StartsWith("Assets/") && !files.Contains(p) && !AssetDatabase.IsValidFolder(p)
                && !p.EndsWith(".cs") && AssetDatabase.GetMainAssetTypeAtPath(p) != typeof(AudioClip)).ToArray();
            var used = new HashSet<string>(AssetDatabase.GetDependencies(users, true));
            string code = string.Join("\n", Directory.GetFiles(Path.Combine(Gv.Project, "Assets"), "*.cs", SearchOption.AllDirectories).Select(File.ReadAllText));
            foreach (string f in files)
                if (!used.Contains(f) && !code.Contains("\"" + Path.GetFileNameWithoutExtension(f)) && !code.Contains("/" + Path.GetFileNameWithoutExtension(f) + "\""))
                    r.Findings.Add(new Finding("audio_unused", Finding.Note, "sound", $"{Path.GetFileName(f)}: no scene, prefab or asset uses it and no script names it (delete it, or it ships for nothing)").On(f));
        }

        static int Sources(Dictionary<string, object> config, Result r)
        {
            var scenes = Gv.Find(Gv.Strings(config, "scenes").DefaultIfEmpty("Assets/**/*.unity").ToList());
            var prefabs = AssetDatabase.FindAssets("t:Prefab", new[] { "Assets" }).Select(AssetDatabase.GUIDToAssetPath).ToList();
            var range = config.TryGetValue("range_3d", out var rv) && rv is List<object> rl && rl.Count == 2
                ? new Vector2(System.Convert.ToSingle(rl[0]), System.Convert.ToSingle(rl[1])) : new Vector2(0, float.PositiveInfinity);
            float audible = (float)Gv.Number(config, "audible_db", -40);
            var busFor = Gv.Object(config, "bus_for");
            int count = 0;
            void Check(AudioSource s, string where)
            {
                count++;
                string clip = s.clip != null ? AssetDatabase.GetAssetPath(s.clip) : "";
                string label = $"{where}: {LoadCheck.PathOf(s.gameObject)}";
                foreach (var kv in busFor)
                    if (clip.Length > 0 && Gv.Glob(clip, kv.Key))
                    {
                        string group = s.outputAudioMixerGroup != null ? s.outputAudioMixerGroup.name : null;
                        if (group != kv.Value as string)
                            r.Findings.Add(new Finding("audio_bus", Finding.Warn, "sound",
                                $"{label} plays {Path.GetFileName(clip)} {(group == null ? "on no mixer group" : $"on the {group} group")}; {kv.Key} sounds go to {kv.Value} (its volume slider won't reach it)").On(label));
                        break;
                    }
                if (s.spatialBlend < 0.5f) return;
                float heard = HeardTo(s, audible);
                if (float.IsPositiveInfinity(heard))
                    r.Findings.Add(new Finding("audio_heard_everywhere", Finding.Fail, "sound",
                        $"{label} is a 3D sound heard everywhere: with {s.rolloffMode} rolloff it is still {20 * Mathf.Log10(Mathf.Max(1e-6f, Gain(s, s.maxDistance) * s.volume)):0} dB at its max distance ({s.maxDistance:0.#} m), and Unity stops lowering it there (use Linear rolloff, or a larger max distance)").On(label));
                else if (heard < range.x || heard > range.y)
                    r.Findings.Add(new Finding("audio_range", Finding.Warn, "sound",
                        $"{label} is heard to {heard:0} m; 3D sounds should carry {range.x:0} to {range.y:0} m ({(heard < range.x ? (s.rolloffMode == AudioRolloffMode.Logarithmic ? "too short: raise Min Distance" : "too short: raise Max Distance") : "too far: lower Max Distance")})").On(label));
            }
            foreach (string scene in scenes)
            {
                EditorSceneManager.OpenScene(scene, OpenSceneMode.Single);
                foreach (var s in Object.FindObjectsByType<AudioSource>(FindObjectsInactive.Include, FindObjectsSortMode.InstanceID)) Check(s, Path.GetFileName(scene));
            }
            foreach (string p in prefabs)
            {
                var root = AssetDatabase.LoadAssetAtPath<GameObject>(p);
                if (root == null) continue;
                foreach (var s in root.GetComponentsInChildren<AudioSource>(true)) Check(s, Path.GetFileName(p));
            }
            return count;
        }

        /// <summary>The source's rolloff gain at distance d (0..1), as Unity applies it.</summary>
        static float Gain(AudioSource s, float d)
        {
            float min = Mathf.Max(0.01f, s.minDistance), max = Mathf.Max(min, s.maxDistance);
            switch (s.rolloffMode)
            {
                case AudioRolloffMode.Logarithmic:
                    return Mathf.Clamp01(min / Mathf.Clamp(d, min, max));
                case AudioRolloffMode.Linear:
                    return Mathf.Clamp01(1f - (Mathf.Clamp(d, min, max) - min) / Mathf.Max(1e-3f, max - min));
                default:
                    var curve = s.GetCustomCurve(AudioSourceCurveType.CustomRolloff);
                    return Mathf.Clamp01(curve.Evaluate(Mathf.Clamp01(d / max)));
            }
        }

        /// <summary>How far the source is heard above level_db; infinity when it is still above at max distance.</summary>
        static float HeardTo(AudioSource s, float levelDb)
        {
            float level = Mathf.Pow(10f, levelDb / 20f);
            if (Gain(s, s.maxDistance) * s.volume > level) return float.PositiveInfinity;
            float lo = 0f, hi = s.maxDistance;
            for (int i = 0; i < 40; i++)
            {
                float mid = (lo + hi) / 2f;
                if (Gain(s, mid) * s.volume > level) lo = mid; else hi = mid;
            }
            return lo;
        }
    }
}
