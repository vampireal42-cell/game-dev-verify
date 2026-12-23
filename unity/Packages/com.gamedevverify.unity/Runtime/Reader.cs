using System;
using System.Collections;
using System.Collections.Generic;
using System.Linq;
using System.Reflection;
using UnityEngine;

namespace GameDevVerify
{
    /// <summary>
    /// Reads and changes the running game by name, for the checks that play it (gameplay, travel, ai, multiplayer,
    /// dedicated). A key is "ObjectPath:Component.member" or "ObjectPath:member" (the first component that has it, or
    /// the Transform's position, rotation or localScale). A NetworkVariable reads as its value.
    /// An adapter is any class of the project's own, named in the config, with
    ///   void Step(string action, Dictionary&lt;string, object&gt; args)    does one named thing
    ///   Dictionary&lt;string, object&gt; State()                            what the checks may read by name
    /// and, for ai, Setup(Dictionary&lt;string, object&gt; args) and Tick(int frame). A MonoBehaviour that's already in the
    /// scene is used as it is, else one is made. It needs no reference to this package.
    /// </summary>
    public static class Reader
    {
        const BindingFlags All = BindingFlags.Instance | BindingFlags.Static | BindingFlags.Public | BindingFlags.NonPublic;

        public static GameObject Find(string path) => GameObject.Find(path.StartsWith("/") ? path : "/" + path) is GameObject go && go != null ? go : GameObject.Find(path);

        static MemberInfo Member(Type t, string name)
        {
            for (; t != null; t = t.BaseType)
            {
                var m = (MemberInfo)t.GetField(name, All | BindingFlags.DeclaredOnly) ?? t.GetProperty(name, All | BindingFlags.DeclaredOnly);
                if (m != null) return m;
            }
            return null;
        }

        static object Target(string key, out string member, out string why)
        {
            int colon = key.IndexOf(':');
            string path = key.Substring(0, Math.Max(0, colon));
            member = key.Substring(colon + 1);
            why = null;
            var go = Find(path);
            if (go == null) { why = $"no active object '{path}'"; return null; }
            return On(go, path, ref member, out why);
        }

        static object On(GameObject go, string path, ref string member, out string why)
        {
            why = null;
            int dot = member.LastIndexOf('.');
            if (dot > 0)
            {
                string type = member.Substring(0, dot);
                member = member.Substring(dot + 1);
                var c = go.GetComponents<Component>().FirstOrDefault(x => x != null && (x.GetType().Name == type || x.GetType().FullName == type));
                if (c == null) why = $"'{path}' has no component {type}";
                return c;
            }
            string name = member;
            if (name == "position" || name == "rotation" || name == "localScale") return go.transform;
            var found = go.GetComponents<Component>().FirstOrDefault(c => c != null && (Member(c.GetType(), name) != null || c.GetType().GetMethods(All).Any(m => m.Name == name)));
            if (found == null) why = $"no component on '{path}' has '{name}'";
            return found;
        }

        /// <summary>The value as JSON can hold it. False when the key names nothing.</summary>
        public static bool Read(string key, out object value)
        {
            value = null;
            var target = Target(key, out string member, out _);
            return target != null && Get(target, member, out value);
        }

        /// <summary>"Component.member" or "member" of one object.</summary>
        public static bool ReadOn(GameObject go, string member, out object value)
        {
            value = null;
            var target = On(go, go.name, ref member, out _);
            return target != null && Get(target, member, out value);
        }

        static bool Get(object target, string member, out object value)
        {
            value = null;
            if (target is Transform t && member == "rotation") { value = Plain(t.eulerAngles); return true; }
            var m = Member(target.GetType(), member);
            if (m == null) return false;
            value = Plain(m is FieldInfo f ? f.GetValue(target) : ((PropertyInfo)m).GetValue(target));
            return true;
        }

        /// <summary>Sets it. Returns what's wrong, or null.</summary>
        public static string Write(string key, object value)
        {
            var target = Target(key, out string member, out string why);
            if (target == null) return why;
            if (target is Transform t && member == "rotation") { t.eulerAngles = Vec(value); return null; }
            var m = Member(target.GetType(), member);
            if (m == null) return $"{key}: no field or property '{member}'";
            Type type = m is FieldInfo f ? f.FieldType : ((PropertyInfo)m).PropertyType;
            object v = type == typeof(Vector3) ? Vec(value) : type == typeof(Vector2) ? (object)(Vector2)Vec(value) :
                type.IsEnum ? Enum.Parse(type, value.ToString()) : Convert.ChangeType(value, type);
            if (m is FieldInfo field) field.SetValue(target, v); else ((PropertyInfo)m).SetValue(target, v);
            return null;
        }

        /// <summary>Calls "ObjectPath:Component.Method" (no parameters). Returns what's wrong, or null.</summary>
        public static string Call(string key)
        {
            var target = Target(key, out string member, out string why);
            if (target == null) return why;
            var method = target.GetType().GetMethod(member, All, null, Type.EmptyTypes, null);
            if (method == null) return $"{key}: no method {member}() without parameters";
            method.Invoke(target, null);
            return null;
        }

        static Vector3 Vec(object v)
        {
            var l = v as List<object> ?? new List<object>();
            float At(int i) => i < l.Count ? Convert.ToSingle(l[i]) : 0;
            return new Vector3(At(0), At(1), At(2));
        }

        public static List<object> Plain(Vector3 v) => new List<object> { (double)v.x, (double)v.y, (double)v.z };

        public static object Plain(object v)
        {
            switch (v)
            {
                case null: return null;
                case UnityEngine.Object o: return o == null ? null : o.name;
                case string or bool: return v;
                case Vector3 a: return Plain(a);
                case Vector2 b: return new List<object> { (double)b.x, (double)b.y };
                case Color c: return new List<object> { (double)c.r, (double)c.g, (double)c.b, (double)c.a };
                case Enum e: return e.ToString();
                case IDictionary d:
                    var map = new Dictionary<string, object>();
                    foreach (DictionaryEntry kv in d) map[kv.Key.ToString()] = Plain(kv.Value);
                    return map;
            }
            var type = v.GetType();
            if (type.IsPrimitive || v is decimal) return v is char ? v.ToString() : (object)Convert.ToDouble(v);
            if (type.Name.StartsWith("NetworkVariable") && type.GetProperty("Value") is PropertyInfo inner) return Plain(inner.GetValue(v));
            if (type.Name.StartsWith("FixedString")) return v.ToString();
            if (v is IEnumerable list) return list.Cast<object>().Select(Plain).ToList();
            return v.ToString();
        }

        /// <summary>A value from State() by a dotted key. False when it isn't there.</summary>
        public static bool Dig(object data, string key, out object value)
        {
            value = data;
            foreach (string part in key.Split('.'))
                if (!(value is Dictionary<string, object> d) || !d.TryGetValue(part, out value)) { value = null; return false; }
            return true;
        }

        /// <summary>Each key's value; one that names nothing is left out, which isn't the same as one that holds null.</summary>
        public static Dictionary<string, object> ReadAll(IEnumerable<string> keys, Adapter adapter)
        {
            var values = new Dictionary<string, object>();
            object state = null;
            foreach (string key in keys)
            {
                object v;
                if (key.Contains(":")) { if (Read(key, out v)) values[key] = v; }
                else if (adapter != null && Dig(state ?? (state = Plain(adapter.State())), key, out v)) values[key] = v;
            }
            return values;
        }

        public static string Root(Exception e)
        {
            while (e.InnerException != null) e = e.InnerException;
            return e.GetType().Name + ": " + e.Message;
        }
    }

    /// <summary>The project's own adapter, called by reflection.</summary>
    public class Adapter
    {
        readonly Type type;
        object made;
        Adapter(Type type) { this.type = type; }

        /// <summary>A MonoBehaviour adapter goes with its scene: the next scene's is found, or made.</summary>
        object target
        {
            get
            {
                if (made is UnityEngine.Object o ? o != null : made != null) return made;
                return made = !typeof(MonoBehaviour).IsAssignableFrom(type) ? Activator.CreateInstance(type)
                    : UnityEngine.Object.FindAnyObjectByType(type) is UnityEngine.Object found && found != null ? found
                    : new GameObject("GV " + type.Name).AddComponent(type);
            }
        }

        public static Adapter Make(string name, out string why)
        {
            why = null;
            if (string.IsNullOrEmpty(name)) return null;
            var type = AppDomain.CurrentDomain.GetAssemblies().SelectMany(a => { try { return a.GetTypes(); } catch (ReflectionTypeLoadException e) { return e.Types.Where(t => t != null); } })
                .FirstOrDefault(t => t.FullName == name || t.Name == name);
            if (type == null) { why = $"no class called {name} (the config's \"adapter\")"; return null; }
            return new Adapter(type);
        }

        /// <summary>Returns what's wrong, or null.</summary>
        string Invoke(string name, bool needed, params object[] args)
        {
            var m = target.GetType().GetMethod(name, args.Select(a => a.GetType()).ToArray());
            if (m == null) return needed ? $"{target.GetType().Name} has no public {name}({string.Join(", ", args.Select(a => a.GetType().Name))})" : null;
            try { m.Invoke(target, args); return null; }
            catch (Exception e) { return $"{target.GetType().Name}.{name}: {Reader.Root(e)}"; }
        }

        public string Step(string action, Dictionary<string, object> args) => Invoke("Step", true, action, args);
        public string Setup(Dictionary<string, object> args) => Invoke("Setup", false, args);
        public string Tick(int frame) => Invoke("Tick", false, frame);

        public object State()
        {
            var m = target.GetType().GetMethod("State", Type.EmptyTypes);
            return m == null ? new Dictionary<string, object>() : m.Invoke(target, null);
        }
    }
}
