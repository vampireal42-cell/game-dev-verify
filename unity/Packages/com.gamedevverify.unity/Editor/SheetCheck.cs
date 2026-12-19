using System.Collections.Generic;
using System.IO;
using System.Linq;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.Rendering;

namespace GameDevVerify
{
    /// <summary>
    /// gv-unity sheet CONFIG: measured render sheets, as Godot's sheet does: dead-on front, side and top orthographic
    /// views of each subject with its bounds, size, bones and named points, in one PNG per subject. Unity renders the
    /// views and writes reports/gv/sheet_raw.json; gv-unity draws the marks and writes the report (core/sheet.py).
    /// Needs a GPU: gv-unity runs this one without -nographics.
    /// Config (verify/sheet.json):
    ///   {"subjects": [{"scene": "Assets/Prefabs/Hero.prefab", "clip": "Wave" (a clip of its Animator, or an .anim path),
    ///                  "time": 0.5, "skeleton": "Armature" (a transform whose children are drawn as bones, for rigs
    ///                  without a SkinnedMeshRenderer), "points": {"grip": "Armature/Hips/Spine/ArmL/Grip" (a path, or a name
    ///                  found anywhere under the subject)}}]}
    /// The subject faces +Z: front looks at it from +Z, side from +X, top from above.
    /// </summary>
    public static class SheetCheck
    {
        const int View = 512;

        public static Result Run(string[] args, Dictionary<string, object> config)
        {
            var r = new Result { Partial = true };
            if (SystemInfo.graphicsDeviceType == GraphicsDeviceType.Null)
            {
                r.Error = "render sheets need a GPU: Unity was started with -nographics";
                return r;
            }
            string folder = Report.Folder(Gv.Project);
            Directory.CreateDirectory(folder);
            var findings = new List<object>();
            var subjects = new List<object>();
            void Warn(string level, string text) => findings.Add(new Dictionary<string, object>
                { ["check"] = "setup", ["level"] = level, ["fixer"] = "", ["text"] = text, ["node"] = "" });
            EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Single);
            int n = 0;
            foreach (var spec in Gv.Objects(config, "subjects"))
            {
                string path = spec.TryGetValue("scene", out var s) ? s as string ?? "" : "";
                var prefab = AssetDatabase.LoadAssetAtPath<GameObject>(path);
                if (prefab == null) { Warn("fail", "subject not found: " + path); continue; }
                var root = (GameObject)PrefabUtility.InstantiatePrefab(prefab);
                root.transform.SetPositionAndRotation(Vector3.zero, Quaternion.identity);
                try
                {
                    string clipName = spec.TryGetValue("clip", out var c) ? c as string ?? "" : "";
                    if (clipName.Length > 0)
                    {
                        var clip = FindClip(root, clipName);
                        if (clip == null) Warn("warn", $"{path}: no clip '{clipName}'");
                        else clip.SampleAnimation(root, (float)Gv.Number(spec, "time", 0));
                    }
                    var points = new Dictionary<string, object>();
                    foreach (var kv in Gv.Object(spec, "points"))
                    {
                        var t = Locate(root.transform, kv.Value as string ?? "");
                        if (t != null) points[kv.Key] = V(t.position);
                        else Warn("warn", $"{path}: point '{kv.Key}' not found at {kv.Value}");
                    }
                    var bones = BoneLines(root, spec.TryGetValue("skeleton", out var sk) ? sk as string : null);
                    var box = Bounds(root);
                    foreach (List<object> seg in bones)
                        foreach (List<object> p in seg)
                            box.Encapsulate(new Vector3(System.Convert.ToSingle(p[0]), System.Convert.ToSingle(p[1]), System.Convert.ToSingle(p[2])));
                    if (box.size == Vector3.zero) { Warn("fail", $"{path}: nothing visible"); continue; }
                    string name = Path.GetFileNameWithoutExtension(path);
                    var views = new List<object>();
                    foreach (var (vname, dir, up) in new[] { ("front", Vector3.forward, Vector3.up), ("side", Vector3.right, Vector3.up), ("top", Vector3.up, Vector3.forward) })
                        views.Add(Render(box, dir, up, vname, Path.Combine(folder, $"sheet_view_{n}_{vname}.png")));
                    subjects.Add(new Dictionary<string, object>
                    {
                        ["name"] = name, ["scene"] = path, ["clip"] = clipName, ["box"] = new List<object> { V(box.min), V(box.max) },
                        ["bones"] = bones, ["points"] = points, ["views"] = views,
                    });
                    n++;
                }
                finally
                {
                    Object.DestroyImmediate(root);
                }
            }
            File.WriteAllText(Path.Combine(folder, "sheet_raw.json"), Json.Write(new Dictionary<string, object>
                { ["unit"] = 1.0, ["findings"] = findings, ["subjects"] = subjects }));
            r.Count = n;
            r.Lines.Add($"rendered {n} subject(s); drawing the sheets next");
            return r;
        }

        static List<object> V(Vector3 v) => new List<object> { v.x, v.y, v.z };

        static AnimationClip FindClip(GameObject root, string name)
        {
            if (name.EndsWith(".anim")) return AssetDatabase.LoadAssetAtPath<AnimationClip>(name);
            var clips = new List<AnimationClip>();
            foreach (var a in root.GetComponentsInChildren<Animator>())
                if (a.runtimeAnimatorController != null) clips.AddRange(a.runtimeAnimatorController.animationClips);
            foreach (var a in root.GetComponentsInChildren<Animation>())
                foreach (AnimationState st in a) clips.Add(st.clip);
            return clips.FirstOrDefault(c => c != null && c.name == name);
        }

        static Transform Locate(Transform root, string path)
        {
            if (path.Contains("/")) return root.Find(path);
            return root.GetComponentsInChildren<Transform>(true).FirstOrDefault(t => t.name == path);
        }

        static List<object> BoneLines(GameObject root, string skeleton)
        {
            var lines = new List<object>();
            var seen = new HashSet<(Transform, Transform)>();
            void Add(Transform a, Transform b)
            {
                if (a == null || b == null || !seen.Add((a, b))) return;
                lines.Add(new List<object> { V(a.position), V(b.position) });
            }
            foreach (var skin in root.GetComponentsInChildren<SkinnedMeshRenderer>())
            {
                var set = new HashSet<Transform>(skin.bones.Where(b => b != null));
                foreach (var b in set) if (b.parent != null && set.Contains(b.parent)) Add(b.parent, b);
            }
            if (!string.IsNullOrEmpty(skeleton))
            {
                var top = Locate(root.transform, skeleton);
                if (top != null)
                    foreach (var t in top.GetComponentsInChildren<Transform>().Where(t => t != top && t.parent != top)) Add(t.parent, t);
            }
            return lines;
        }

        static Bounds Bounds(GameObject root)
        {
            var box = new Bounds();
            bool first = true;
            void Grow(Bounds b)
            {
                if (b.size == Vector3.zero) return;
                if (first) { box = b; first = false; } else box.Encapsulate(b);
            }
            foreach (var rend in root.GetComponentsInChildren<Renderer>())
            {
                if (!rend.enabled) continue;
                if (rend is SkinnedMeshRenderer skin && skin.sharedMesh != null)
                {
                    var baked = new Mesh();
                    skin.BakeMesh(baked, true);
                    var m = skin.transform.localToWorldMatrix;
                    var verts = baked.vertices;
                    if (verts.Length > 0)
                    {
                        var b = new Bounds(m.MultiplyPoint3x4(verts[0]), Vector3.zero);
                        foreach (var v in verts) b.Encapsulate(m.MultiplyPoint3x4(v));
                        Grow(b);
                    }
                    Object.DestroyImmediate(baked);
                }
                else if (rend is MeshRenderer) Grow(rend.bounds);
            }
            return box;
        }

        static Dictionary<string, object> Render(Bounds box, Vector3 dir, Vector3 up, string name, string png)
        {
            float w = Mathf.Abs(Vector3.Dot(box.size, Vector3.Cross(up, dir).normalized)), h = Mathf.Abs(Vector3.Dot(box.size, up));
            float span = Mathf.Max(Mathf.Max(w, h) * 1.25f + 0.01f, 0.01f);
            var camGo = new GameObject("gv sheet camera");
            var lightGo = new GameObject("gv sheet light");
            var rt = new RenderTexture(View, View, 24, RenderTextureFormat.ARGB32) { antiAliasing = 4 };
            var tex = new Texture2D(View, View, TextureFormat.RGBA32, false);
            try
            {
                var cam = camGo.AddComponent<Camera>();
                cam.orthographic = true;
                cam.orthographicSize = span / 2f;
                cam.clearFlags = CameraClearFlags.SolidColor;
                cam.backgroundColor = new Color(0.16f, 0.17f, 0.2f);
                float dist = box.size.magnitude * 2f + 1f;
                cam.nearClipPlane = 0.01f;
                cam.farClipPlane = dist * 2f + box.size.magnitude;
                camGo.transform.position = box.center + dir * dist;
                camGo.transform.LookAt(box.center, up);
                var light = lightGo.AddComponent<Light>();
                light.type = LightType.Directional;
                light.intensity = 0.85f;
                lightGo.transform.rotation = Quaternion.LookRotation(-(dir * 0.6f + new Vector3(0.55f, 1f, 0.35f)).normalized);
                RenderSettings.ambientMode = AmbientMode.Flat;  // the empty scene the check made: nothing of the game's to restore
                RenderSettings.ambientLight = new Color(0.22f, 0.22f, 0.24f);
                cam.targetTexture = rt;
                cam.aspect = 1f;
                cam.Render();
                var was = RenderTexture.active;
                RenderTexture.active = rt;
                tex.ReadPixels(new Rect(0, 0, View, View), 0, 0);
                tex.Apply();
                RenderTexture.active = was;
                File.WriteAllBytes(png, tex.EncodeToPNG());
                return new Dictionary<string, object>
                {
                    ["name"] = name, ["png"] = png, ["centre"] = V(camGo.transform.position), ["right"] = V(camGo.transform.right),
                    ["up"] = V(camGo.transform.up), ["span"] = span, ["px"] = View,
                };
            }
            finally
            {
                Object.DestroyImmediate(camGo);
                Object.DestroyImmediate(lightGo);
                Object.DestroyImmediate(rt);
                Object.DestroyImmediate(tex);
            }
        }
    }
}
