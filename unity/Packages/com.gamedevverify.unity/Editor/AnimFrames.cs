using System.Collections.Generic;
using System.IO;
using System.Linq;
using UnityEditor;
using UnityEngine;

namespace GameDevVerify
{
    /// <summary>
    /// The frame-by-frame half of gv-unity anim: every clip of each character in the config's "characters" is
    /// sampled with SampleAnimation (bone poses, soles, held items) into reports/gv/anim_frames.json, which
    /// core/anim_frames.py judges with Godot's rules (feet, slides, pops, loops, held items, footstep events).
    /// A character:
    ///   {"prefab": "Assets/Prefabs/Hero.prefab", "skeleton": "Armature" (default: the skinned mesh's root bone),
    ///    "clips": ["*"], "skip_clips": [], "fps": 30, "floor_y": 0, "forward": "+z",
    ///    "feet": [{"bone": "FootL", "sole": 0.05}], "speeds": {"Walk": 1.0}, "airborne": ["Jump*"],
    ///    "footstep_method": "Footstep",
    ///    "held": [{"item": "Armature/Hips/Spine/ArmR/HandR/Sword", "grip": "Grip", "hand": "HandR", "max_gap": 0.04,
    ///              "ignore_bones": ["HandR", "ArmR"], "support": {"hand": "HandL", "point": "Guard"},
    ///              "barrel": "+z", "up": "+y", "aim_clips": ["Aim*"]}],
    ///    "body_radius": 0.07, "radii": {"Spine": 0.15}, "limits": {...}}
    /// Bones and hands are found by name anywhere under the character.
    /// </summary>
    public static class AnimFrames
    {
        public static void Sample(List<object> characters, Result r)
        {
            var outChars = new List<object>();
            foreach (var o in characters)
            {
                if (!(o is Dictionary<string, object> ch))
                    continue;
                string prefabPath = Str(ch, "prefab");
                var prefab = AssetDatabase.LoadAssetAtPath<GameObject>(prefabPath);
                if (prefab == null)
                {
                    r.Findings.Add(new Finding("anim_character", Finding.Fail, "setup", $"anim characters: no prefab at '{prefabPath}'"));
                    continue;
                }
                var go = Object.Instantiate(prefab);
                try
                {
                    outChars.Add(SampleOne(go, prefab.name, ch, r));
                }
                finally
                {
                    Object.DestroyImmediate(go);
                }
            }
            var raw = new Dictionary<string, object> { { "characters", outChars } };
            string dir = Report.Folder(Gv.Project);
            File.WriteAllText(Path.Combine(dir, "anim_frames.json"), Json.Write(raw));
        }

        public static Transform Find(Transform root, string name)
        {
            if (string.IsNullOrEmpty(name))
                return null;
            if (name.Contains("/"))
                return root.Find(name);
            return root.GetComponentsInChildren<Transform>(true).FirstOrDefault(t => t.name == name);
        }

        public static Vector3 Axis(string name)
        {
            switch (name)
            {
                case "-z": return Vector3.back;
                case "+x": return Vector3.right;
                case "-x": return Vector3.left;
                case "+y": return Vector3.up;
                case "-y": return Vector3.down;
                default: return Vector3.forward;
            }
        }

        public static string Str(Dictionary<string, object> d, string key, string fallback = "") =>
            d.TryGetValue(key, out var v) && v != null ? v.ToString() : fallback;

        public static List<object> V(Vector3 v) => new List<object> { (double)v.x, (double)v.y, (double)v.z };

        static bool Match(string name, IEnumerable<string> globs) => globs.Any(g => Gv.Glob(name, g));

        static Dictionary<string, object> SampleOne(GameObject go, string name, Dictionary<string, object> ch, Result r)
        {
            var root = go.transform;
            root.position = Vector3.zero;
            root.rotation = Quaternion.identity;
            var animator = go.GetComponentInChildren<Animator>();
            var clips = animator != null && animator.runtimeAnimatorController != null
                ? animator.runtimeAnimatorController.animationClips.Distinct().ToList() : new List<AnimationClip>();
            var want = Gv.Strings(ch, "clips");
            if (want.Count == 0) want.Add("*");
            var skipClips = Gv.Strings(ch, "skip_clips");
            clips = clips.Where(c => Match(c.name, want) && !Match(c.name, skipClips)).OrderBy(c => c.name).ToList();
            var player = animator != null ? animator.gameObject : go;
            // Bones: under the skeleton, leaving out held items (their grips aren't body).
            var smr = go.GetComponentInChildren<SkinnedMeshRenderer>();
            var skeleton = Find(root, Str(ch, "skeleton")) ?? (smr != null && smr.rootBone != null ? smr.rootBone : root);
            var heldSpecs = Gv.Objects(ch, "held");
            var items = heldSpecs.Select(h => Find(root, Str(h, "item"))).ToList();
            var bones = skeleton.GetComponentsInChildren<Transform>(true)
                .Where(t => !items.Any(it => it != null && (t == it || t.IsChildOf(it)))).ToList();
            var index = new Dictionary<Transform, int>();
            for (int i = 0; i < bones.Count; i++) index[bones[i]] = i;
            var parents = bones.Select(b => b.parent != null && index.ContainsKey(b.parent) ? index[b.parent] : -1).ToList();
            var rest = bones.Select(b => (b.localPosition, b.localRotation, b.localScale)).ToList();
            var feet = Gv.Objects(ch, "feet")
                .Select(f => (bone: Find(root, Str(f, "bone")), sole: (float)Gv.Number(f, "sole", 0), name: Str(f, "bone"))).ToList();
            foreach (var f in feet.Where(f => f.bone == null))
                r.Findings.Add(new Finding("anim_character", Finding.Fail, "setup", $"{name}: no foot bone '{f.name}'"));
            float fps = (float)Gv.Number(ch, "fps", 30);
            var speeds = Gv.Object(ch, "speeds");
            var airborne = Gv.Strings(ch, "airborne");
            string footstep = Str(ch, "footstep_method");
            var outClips = new List<object>();
            foreach (var clip in clips)
            {
                for (int i = 0; i < bones.Count; i++)
                {
                    bones[i].localPosition = rest[i].localPosition;
                    bones[i].localRotation = rest[i].localRotation;
                    bones[i].localScale = rest[i].localScale;
                }
                int n = Mathf.Max(2, Mathf.RoundToInt(clip.length * fps) + 1);
                var frames = new List<object>();
                for (int k = 0; k < n; k++)
                {
                    float t = Mathf.Min(clip.length, k / fps);
                    clip.SampleAnimation(player, t);
                    root.position = Vector3.zero;  // root motion is "speeds"' job, as on Godot
                    root.rotation = Quaternion.identity;
                    var frame = new Dictionary<string, object>
                    {
                        { "t", (double)t },
                        { "locals", bones.Select(b => (object)new List<object> { (double)b.localRotation.x, (double)b.localRotation.y, (double)b.localRotation.z, (double)b.localRotation.w,
                            (double)b.localPosition.x, (double)b.localPosition.y, (double)b.localPosition.z }).ToList() },
                        { "globals", bones.Select(b => (object)V(b.position)).ToList() },
                        { "soles", feet.Select(f => (object)(f.bone != null ? V(f.bone.position - Vector3.up * f.sole) : V(Vector3.one * 1e6f))).ToList() },
                        { "held", heldSpecs.Select((h, hi) => (object)Held(root, items[hi], h)).ToList() },
                    };
                    frames.Add(frame);
                }
                var events = string.IsNullOrEmpty(footstep) ? new List<object>()
                    : AnimationUtility.GetAnimationEvents(clip).Where(e => e.functionName == footstep).Select(e => (object)(double)e.time).ToList();
                outClips.Add(new Dictionary<string, object>
                {
                    { "clip", clip.name }, { "loops", clip.isLooping }, { "fps", (double)fps }, { "length", (double)clip.length },
                    { "speed", speeds.TryGetValue(clip.name, out var s) ? System.Convert.ToDouble(s) : 0.0 },
                    { "airborne", Match(clip.name, airborne) }, { "events", events },
                    { "bones", bones.Select(b => (object)b.name).ToList() }, { "parents", parents.Select(p => (object)p).ToList() },
                    { "frames", frames },
                });
            }
            r.Count += clips.Count;
            var config = new Dictionary<string, object>(ch);
            config.Remove("prefab");
            return new Dictionary<string, object>
            {
                { "character", name }, { "forward", V(Axis(Str(ch, "forward", "+z"))) }, { "config", config }, { "clips", outClips },
            };
        }

        static Dictionary<string, object> Held(Transform root, Transform item, Dictionary<string, object> spec)
        {
            if (item == null)
                return new Dictionary<string, object> { { "missing", true } };
            var grip = Find(item, Str(spec, "grip")) ?? item;
            var hand = Find(root, Str(spec, "hand"));
            var o = new Dictionary<string, object>
            {
                { "missing", false }, { "grip", V(grip.position) }, { "hand", V(hand != null ? hand.position : grip.position) },
                { "barrel", V(item.TransformDirection(Axis(Str(spec, "barrel", "+z")))) },
                { "up", V(item.TransformDirection(Axis(Str(spec, "up", "+y")))) },
                { "points", Points(item) },
            };
            if (spec.TryGetValue("support", out var so) && so is Dictionary<string, object> sup)
            {
                var point = Find(item, Str(sup, "point"));
                var other = Find(root, Str(sup, "hand"));
                o["support"] = point != null ? V(point.position) : V(Vector3.one * 1e6f);
                o["support_hand"] = other != null ? (object)V(other.position) : null;
            }
            return o;
        }

        static List<object> Points(Transform item) => PointsRaw(item).Select(p => (object)V(p)).ToList();

        /// <summary>Points on the item's meshes, in the world: vertices and triangle centres, at most 400.</summary>
        public static List<Vector3> PointsRaw(Transform item)
        {
            var pts = new List<Vector3>();
            foreach (var mf in item.GetComponentsInChildren<MeshFilter>())
            {
                var mesh = mf.sharedMesh;
                if (mesh == null || !mesh.isReadable) continue;
                var v = mesh.vertices;
                var tris = mesh.triangles;
                pts.AddRange(v.Select(p => mf.transform.TransformPoint(p)));
                for (int i = 0; i + 2 < tris.Length; i += 3)
                    pts.Add(mf.transform.TransformPoint((v[tris[i]] + v[tris[i + 1]] + v[tris[i + 2]]) / 3f));
            }
            if (pts.Count > 400)
            {
                float step = pts.Count / 400f;
                pts = Enumerable.Range(0, 400).Select(k => pts[(int)(k * step)]).ToList();
            }
            return pts;
        }
    }
}
