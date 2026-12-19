using System.Collections.Generic;
using System.IO;
using System.Linq;
using UnityEditor;
using UnityEngine;

namespace GameDevVerify
{
    /// <summary>
    /// gv-unity fit CONFIG [--write]: where each held item should sit in the hand (Godot's grip fit). The config is
    /// anim's (verify/anim.json, "characters"); per held item an optional "fit": {"clips": ["Aim*"], "frames": 12,
    /// "max_evals": 2500}. Unity samples the frames into reports/gv/fit_raw.json, core/grip_fit.py searches and
    /// reports the placement; --write then puts it on the item in the prefab (fitapply).
    /// </summary>
    public static class FitCheck
    {
        public static Result Run(string[] args, Dictionary<string, object> config)
        {
            var r = new Result { Partial = true };
            var chars = new List<object>();
            foreach (var ch in Gv.Objects(config, "characters"))
            {
                string path = AnimFrames.Str(ch, "prefab");
                var prefab = AssetDatabase.LoadAssetAtPath<GameObject>(path);
                if (prefab == null) { r.Error = $"no prefab at '{path}'"; return r; }
                var go = Object.Instantiate(prefab);
                try { chars.Add(SampleOne(go, prefab.name, ch, r)); }
                finally { Object.DestroyImmediate(go); }
            }
            if (chars.Count == 0) { r.Error = "no \"characters\" in the config (the anim config: a prefab, its held items)"; return r; }
            File.WriteAllText(Path.Combine(Report.Folder(Gv.Project), "fit_raw.json"), Json.Write(new Dictionary<string, object> { ["characters"] = chars }));
            r.Lines.Add($"sampled {r.Count} held item(s); searching next");
            return r;
        }

        static List<object> M(Quaternion q)
        {
            var m = Matrix4x4.Rotate(q);
            return new List<object>
            {
                new List<object> { (double)m.m00, (double)m.m01, (double)m.m02 },
                new List<object> { (double)m.m10, (double)m.m11, (double)m.m12 },
                new List<object> { (double)m.m20, (double)m.m21, (double)m.m22 },
            };
        }

        static Dictionary<string, object> T(Vector3 p, Quaternion q) => new Dictionary<string, object> { ["pos"] = AnimFrames.V(p), ["rot"] = M(q) };

        static Dictionary<string, object> SampleOne(GameObject go, string name, Dictionary<string, object> ch, Result r)
        {
            var root = go.transform;
            root.position = Vector3.zero;
            root.rotation = Quaternion.identity;
            var animator = go.GetComponentInChildren<Animator>();
            var player = animator != null ? animator.gameObject : go;
            var allClips = animator != null && animator.runtimeAnimatorController != null
                ? animator.runtimeAnimatorController.animationClips.Distinct().OrderBy(c => c.name).ToList() : new List<AnimationClip>();
            var smr = go.GetComponentInChildren<SkinnedMeshRenderer>();
            var skeleton = AnimFrames.Find(root, AnimFrames.Str(ch, "skeleton")) ?? (smr != null && smr.rootBone != null ? smr.rootBone : root);
            var radii = Gv.Object(ch, "radii");
            double bodyRadius = Gv.Number(ch, "body_radius", 0.07);
            var items = new List<object>();
            foreach (var spec in Gv.Objects(ch, "held"))
            {
                string itemPath = AnimFrames.Str(spec, "item");
                var item = AnimFrames.Find(root, itemPath);
                var hand = AnimFrames.Find(root, AnimFrames.Str(spec, "hand"));
                var outItem = new Dictionary<string, object> { ["item"] = itemPath, ["hand"] = AnimFrames.Str(spec, "hand") };
                items.Add(outItem);
                if (item == null || hand == null) { outItem["error"] = $"need the item '{itemPath}' and the hand bone '{AnimFrames.Str(spec, "hand")}'"; continue; }
                r.Count++;
                var fit = Gv.Object(spec, "fit");
                var want = Gv.Strings(fit, "clips");
                if (want.Count == 0) want = Gv.Strings(spec, "aim_clips").Concat(Gv.Strings(spec, "support_clips")).Distinct().ToList();
                if (want.Count == 0) want.Add("*");
                var clips = allClips.Where(c => want.Any(w => Gv.Glob(c.name, w))).ToList();
                int perClip = (int)Gv.Number(fit, "frames", 12);
                var ignore = Gv.Strings(spec, "ignore_bones");
                if (ignore.Count == 0) ignore.Add(AnimFrames.Str(spec, "hand"));
                var bones = skeleton.GetComponentsInChildren<Transform>(true).Where(t => t != item && !t.IsChildOf(item)).ToList();
                var rest = bones.Select(b => (b.localPosition, b.localRotation)).ToList();
                var sup = Gv.Object(spec, "support");
                var other = sup.Count > 0 ? AnimFrames.Find(root, AnimFrames.Str(sup, "hand")) : null;
                var forePoint = sup.Count > 0 ? AnimFrames.Find(item, AnimFrames.Str(sup, "point")) : null;
                var grip = AnimFrames.Find(item, AnimFrames.Str(spec, "grip")) ?? item;
                // Item space: the item's frame without its scale (its points carry the scale).
                Vector3 ToItem(Vector3 w) => Quaternion.Inverse(item.rotation) * (w - item.position);
                outItem["attached"] = item.parent == hand;
                outItem["t0"] = T(Quaternion.Inverse(hand.rotation) * (item.position - hand.position), Quaternion.Inverse(hand.rotation) * item.rotation);
                outItem["points"] = AnimFrames.PointsRaw(item).Select(p => (object)AnimFrames.V(ToItem(p))).ToList();
                outItem["grip"] = AnimFrames.V(ToItem(grip.position));
                outItem["fore"] = forePoint != null && other != null ? AnimFrames.V(ToItem(forePoint.position)) : null;
                outItem["barrel"] = AnimFrames.V(AnimFrames.Axis(AnimFrames.Str(spec, "barrel", "+z")));
                outItem["up"] = AnimFrames.V(AnimFrames.Axis(AnimFrames.Str(spec, "up", "+y")));
                var frames = new List<object>();
                foreach (var clip in clips)
                {
                    for (int i = 0; i < bones.Count; i++) { bones[i].localPosition = rest[i].localPosition; bones[i].localRotation = rest[i].localRotation; }
                    bool loops = clip.isLooping;
                    for (int k = 0; k < perClip; k++)
                    {
                        float t = clip.length * k / Mathf.Max(perClip - (loops ? 0 : 1), 1);
                        clip.SampleAnimation(player, Mathf.Min(t, clip.length));
                        root.position = Vector3.zero;
                        root.rotation = Quaternion.identity;
                        var segs = new List<object>();
                        foreach (var b in bones)
                        {
                            if (Gv.AnyGlob(b.name, ignore) || b == skeleton.parent) continue;
                            double rad = radii.TryGetValue(b.name, out var rv) ? System.Convert.ToDouble(rv) : bodyRadius;
                            foreach (Transform child in b)
                                if (bones.Contains(child) && Vector3.Distance(b.position, child.position) > 0.05f)
                                    segs.Add(new List<object> { AnimFrames.V(b.position), AnimFrames.V(child.position), rad, b.name });
                        }
                        frames.Add(new Dictionary<string, object>
                        {
                            ["clip"] = clip.name, ["t"] = (double)t, ["hand"] = T(hand.position, hand.rotation), ["palm"] = AnimFrames.V(hand.position),
                            ["support"] = other != null ? AnimFrames.V(other.position) : null, ["segs"] = segs,
                            ["aim"] = Gv.AnyGlob(clip.name, Gv.Strings(spec, "aim_clips")),
                            ["hold"] = Gv.Strings(spec, "support_clips").Count == 0 || Gv.AnyGlob(clip.name, Gv.Strings(spec, "support_clips")),
                        });
                    }
                }
                outItem["frames"] = frames;
            }
            var config = new Dictionary<string, object>(ch);
            config.Remove("prefab");
            return new Dictionary<string, object>
            {
                ["character"] = name, ["prefab"] = AnimFrames.Str(ch, "prefab"),
                ["forward"] = AnimFrames.V(AnimFrames.Axis(AnimFrames.Str(ch, "forward", "+z"))), ["config"] = config, ["items"] = items,
            };
        }

        /// <summary>gv-unity fit --write: puts each placement core/grip_fit.py found (reports/gv/fit_result.json) on
        /// its item in the prefab, for items that sit directly under their hand.</summary>
        public static Result Apply(string[] args, Dictionary<string, object> config)
        {
            var r = new Result();
            string path = Path.Combine(Report.Folder(Gv.Project), "fit_result.json");
            if (!File.Exists(path)) { r.Error = "no fit_result.json: run fit first"; return r; }
            var prefabs = Gv.Objects(config, "characters").ToDictionary(c => AnimFrames.Str(c, "prefab"), c => c);
            var results = Json.Read(File.ReadAllText(path)) as Dictionary<string, object>;
            foreach (var res in Gv.Objects(results, "items"))
            {
                string prefabPath = prefabs.Keys.FirstOrDefault(p => Path.GetFileNameWithoutExtension(p) == AnimFrames.Str(res, "character"));
                if (prefabPath == null) continue;
                var root = PrefabUtility.LoadPrefabContents(prefabPath);
                try
                {
                    var item = AnimFrames.Find(root.transform, AnimFrames.Str(res, "item"));
                    var hand = AnimFrames.Find(root.transform, AnimFrames.Str(res, "hand"));
                    if (item == null || hand == null || item.parent != hand)
                    {
                        r.Findings.Add(new Finding("fit", Finding.Warn, "animation", $"{AnimFrames.Str(res, "item")}: not written (it isn't directly under {AnimFrames.Str(res, "hand")})"));
                        continue;
                    }
                    var p = ((List<object>)res["pos"]).Select(System.Convert.ToSingle).ToArray();
                    var q = ((List<object>)res["quat"]).Select(System.Convert.ToSingle).ToArray();
                    item.localPosition = new Vector3(p[0], p[1], p[2]);
                    item.localRotation = new Quaternion(q[0], q[1], q[2], q[3]);
                    PrefabUtility.SaveAsPrefabAsset(root, prefabPath);
                    r.Count++;
                    r.Lines.Add($"write: {prefabPath} {item.name} localPosition {item.localPosition:F3}, localEulerAngles {item.localEulerAngles:F1}");
                }
                finally { PrefabUtility.UnloadPrefabContents(root); }
            }
            r.LookedAt = $"Wrote {r.Count} placement(s).";
            return r;
        }
    }
}
