using System.Collections.Generic;
using System.IO;
using System.Linq;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;

namespace GameDevVerify
{
    /// <summary>
    /// gv-unity anim2d CONFIG: a 2D character's animations, as Godot's anim2d (world units, y up).
    /// Bone clips (the clips of its Animator, sampled at "fps" with AnimationClip.SampleAnimation):
    ///   foot_sink / foot_float   the lowest foot below "floor_y", or never down to it (not for "airborne" clips)  FAIL
    ///   pop                      a bone turning more than limits.pop_deg in one frame                            WARN
    ///   loop                     a looping clip whose last frame doesn't meet its first                          WARN
    ///   held_grip                a held item's grip drifting more than max_gap from its hand                     FAIL
    /// Sprite-swap clips (keys on a SpriteRenderer's sprite): every frame is listed for gv-unity, which reads the
    /// pixels: frame_size, frame_baseline, frame_empty (core/anim2d.py).
    /// Config (verify/anim2d.json):
    ///   {"scene": "Assets/Prefabs/Hero2D.prefab", "skeleton": "Rig" (bones: every transform under it),
    ///    "clips": [], "skip_clips": [], "fps": 30, "floor_y": 0, "feet": ["FootL", "FootR"], "airborne": ["Jump"],
    ///    "held": [{"item": "Rig/Hand/Sword", "grip": "Grip", "hand": "Hand", "max_gap": 0.05}],
    ///    "limits": {"sink": 0.03, "float": 0.06, "pop_deg": 30, "loop_dist": 0.03, "loop_deg": 5, "baseline_px": 1, "alpha": 0.5}}
    /// </summary>
    public static class AnimCheck2D
    {
        public static Result Run(string[] args, Dictionary<string, object> config)
        {
            var r = new Result { Partial = true };
            string path = config.TryGetValue("scene", out var s) ? s as string ?? "" : "";
            var prefab = AssetDatabase.LoadAssetAtPath<GameObject>(path);
            if (prefab == null) { r.Error = $"character not found: {path} (set \"scene\" to a prefab)"; return r; }
            EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Single);
            var root = (GameObject)PrefabUtility.InstantiatePrefab(prefab);
            root.transform.SetPositionAndRotation(Vector3.zero, Quaternion.identity);
            var findings = new List<object>();
            var lines = new List<object>();
            var sprites = new List<object>();
            int clipsSeen = 0, framesLooked = 0;
            void Add(string code, string level, string text) => findings.Add(new Dictionary<string, object>
                { ["check"] = code, ["level"] = level, ["fixer"] = "animation", ["text"] = text, ["node"] = path });
            try
            {
                var clips = Clips(root);
                var only = Gv.Strings(config, "clips");
                var skip = Gv.Strings(config, "skip_clips");
                clips = clips.Where(c => !skip.Contains(c.name) && (only.Count == 0 || only.Contains(c.name))).ToList();
                // Sprite swaps.
                foreach (var clip in clips)
                    foreach (var binding in AnimationUtility.GetObjectReferenceCurveBindings(clip).Where(b => b.type == typeof(SpriteRenderer) && b.propertyName == "m_Sprite"))
                    {
                        var frames = new List<object>();
                        foreach (var key in AnimationUtility.GetObjectReferenceCurve(clip, binding))
                            frames.Add(key.value is Sprite sp ? Frame(sp) : null);
                        string where = string.IsNullOrEmpty(binding.path) ? root.name : binding.path;
                        sprites.Add(new Dictionary<string, object> { ["label"] = $"{where} \"{clip.name}\"", ["node"] = path, ["frames"] = frames });
                    }
                // Bones.
                string skeletonName = config.TryGetValue("skeleton", out var sk) ? sk as string : null;
                Transform skeleton = string.IsNullOrEmpty(skeletonName) ? null : Find(root.transform, skeletonName);
                if (!string.IsNullOrEmpty(skeletonName) && skeleton == null) Add("anim2d", "fail", $"no skeleton '{skeletonName}' under {root.name}");
                if (skeleton != null)
                {
                    var bones = skeleton.GetComponentsInChildren<Transform>(true).Where(t => t != skeleton).ToList();
                    var rest = bones.ToDictionary(b => b, b => (b.localPosition, b.localRotation, b.localScale));
                    var feet = new List<Transform>();
                    foreach (var name in Gv.Strings(config, "feet"))
                    {
                        var f = Find(skeleton, name);
                        if (f == null) Add("anim2d", "fail", $"no foot bone '{name}' under {skeleton.name}"); else feet.Add(f);
                    }
                    float fps = (float)Gv.Number(config, "fps", 30);
                    foreach (var clip in clips.Where(c => AnimationUtility.GetCurveBindings(c).Length > 0))
                    {
                        clipsSeen++;
                        foreach (var kv in rest) { kv.Key.localPosition = kv.Value.Item1; kv.Key.localRotation = kv.Value.Item2; kv.Key.localScale = kv.Value.Item3; }
                        bool looping = AnimationUtility.GetAnimationClipSettings(clip).loopTime;
                        int steps = Mathf.Max(1, Mathf.CeilToInt(clip.length * fps));
                        var samples = new List<Sample>();
                        for (int i = 0; i <= steps; i++)
                        {
                            float t = Mathf.Min(i / fps, clip.length - (looping ? 0.0005f : 0f));
                            clip.SampleAnimation(root, Mathf.Max(0f, t));
                            samples.Add(Take(root.transform, bones, feet, config));
                        }
                        framesLooked += samples.Count;
                        int before = findings.Count;
                        Judge(clip.name, samples, looping, config, Add);
                        lines.Add($"{("clip \"" + clip.name + "\""),-30} {samples.Count} frames" + (findings.Count == before ? "" : $"  ({findings.Count - before} problem(s))"));
                    }
                }
            }
            finally
            {
                Object.DestroyImmediate(root);
            }
            Directory.CreateDirectory(Report.Folder(Gv.Project));
            File.WriteAllText(Path.Combine(Report.Folder(Gv.Project), "anim2d_raw.json"), Json.Write(new Dictionary<string, object>
            {
                ["findings"] = findings, ["lines"] = lines, ["clips"] = clipsSeen, ["frames_looked"] = framesLooked, ["sprites"] = sprites,
            }));
            r.Count = framesLooked + sprites.Count;
            if (r.Count == 0) { r.Error = $"{path}: no clips with bones or sprite keys to look at (an Animator with a controller?)"; return r; }
            r.Lines.Add($"sampled {clipsSeen} bone clip(s), listed {sprites.Count} sprite animation(s); reading the frames next");
            return r;
        }

        class Sample
        {
            public Dictionary<Transform, float> Rot = new Dictionary<Transform, float>();
            public Dictionary<Transform, Vector2> Pos = new Dictionary<Transform, Vector2>();
            public float Foot = float.PositiveInfinity;
            public List<float> Gaps = new List<float>();
        }

        static Sample Take(Transform root, List<Transform> bones, List<Transform> feet, Dictionary<string, object> config)
        {
            var s = new Sample();
            foreach (var b in bones) { s.Rot[b] = b.eulerAngles.z; s.Pos[b] = b.position; }
            foreach (var f in feet) s.Foot = Mathf.Min(s.Foot, f.position.y);
            foreach (var h in Gv.Objects(config, "held"))
            {
                var item = Find(root, h.TryGetValue("item", out var it) ? it as string ?? "" : "");
                var hand = Find(root, h.TryGetValue("hand", out var hd) ? hd as string ?? "" : "");
                var grip = item != null ? Find(item, h.TryGetValue("grip", out var g) ? g as string ?? "Grip" : "Grip") : null;
                s.Gaps.Add(grip != null && hand != null ? Vector2.Distance(grip.position, hand.position) : -1f);
            }
            return s;
        }

        static void Judge(string clip, List<Sample> samples, bool looping, Dictionary<string, object> config, System.Action<string, string, string> add)
        {
            var limits = Gv.Object(config, "limits");
            float L(string k, double d) => (float)Gv.Number(limits, k, d);
            float floorY = (float)Gv.Number(config, "floor_y", 0);
            bool airborne = Gv.Strings(config, "airborne").Contains(clip);
            float worstSink = 0f, nearest = float.PositiveInfinity, worstPop = 0f;
            string popBone = "";
            int popFrame = 0;
            for (int i = 0; i < samples.Count; i++)
            {
                var s = samples[i];
                if (!float.IsInfinity(s.Foot))
                {
                    worstSink = Mathf.Max(worstSink, floorY - s.Foot);
                    nearest = Mathf.Min(nearest, Mathf.Abs(s.Foot - floorY));
                }
                if (i == 0) continue;
                foreach (var kv in s.Rot)
                {
                    float turn = Mathf.Abs(Mathf.DeltaAngle(samples[i - 1].Rot[kv.Key], kv.Value));
                    if (turn > worstPop) { worstPop = turn; popBone = kv.Key.name; popFrame = i; }
                }
            }
            if (Gv.Strings(config, "feet").Count > 0)
            {
                if (worstSink > L("sink", 0.03)) add("foot_sink", "fail", $"\"{clip}\": a foot goes {worstSink:0.###} below the floor");
                else if (!airborne && nearest > L("float", 0.06) && !float.IsInfinity(nearest))
                    add("foot_float", "fail", $"\"{clip}\": the feet never touch the floor (closest {nearest:0.###} above; list it in \"airborne\" if that's meant)");
            }
            if (worstPop > L("pop_deg", 30)) add("pop", "warn", $"\"{clip}\": {popBone} turns {worstPop:0}° in one frame (frame {popFrame})");
            if (looping && samples.Count > 1)
            {
                var a = samples[0];
                var b = samples[samples.Count - 1];
                var off = new List<string>();
                foreach (var kv in a.Rot)
                {
                    float deg = Mathf.Abs(Mathf.DeltaAngle(kv.Value, b.Rot[kv.Key])), dist = Vector2.Distance(a.Pos[kv.Key], b.Pos[kv.Key]);
                    if (deg > L("loop_deg", 5) || dist > L("loop_dist", 0.03)) off.Add($"{kv.Key.name} {deg:0}° {dist:0.###}");
                }
                if (off.Count > 0) add("loop", "warn", $"\"{clip}\" loops but its end doesn't meet its start: {string.Join(", ", off)}");
            }
            var held = Gv.Objects(config, "held");
            for (int h = 0; h < held.Count; h++)
            {
                float worst = samples.Max(s => s.Gaps[h]);
                if (worst > (float)Gv.Number(held[h], "max_gap", 0.05))
                    add("held_grip", "fail", $"\"{clip}\": {held[h]["item"]}'s grip drifts {worst:0.###} from {held[h]["hand"]}");
            }
        }

        static Transform Find(Transform root, string path)
        {
            if (string.IsNullOrEmpty(path)) return null;
            if (path.Contains("/")) return root.Find(path);
            return root.GetComponentsInChildren<Transform>(true).FirstOrDefault(t => t.name == path);
        }

        static List<AnimationClip> Clips(GameObject root)
        {
            var clips = new List<AnimationClip>();
            foreach (var a in root.GetComponentsInChildren<Animator>(true))
                if (a.runtimeAnimatorController != null) clips.AddRange(a.runtimeAnimatorController.animationClips);
            foreach (var a in root.GetComponentsInChildren<Animation>(true))
                foreach (AnimationState st in a) clips.Add(st.clip);
            return clips.Where(c => c != null).Distinct().OrderBy(c => c.name).ToList();
        }

        static Dictionary<string, object> Frame(Sprite sp)
        {
            string tex = AssetDatabase.GetAssetPath(sp.texture);
            float sx = 1f, sy = 1f;
            if (AssetImporter.GetAtPath(tex) is TextureImporter importer)
            {
                importer.GetSourceTextureWidthAndHeight(out int w0, out int h0);
                if (w0 > 0 && h0 > 0) { sx = w0 / (float)sp.texture.width; sy = h0 / (float)sp.texture.height; }
            }
            var rect = sp.rect;
            float texH = sp.texture.height * sy;
            return new Dictionary<string, object>
            {
                ["texture"] = Path.GetFullPath(Path.Combine(Gv.Project, tex)),
                ["rect"] = new List<object> { rect.x * sx, texH - (rect.y + rect.height) * sy, rect.width * sx, rect.height * sy },
                ["pivot_y"] = (rect.height - sp.pivot.y) * sy,
            };
        }
    }
}
