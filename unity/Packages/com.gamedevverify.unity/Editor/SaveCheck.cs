using System;
using System.Collections.Generic;
using System.Linq;
using System.Reflection;
using UnityEditor.SceneManagement;
using UnityEngine;

namespace GameDevVerify
{
    /// <summary>
    /// gv-unity save CONFIG: the game's own save and load, round trip. Opens the scene, wakes its scripts
    /// (Awake, OnEnable, Start, as play mode would), sets the "change" values, calls the save method, opens the
    /// scene again fresh, wakes it, calls the load method, and compares every tracked value.
    ///   save_lost_value   a value came back different after loading (or as the fresh scene's: not loaded)  FAIL
    ///   save_error        the save or load method threw, or wasn't found                                   FAIL
    ///   save_untested     nothing in "change": a round trip from the fresh state proves nothing           WARN
    /// Config (verify/save.json):
    ///   {"runs": [{"name": "midgame", "scene": "Assets/Scenes/Level1.unity",
    ///              "save": "Game:SaveSystem.Save", "load": "Game:SaveSystem.Load",
    ///              "change": {"Player:Hero.gold": 250, "Player:position": [3, 0, 2], "Chest_1:Chest.opened": true},
    ///              "track": [] (more values to compare; the change keys always are), "wake": true}]}
    /// A key is "ObjectPath:Component.member" or "ObjectPath:member" (a field or property, or the Transform's
    /// position / rotation). A load method that takes one string gets what the save method returned.
    /// </summary>
    public static class SaveCheck
    {
        public static Result Run(string[] args, Dictionary<string, object> config)
        {
            var r = new Result();
            foreach (var run in Gv.Objects(config, "runs"))
            {
                string name = run.TryGetValue("name", out var n) ? n as string : "save";
                string scene = run.TryGetValue("scene", out var s) ? s as string : "";
                if (string.IsNullOrEmpty(scene) || !System.IO.File.Exists(System.IO.Path.Combine(Gv.Project, scene)))
                {
                    r.Findings.Add(new Finding("save_error", Finding.Fail, "", $"{name}: scene not found: {scene}"));
                    continue;
                }
                bool wake = !(run.TryGetValue("wake", out var w) && w is bool wb && !wb);
                var change = Gv.Object(run, "change");
                var track = change.Keys.Concat(Gv.Strings(run, "track")).Distinct().ToList();
                if (change.Count == 0)
                    r.Findings.Add(new Finding("save_untested", Finding.Warn, "code", $"{name}: nothing in \"change\": saving the fresh scene and loading it back proves nothing"));
                r.Count++;
                // Fresh values, for telling "not loaded" from "loaded wrong".
                Open(scene, wake);
                var fresh = track.ToDictionary(k => k, k => Get(k, out _));
                foreach (var kv in change)
                    if (!Set(kv.Key, kv.Value, out string why))
                        r.Findings.Add(new Finding("save_error", Finding.Fail, "", $"{name}: can't set {kv.Key}: {why}"));
                var saved = track.ToDictionary(k => k, k => Get(k, out _));
                object payload;
                try { payload = Call(run, "save", null); }
                catch (Exception e) { r.Findings.Add(new Finding("save_error", Finding.Fail, "code", $"{name}: the save method failed: {Root(e)}")); continue; }
                Open(scene, wake);
                try { Call(run, "load", payload); }
                catch (Exception e) { r.Findings.Add(new Finding("save_error", Finding.Fail, "code", $"{name}: the load method failed: {Root(e)}")); continue; }
                int lost = 0;
                foreach (string key in track)
                {
                    var after = Get(key, out string why);
                    if (why != null) { r.Findings.Add(new Finding("save_error", Finding.Fail, "", $"{name}: can't read {key} after loading: {why}")); continue; }
                    if (Same(saved[key], after)) continue;
                    lost++;
                    bool notLoaded = Same(fresh[key], after) && !Same(fresh[key], saved[key]);
                    r.Findings.Add(new Finding("save_lost_value", Finding.Fail, "code",
                        $"{name}: {key} was {Show(saved[key])} when saving, {Show(after)} after loading{(notLoaded ? " (the fresh scene's value: it isn't saved or isn't loaded)" : "")}").On(key.Split(':')[0]));
                }
                r.Lines.Add($"{name,-16} {track.Count} value(s) compared, {lost} lost");
            }
            r.LookedAt = $"Looked at {r.Count} save and load round trip(s).";
            return r;
        }

        static void Open(string scene, bool wake)
        {
            EditorSceneManager.OpenScene(scene, OpenSceneMode.Single);
            if (!wake) return;
            var scripts = UnityEngine.Object.FindObjectsByType<MonoBehaviour>(FindObjectsInactive.Exclude, FindObjectsSortMode.InstanceID);
            foreach (string phase in new[] { "Awake", "OnEnable", "Start" })
                foreach (var m in scripts)
                {
                    var method = m.GetType().GetMethod(phase, BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic, null, Type.EmptyTypes, null);
                    if (method == null || method.ReturnType != typeof(void)) continue;  // coroutine Starts are skipped
                    try { method.Invoke(m, null); }
                    catch (Exception e) { Debug.LogWarning($"{m.name}.{phase}: {Root(e)}"); }
                }
        }

        /// <summary>Calls run[which] ("Object:Component.Method"); a one-string-parameter method gets `arg`.</summary>
        static object Call(Dictionary<string, object> run, string which, object arg)
        {
            string spec = run.TryGetValue(which, out var v) ? v as string ?? "" : "";
            var (target, member) = Resolve(spec, out string why);
            if (target == null) throw new Exception($"{spec}: {why}");
            var methods = target.GetType().GetMethods(BindingFlags.Instance | BindingFlags.Static | BindingFlags.Public | BindingFlags.NonPublic).Where(m => m.Name == member).ToList();
            var none = methods.FirstOrDefault(m => m.GetParameters().Length == 0);
            var one = methods.FirstOrDefault(m => m.GetParameters().Length == 1 && m.GetParameters()[0].ParameterType == typeof(string));
            if (arg is string && one != null) return one.Invoke(target, new[] { arg });
            if (none != null) return none.Invoke(target, null);
            if (one != null) return one.Invoke(target, new object[] { arg as string });
            throw new Exception($"{spec}: no method {member}() or {member}(string) on {target.GetType().Name}");
        }

        /// <summary>"Object:Component.member" or "Object:member": the component (or transform) and the member name.</summary>
        static (object, string) Resolve(string key, out string why)
        {
            why = null;
            int colon = key.IndexOf(':');
            if (colon < 0) { why = "write it as ObjectPath:Component.member"; return (null, null); }
            string path = key.Substring(0, colon), rest = key.Substring(colon + 1);
            var go = GameObject.Find(path.StartsWith("/") ? path : "/" + path) ?? GameObject.Find(path);
            if (go == null) { why = $"no object '{path}' in the scene"; return (null, null); }
            int dot = rest.LastIndexOf('.');
            if (dot > 0)
            {
                string type = rest.Substring(0, dot);
                var c = go.GetComponents<Component>().FirstOrDefault(x => x != null && (x.GetType().Name == type || x.GetType().FullName == type));
                if (c == null) { why = $"'{path}' has no component {type}"; return (null, null); }
                return (c, rest.Substring(dot + 1));
            }
            if (rest == "position" || rest == "rotation" || rest == "localScale") return (go.transform, rest);
            foreach (var c in go.GetComponents<Component>())
                if (c != null && Member(c.GetType(), rest) != null) return (c, rest);
            why = $"no component on '{path}' has a field or property '{rest}'";
            return (null, null);
        }

        static MemberInfo Member(Type t, string name) =>
            (MemberInfo)t.GetField(name, BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic) ??
            t.GetProperty(name, BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic);

        static object Get(string key, out string why)
        {
            var (target, member) = Resolve(key, out why);
            if (target == null) return null;
            if (target is Transform t)
                return member == "position" ? t.position : member == "rotation" ? (object)t.rotation.eulerAngles : t.localScale;
            var m = Member(target.GetType(), member);
            if (m is FieldInfo f) return f.GetValue(target);
            if (m is PropertyInfo p) return p.GetValue(target);
            why = $"no field or property '{member}'";
            return null;
        }

        static bool Set(string key, object value, out string why)
        {
            var (target, member) = Resolve(key, out why);
            if (target == null) return false;
            if (target is Transform t)
            {
                var v = Vec(value);
                if (member == "position") t.position = v; else if (member == "rotation") t.rotation = Quaternion.Euler(v); else t.localScale = v;
                return true;
            }
            var m = Member(target.GetType(), member);
            Type type = m is FieldInfo fi ? fi.FieldType : m is PropertyInfo pi ? pi.PropertyType : null;
            if (type == null) { why = $"no field or property '{member}'"; return false; }
            object converted = type == typeof(Vector3) ? Vec(value) : type == typeof(Vector2) ? (object)(Vector2)Vec(value) : Convert.ChangeType(value, type);
            if (m is FieldInfo f) f.SetValue(target, converted); else ((PropertyInfo)m).SetValue(target, converted);
            return true;
        }

        static Vector3 Vec(object v) => v is List<object> l
            ? new Vector3(l.Count > 0 ? Convert.ToSingle(l[0]) : 0, l.Count > 1 ? Convert.ToSingle(l[1]) : 0, l.Count > 2 ? Convert.ToSingle(l[2]) : 0)
            : Vector3.zero;

        static bool Same(object a, object b)
        {
            if (a is Vector3 va && b is Vector3 vb) return Vector3.Distance(va, vb) < 0.001f;
            if (a is float fa && b is float fb) return Mathf.Abs(fa - fb) < 0.0001f;
            return Equals(a, b);
        }

        static string Show(object v) => v is Vector3 x ? $"({x.x:0.##}, {x.y:0.##}, {x.z:0.##})" : v?.ToString() ?? "null";

        static string Root(Exception e)
        {
            while (e.InnerException != null) e = e.InnerException;
            return $"{e.GetType().Name}: {e.Message}";
        }
    }
}
