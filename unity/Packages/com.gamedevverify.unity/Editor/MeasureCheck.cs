using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text.RegularExpressions;
using UnityEditor;
using UnityEditor.Animations;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.Audio;

namespace GameDevVerify
{
    /// <summary>
    /// gv-unity measure: finds what setting up the checks needs, so the gvu-setup skill fills the configs with real
    /// numbers instead of guesses. Writes reports/gv/measure.json (and .md):
    ///   scenes     the build's scenes first, then the rest
    ///   bodies     player-like objects (CharacterController, or a Rigidbody with a capsule): radius, height, and
    ///              the speed / jump / gravity numbers their scripts hold
    ///   markers    objects named Spawn_, Door_, Goal_ (and other X_ prefixes used three times or more) per scene
    ///   rigs       prefabs and models with an Animator: humanoid or not, height, controller, clips
    ///   screens    scenes with a Canvas: its CanvasScaler's mode and reference resolution
    ///   input      .inputactions assets with their maps and actions; the Active Input Handling setting
    ///   audio      folders holding sounds, mixers and their groups
    ///   art        folders holding models and textures
    ///   settings   Unity version, render pipeline, gravity, fixed time step, packages
    /// Opens at most "max_scenes" scenes (default 30). Nothing here fails: it only reports.
    /// </summary>
    public static class MeasureCheck
    {
        public static Result Run(string[] args, Dictionary<string, object> config)
        {
            var r = new Result();
            var build = EditorBuildSettings.scenes.Where(s => s.enabled).Select(s => s.path).ToList();
            var scenes = build.Concat(AssetDatabase.FindAssets("t:Scene", new[] { "Assets" }).Select(AssetDatabase.GUIDToAssetPath).OrderBy(p => p))
                .Distinct().Where(p => File.Exists(Path.Combine(Gv.Project, p))).ToList();
            int max = (int)Gv.Number(config, "max_scenes", 30);
            var bodies = new List<object>();
            var markers = new Dictionary<string, object>();
            var screens = new List<object>();
            foreach (string scene in scenes.Take(max))
            {
                EditorSceneManager.OpenScene(scene, OpenSceneMode.Single);
                var all = Object.FindObjectsByType<Transform>(FindObjectsInactive.Include, FindObjectsSortMode.InstanceID);
                foreach (var t in all)
                {
                    var cc = t.GetComponent<CharacterController>();
                    var capsule = t.GetComponent<CapsuleCollider>();
                    bool rb = t.GetComponent<Rigidbody>() != null;
                    var other = t.GetComponent<Collider>();
                    bool named = Regex.IsMatch(t.name, "player|hero|character", RegexOptions.IgnoreCase);
                    if (cc == null && !(rb && capsule != null) && !(named && other != null)) continue;
                    float scale = Mathf.Max(t.lossyScale.x, t.lossyScale.z);
                    // A capsule's own numbers; any other collider by its bounds (half its width as the radius).
                    float radius = cc != null ? cc.radius * scale : capsule != null ? capsule.radius * scale : Mathf.Max(other.bounds.size.x, other.bounds.size.z) / 2f;
                    float height = cc != null ? cc.height * t.lossyScale.y : capsule != null ? capsule.height * t.lossyScale.y : other.bounds.size.y;
                    var body = new Dictionary<string, object>
                    {
                        ["scene"] = scene, ["object"] = LoadCheck.PathOf(t.gameObject),
                        ["kind"] = cc != null ? "CharacterController" : capsule != null ? "CapsuleCollider" : other.GetType().Name,
                        ["radius"] = Round(radius), ["height"] = Round(height), ["rigidbody"] = rb, ["numbers"] = Numbers(t.gameObject),
                    };
                    if (cc != null) { body["step_offset"] = Round(cc.stepOffset); body["slope_limit"] = Round(cc.slopeLimit); }
                    bodies.Add(body);
                    var nums = (Dictionary<string, object>)body["numbers"];
                    r.Lines.Add($"body    {scene}: {body["object"]} ({body["kind"]}), radius {body["radius"]} m, height {body["height"]} m" +
                        (nums.Count > 0 ? "; " + string.Join(", ", nums.Select(kv => $"{kv.Key} {kv.Value}")) : ""));
                }
                var prefixes = all.Select(t => Regex.Match(t.name, "^([A-Z][A-Za-z]+_)").Groups[1].Value).Where(p => p.Length > 0)
                    .GroupBy(p => p).Where(g => g.Count() >= 3 || new[] { "Spawn_", "Door_", "Goal_" }.Contains(g.Key)).ToDictionary(g => g.Key, g => (object)g.Count());
                if (prefixes.Count > 0)
                {
                    markers[scene] = prefixes;
                    r.Lines.Add($"markers {scene}: {string.Join(", ", prefixes.Select(kv => $"{kv.Value} {kv.Key}"))}");
                }
                foreach (var canvas in Object.FindObjectsByType<Canvas>(FindObjectsInactive.Include, FindObjectsSortMode.InstanceID).Where(c => c.isRootCanvas))
                {
                    var scaler = canvas.GetComponent("CanvasScaler");
                    var screen = new Dictionary<string, object> { ["scene"] = scene, ["canvas"] = LoadCheck.PathOf(canvas.gameObject), ["render_mode"] = canvas.renderMode.ToString() };
                    if (scaler != null)
                    {
                        var so = new SerializedObject(scaler);
                        var res = so.FindProperty("m_ReferenceResolution");
                        screen["scale_mode"] = so.FindProperty("m_UiScaleMode")?.enumDisplayNames[so.FindProperty("m_UiScaleMode").enumValueIndex];
                        if (res != null) screen["reference"] = new List<object> { (double)res.vector2Value.x, (double)res.vector2Value.y };
                    }
                    screens.Add(screen);
                    r.Lines.Add($"screen  {scene}: {screen["canvas"]} ({screen["render_mode"]}{(screen.ContainsKey("reference") ? $", reference {((List<object>)screen["reference"])[0]}x{((List<object>)screen["reference"])[1]}" : "")})");
                }
            }
            if (scenes.Count > max) r.Lines.Add($"(opened the first {max} of {scenes.Count} scenes; set max_scenes for more)");

            var rigs = new List<object>();
            foreach (string p in AssetDatabase.FindAssets("t:Prefab t:Model", new[] { "Assets" }).Select(AssetDatabase.GUIDToAssetPath).Distinct().OrderBy(p => p))
            {
                var go = AssetDatabase.LoadAssetAtPath<GameObject>(p);
                var anim = go != null ? go.GetComponentInChildren<Animator>(true) : null;
                if (anim == null) continue;
                var renderers = go.GetComponentsInChildren<Renderer>(true);
                var rig = new Dictionary<string, object>
                {
                    ["asset"] = p, ["humanoid"] = anim.avatar != null && anim.avatar.isHuman,
                    ["controller"] = anim.runtimeAnimatorController != null ? AssetDatabase.GetAssetPath(anim.runtimeAnimatorController) : "",
                    ["clips"] = anim.runtimeAnimatorController != null ? anim.runtimeAnimatorController.animationClips.Select(c => (object)c.name).Distinct().ToList() : new List<object>(),
                };
                if (renderers.Length > 0)
                {
                    var b = renderers[0].bounds;
                    foreach (var rd in renderers) b.Encapsulate(rd.bounds);
                    rig["height"] = Round(b.size.y);
                }
                rigs.Add(rig);
                r.Lines.Add($"rig     {p}: {((bool)rig["humanoid"] ? "humanoid" : "generic")}, {((List<object>)rig["clips"]).Count} clip(s){(rig.ContainsKey("height") ? $", {rig["height"]} m tall" : "")}");
            }

            var input = new List<object>();
            foreach (string f in AssetDatabase.FindAssets("", new[] { "Assets" }).Select(AssetDatabase.GUIDToAssetPath).Where(x => x.EndsWith(".inputactions")).Distinct())
            {
                var doc = Json.Read(File.ReadAllText(Path.Combine(Gv.Project, f))) as Dictionary<string, object>;
                var maps = Gv.Objects(doc ?? new Dictionary<string, object>(), "maps").ToDictionary(
                    m => m["name"] as string, m => (object)Gv.Objects(m, "actions").Select(a => (object)(a["name"] as string)).ToList());
                input.Add(new Dictionary<string, object> { ["asset"] = f, ["maps"] = maps });
                r.Lines.Add($"input   {f}: {string.Join("; ", maps.Select(kv => $"{kv.Key}: {string.Join(", ", (List<object>)kv.Value)}"))}");
            }
            string ps = File.ReadAllText(Path.Combine(Gv.Project, "ProjectSettings", "ProjectSettings.asset"));
            string handler = new[] { "old Input Manager", "Input System", "both" }[Mathf.Clamp(int.TryParse(Regex.Match(ps, "activeInputHandler: (\\d)").Groups[1].Value, out var h) ? h : 0, 0, 2)];

            var clips = AssetDatabase.FindAssets("t:AudioClip", new[] { "Assets" }).Select(AssetDatabase.GUIDToAssetPath).ToList();
            var audioFolders = clips.GroupBy(Path.GetDirectoryName).ToDictionary(g => g.Key.Replace('\\', '/'), g => (object)g.Count());
            var mixers = new Dictionary<string, object>();
            foreach (string m in AssetDatabase.FindAssets("t:AudioMixer", new[] { "Assets" }).Select(AssetDatabase.GUIDToAssetPath))
            {
                var mixer = AssetDatabase.LoadAssetAtPath<AudioMixer>(m);
                mixers[m] = mixer != null ? mixer.FindMatchingGroups("").Select(g => (object)g.name).ToList() : new List<object>();
            }
            foreach (var kv in audioFolders) r.Lines.Add($"audio   {kv.Key}: {kv.Value} sound(s)");
            foreach (var kv in mixers) r.Lines.Add($"mixer   {kv.Key}: {string.Join(", ", (List<object>)kv.Value)}");

            var art = new Dictionary<string, object>();
            foreach (var (kind, filter) in new[] { ("models", "t:Model"), ("textures", "t:Texture2D") })
                art[kind] = AssetDatabase.FindAssets(filter, new[] { "Assets" }).Select(AssetDatabase.GUIDToAssetPath)
                    .GroupBy(p => Path.GetDirectoryName(p).Replace('\\', '/')).OrderByDescending(g => g.Count()).Take(10).ToDictionary(g => g.Key, g => (object)g.Count());
            foreach (var kv in art) r.Lines.Add($"{kv.Key,-7} {string.Join(", ", ((Dictionary<string, object>)kv.Value).Select(x => $"{x.Key} ({x.Value})"))}");

            var rp = UnityEngine.Rendering.GraphicsSettings.defaultRenderPipeline;
            var settings = new Dictionary<string, object>
            {
                ["unity"] = Application.unityVersion, ["render_pipeline"] = rp != null ? rp.GetType().Name : "Built-in", ["input_handling"] = handler,
                ["gravity"] = new List<object> { (double)Physics.gravity.x, (double)Physics.gravity.y, (double)Physics.gravity.z },
                ["fixed_time_step"] = (double)Time.fixedDeltaTime,
                ["packages"] = (Json.Read(File.ReadAllText(Path.Combine(Gv.Project, "Packages", "manifest.json"))) as Dictionary<string, object>)?
                    .TryGetValue("dependencies", out var d) == true ? ((Dictionary<string, object>)d).Keys.Where(k => !k.StartsWith("com.unity.modules.")).Cast<object>().ToList() : new List<object>(),
            };
            r.Lines.Add($"settings Unity {settings["unity"]}, {settings["render_pipeline"]} pipeline, input: {handler}, gravity {Physics.gravity.y}, fixed step {Time.fixedDeltaTime} s");

            r.Data["scenes"] = scenes.Cast<object>().ToList();
            r.Data["build_scenes"] = build.Cast<object>().ToList();
            r.Data["bodies"] = bodies;
            r.Data["markers"] = markers;
            r.Data["screens"] = screens;
            r.Data["rigs"] = rigs;
            r.Data["input"] = input;
            r.Data["audio"] = new Dictionary<string, object> { ["folders"] = audioFolders, ["mixers"] = mixers };
            r.Data["art"] = art;
            r.Data["settings"] = settings;
            r.Count = scenes.Count + rigs.Count + input.Count + clips.Count;
            r.LookedAt = $"Looked at {Mathf.Min(max, scenes.Count)} scene(s), {rigs.Count} rig(s), {input.Count} input asset(s), {clips.Count} sound(s).";
            return r;
        }

        static double Round(float v) => System.Math.Round(v, 3);

        /// <summary>Speed, jump, gravity and similar numbers the object's scripts hold (serialized fields).</summary>
        static Dictionary<string, object> Numbers(GameObject go)
        {
            var found = new Dictionary<string, object>();
            foreach (var m in go.GetComponents<MonoBehaviour>().Where(x => x != null))
            {
                var it = new SerializedObject(m).GetIterator();
                while (it.NextVisible(true))
                    if ((it.propertyType == SerializedPropertyType.Float || it.propertyType == SerializedPropertyType.Integer)
                        && Regex.IsMatch(it.name, "speed|jump|gravity|accel|run|walk|sprint|dash", RegexOptions.IgnoreCase))
                        found[$"{m.GetType().Name}.{it.name}"] = it.propertyType == SerializedPropertyType.Float ? (object)Round(it.floatValue) : it.intValue;
            }
            return found;
        }
    }
}
