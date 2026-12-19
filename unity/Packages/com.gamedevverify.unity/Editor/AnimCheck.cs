using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Text.RegularExpressions;
using UnityEditor;
using UnityEditor.Animations;
using UnityEngine;

namespace GameDevVerify
{
    /// <summary>
    /// gv-unity anim [CONFIG]: Animator Controllers, their clips, the models that play them, and the code that
    /// drives them.
    ///   anim_unreachable_state  a state no transition leads to (from the entry, Any State or another state)   FAIL
    ///   anim_param_missing      a transition's condition uses a parameter the controller doesn't have          FAIL
    ///   anim_param_unknown      code sets a parameter, or plays a state, that no controller has                FAIL
    ///   anim_broken_binding     a clip's curves point at a bone or property the model doesn't have (renamed?)  FAIL
    ///   anim_no_receiver        an animation event calls a method no script on the model has                  WARN
    ///   anim_loop_snap          a looping clip ends somewhere else than it starts: it jumps each loop          WARN
    ///   anim_empty_state        a state with no motion                                                         NOTE
    /// Config (verify/anim.json, all optional):
    ///   {"controllers": ["Assets/Anim/Hero.controller"] (default: every .controller under Assets),
    ///    "models": ["Assets/Prefabs/Hero.prefab"] (default: every prefab with an Animator and a controller),
    ///    "snap_m": 0.02, "snap_deg": 5, "skip": ["Assets/ThirdParty"]}
    /// </summary>
    public static class AnimCheck
    {
        public static Result Run(string[] args, Dictionary<string, object> config)
        {
            var r = new Result();
            var skip = Gv.Strings(config, "skip");
            bool Skipped(string p) => skip.Any(s => s.Length > 0 && p.StartsWith(s));
            var controllerPaths = Gv.Strings(config, "controllers");
            if (controllerPaths.Count == 0)
                controllerPaths = AssetDatabase.FindAssets("t:AnimatorController", new[] { "Assets" }).Select(AssetDatabase.GUIDToAssetPath).Where(p => !Skipped(p)).OrderBy(p => p).ToList();
            var controllers = controllerPaths.Select(p => (p, c: AssetDatabase.LoadAssetAtPath<AnimatorController>(p))).Where(x => x.c != null).ToList();
            var allParams = new HashSet<string>();
            var allStates = new HashSet<string>();
            foreach (var (path, c) in controllers)
            {
                r.Count++;
                string name = Path.GetFileName(path);
                var parms = new HashSet<string>(c.parameters.Select(p => p.name));
                allParams.UnionWith(parms);
                foreach (var layer in c.layers)
                {
                    var states = AllStates(layer.stateMachine).ToList();
                    allStates.UnionWith(states.Select(s => s.state.name));
                    var reached = Reachable(layer.stateMachine);
                    foreach (var (state, where) in states)
                    {
                        if (!reached.Contains(state))
                            r.Findings.Add(new Finding("anim_unreachable_state", Finding.Fail, "animation", $"{name} {layer.name}/{where}{state.name}: no transition leads to it, so it never plays").On(state.name));
                        if (state.motion == null)
                            r.Findings.Add(new Finding("anim_empty_state", Finding.Note, "animation", $"{name} {layer.name}/{where}{state.name} has no motion (on purpose for an empty layer state?)").On(state.name));
                    }
                    foreach (var t in AllTransitions(layer.stateMachine))
                        foreach (var cond in t.conditions)
                            if (!parms.Contains(cond.parameter))
                                r.Findings.Add(new Finding("anim_param_missing", Finding.Fail, "animation",
                                    $"{name} {layer.name}: the transition {Describe(t)} waits on '{cond.parameter}', which the controller doesn't have: it never fires").On(cond.parameter));
                }
            }
            // Models: the clips' bindings against the model's hierarchy, events against its scripts.
            var modelPaths = Gv.Strings(config, "models");
            if (modelPaths.Count == 0)
                modelPaths = AssetDatabase.FindAssets("t:Prefab", new[] { "Assets" }).Select(AssetDatabase.GUIDToAssetPath).Where(p => !Skipped(p)).OrderBy(p => p).ToList();
            float snapM = (float)Gv.Number(config, "snap_m", 0.02), snapDeg = (float)Gv.Number(config, "snap_deg", 5);
            var snapped = new HashSet<AnimationClip>();
            foreach (string mp in modelPaths)
            {
                var root = AssetDatabase.LoadAssetAtPath<GameObject>(mp);
                var animator = root != null ? root.GetComponentInChildren<Animator>(true) : null;
                var controller = animator != null ? animator.runtimeAnimatorController : null;
                if (controller == null) continue;
                r.Count++;
                string model = Path.GetFileName(mp);
                var go = animator.gameObject;
                var methods = new HashSet<string>(go.GetComponents<MonoBehaviour>().Where(m => m != null)
                    .SelectMany(m => m.GetType().GetMethods(BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic)).Select(m => m.Name));
                foreach (var clip in controller.animationClips.Distinct())
                {
                    var bindings = AnimationUtility.GetCurveBindings(clip);
                    var broken = bindings.Where(b => b.type != typeof(Animator) && AnimationUtility.GetAnimatedObject(go, b) == null).ToList();
                    if (broken.Count > 0)
                    {
                        var paths = broken.Select(b => b.path == "" ? "(root)" : b.path).Distinct().ToList();
                        r.Findings.Add(new Finding("anim_broken_binding", Finding.Fail, "animation",
                            $"{model} plays {clip.name}, but {broken.Count} of its {bindings.Length} curve(s) point at nothing in the model: {string.Join(", ", paths.Take(4))}{(paths.Count > 4 ? " ..." : "")} (renamed or removed?)").On(paths[0]));
                    }
                    foreach (var e in AnimationUtility.GetAnimationEvents(clip))
                        if (!methods.Contains(e.functionName))
                            r.Findings.Add(new Finding("anim_no_receiver", Finding.Warn, "code",
                                $"{model} {clip.name}: the event at {e.time:0.00} s calls {e.functionName}(), which no script on {go.name} has (Unity logs an error each time)").On(go.name));
                    if (snapped.Add(clip)) Snap(clip, snapM, snapDeg, r);
                }
            }
            // Code that drives animators by name.
            int asked = 0;
            if (controllers.Count > 0)
            {
                var call = new Regex("\\.(SetTrigger|ResetTrigger|SetBool|SetFloat|SetInteger|GetBool|GetFloat|GetInteger|Play|CrossFade|CrossFadeInFixedTime|PlayInFixedTime)\\s*\\(\\s*\"([^\"]+)\"");
                string assets = Path.Combine(Gv.Project, "Assets");
                foreach (string f in Directory.GetFiles(assets, "*.cs", SearchOption.AllDirectories).OrderBy(x => x))
                {
                    string rel = "Assets/" + Path.GetRelativePath(assets, f).Replace('\\', '/');
                    if (Skipped(rel)) continue;
                    string code = InputCheck.StripComments(File.ReadAllText(f));
                    foreach (Match m in call.Matches(code))
                    {
                        asked++;
                        string method = m.Groups[1].Value, key = m.Groups[2].Value;
                        bool state = method.StartsWith("Play") || method.StartsWith("CrossFade");
                        string name = state && key.Contains(".") ? key.Substring(key.LastIndexOf('.') + 1) : key;
                        if (state ? !allStates.Contains(name) : !allParams.Contains(key))
                            r.Findings.Add(new Finding("anim_param_unknown", Finding.Fail, "code",
                                $"{rel}:{code.Take(m.Index).Count(ch => ch == '\n') + 1} calls {method}(\"{key}\"), but no Animator Controller has a {(state ? "state" : "parameter")} called '{name}' (Unity only logs a warning)").On(key));
                    }
                }
            }
            r.Count += asked;
            r.Lines.Add($"{controllers.Count} controller(s), {allStates.Count} state(s), {allParams.Count} parameter(s); {asked} call(s) in code");
            r.LookedAt = $"Looked at {controllers.Count} controller(s), {r.Count - controllers.Count - asked} model(s) and {asked} call(s) in code.";
            // Frame by frame: each character's clips sampled for core/anim_frames.py (feet, pops, loops, held items).
            if (config.TryGetValue("characters", out var chars) && chars is List<object> list && list.Count > 0)
            {
                AnimFrames.Sample(list, r);
                File.WriteAllText(Path.Combine(Report.Folder(Gv.Project), "anim_raw.json"), Json.Write(new Dictionary<string, object>
                {
                    ["findings"] = r.Findings.Select(f => (object)new Dictionary<string, object> { ["check"] = f.Check, ["level"] = f.Level, ["fixer"] = f.Fixer, ["text"] = f.Text, ["node"] = f.Node }).ToList(),
                    ["lines"] = r.Lines.Select(l => (object)l).ToList(), ["count"] = r.Count, ["looked_at"] = r.LookedAt,
                }));
                r.Lines.Add($"sampled {list.Count} character(s); judging the frames next");
                r.Findings.Clear();
                r.Partial = true;
            }
            return r;
        }

        static IEnumerable<(AnimatorState state, string where)> AllStates(AnimatorStateMachine sm, string prefix = "")
        {
            foreach (var s in sm.states) yield return (s.state, prefix);
            foreach (var sub in sm.stateMachines)
                foreach (var x in AllStates(sub.stateMachine, prefix + sub.stateMachine.name + "/")) yield return x;
        }

        static IEnumerable<AnimatorTransitionBase> AllTransitions(AnimatorStateMachine sm)
        {
            foreach (var t in sm.anyStateTransitions) yield return t;
            foreach (var t in sm.entryTransitions) yield return t;
            foreach (var s in sm.states)
                foreach (var t in s.state.transitions) yield return t;
            foreach (var sub in sm.stateMachines)
            {
                foreach (var t in sm.GetStateMachineTransitions(sub.stateMachine)) yield return t;
                foreach (var t in AllTransitions(sub.stateMachine)) yield return t;
            }
        }

        static string Describe(AnimatorTransitionBase t) =>
            (t.destinationState != null ? "to " + t.destinationState.name : t.destinationStateMachine != null ? "to " + t.destinationStateMachine.name : "to exit") +
            (t is AnimatorStateTransition st && st.isExit ? " (exit)" : "");

        /// <summary>States that can play: the default states, anything Any State or Entry leads to, and onward.</summary>
        static HashSet<AnimatorState> Reachable(AnimatorStateMachine root)
        {
            var reached = new HashSet<AnimatorState>();
            var todo = new Queue<AnimatorState>();
            void Enter(AnimatorStateMachine sm)
            {
                if (sm.defaultState != null && reached.Add(sm.defaultState)) todo.Enqueue(sm.defaultState);
                foreach (var t in sm.entryTransitions) Go(t);
            }
            void Go(AnimatorTransitionBase t)
            {
                if (t.destinationState != null && reached.Add(t.destinationState)) todo.Enqueue(t.destinationState);
                if (t.destinationStateMachine != null) Enter(t.destinationStateMachine);
            }
            void Machines(AnimatorStateMachine sm)
            {
                foreach (var t in sm.anyStateTransitions) Go(t);
                foreach (var sub in sm.stateMachines) Machines(sub.stateMachine);
            }
            Enter(root);
            Machines(root);
            while (todo.Count > 0)
                foreach (var t in todo.Dequeue().transitions)
                {
                    Go(t);
                    // A transition to Exit goes back through the root's entry.
                    if (t.isExit) Enter(root);
                }
            return reached;
        }

        /// <summary>A looping clip whose transform curves end away from where they start.</summary>
        static void Snap(AnimationClip clip, float snapM, float snapDeg, Result r)
        {
            if (!AnimationUtility.GetAnimationClipSettings(clip).loopTime || clip.length <= 0f) return;
            float worstM = 0f, worstDeg = 0f;
            string worstPath = "";
            var bindings = AnimationUtility.GetCurveBindings(clip).Where(b => b.type == typeof(Transform)).ToList();
            foreach (var group in bindings.GroupBy(b => b.path))
            {
                float Value(string prop, float t)
                {
                    var b = group.FirstOrDefault(x => x.propertyName == prop);
                    return b.propertyName == null ? 0f : AnimationUtility.GetEditorCurve(clip, b).Evaluate(t);
                }
                if (group.Any(b => b.propertyName.StartsWith("m_LocalPosition")))
                {
                    var a = new Vector3(Value("m_LocalPosition.x", 0), Value("m_LocalPosition.y", 0), Value("m_LocalPosition.z", 0));
                    var e = new Vector3(Value("m_LocalPosition.x", clip.length), Value("m_LocalPosition.y", clip.length), Value("m_LocalPosition.z", clip.length));
                    if (Vector3.Distance(a, e) > worstM) { worstM = Vector3.Distance(a, e); worstPath = group.Key; }
                }
                if (group.Any(b => b.propertyName.StartsWith("localEulerAngles") || b.propertyName.StartsWith("m_LocalRotation")))
                {
                    Quaternion Rot(float t) => group.Any(b => b.propertyName.StartsWith("m_LocalRotation"))
                        ? new Quaternion(Value("m_LocalRotation.x", t), Value("m_LocalRotation.y", t), Value("m_LocalRotation.z", t), Value("m_LocalRotation.w", t)).normalized
                        : Quaternion.Euler(Value("localEulerAnglesRaw.x", t), Value("localEulerAnglesRaw.y", t), Value("localEulerAnglesRaw.z", t));
                    float deg = Quaternion.Angle(Rot(0), Rot(clip.length));
                    if (deg > worstDeg) { worstDeg = deg; if (worstM <= snapM) worstPath = group.Key; }
                }
            }
            if (worstM > snapM || worstDeg > snapDeg)
                r.Findings.Add(new Finding("anim_loop_snap", Finding.Warn, "animation",
                    $"{clip.name} loops but ends {worstM:0.00} m and {worstDeg:0} degrees from where it starts ({(worstPath == "" ? "(root)" : worstPath)}): it jumps every loop").On(worstPath));
        }
    }
}
