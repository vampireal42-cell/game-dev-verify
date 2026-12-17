using System.Collections.Generic;
using System.IO;
using System.Linq;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.InputSystem;
using UnityEngine.InputSystem.Controls;
using UnityEngine.LowLevel;

namespace GameDevVerify
{
    /// <summary>
    /// Tools > Game-Dev-Verify > Record a replay: while it's ticked, each time you play in the editor your keyboard,
    /// mouse buttons and gamepad are recorded frame by frame, and when you stop, a replay is written to
    /// verify/replays/SCENE_TIME.json with where everything ended. gv-unity replay plays it again after every change.
    /// While recording the frame time is fixed (1/60 s a frame) and the random seed is 1, as when it's replayed.
    /// </summary>
    [InitializeOnLoad]
    public static class Recorder
    {
        const string Menu = "Tools/Game-Dev-Verify/Record a replay";
        const string Key = "GameDevVerify.Record";
        static readonly Dictionary<string, object> last = new Dictionary<string, object>();
        static readonly List<object> events = new List<object>();
        static int frame;
        static string scene;
        static PlayerLoopSystem original;
        static bool hooked;

        static Recorder()
        {
            EditorApplication.playModeStateChanged += Changed;
            // Entering play mode may reload the scripts after EnteredPlayMode was sent: start here then.
            if (EditorPrefs.GetBool(Key) && EditorApplication.isPlaying && !Application.isBatchMode) EditorApplication.delayCall += Start;
        }

        [MenuItem(Menu)]
        static void Toggle()
        {
            EditorPrefs.SetBool(Key, !EditorPrefs.GetBool(Key));
            Debug.Log(EditorPrefs.GetBool(Key) ? "Game-Dev-Verify: recording a replay each time you play (untick to stop)." : "Game-Dev-Verify: not recording.");
        }

        [MenuItem(Menu, true)]
        static bool ToggleValid()
        {
            UnityEditor.Menu.SetChecked(Menu, EditorPrefs.GetBool(Key));
            return true;
        }

        static void Changed(PlayModeStateChange change)
        {
            if (!EditorPrefs.GetBool(Key) || Application.isBatchMode) return;
            if (change == PlayModeStateChange.EnteredPlayMode) Start();
            if (change == PlayModeStateChange.ExitingPlayMode) Stop();
        }

        static void Start()
        {
            if (hooked) return;
            hooked = true;
            frame = 0;
            events.Clear();
            last.Clear();
            scene = EditorSceneManager.GetActiveScene().path;
            Random.InitState(1);
            Time.captureFramerate = 60;
            original = PlayerLoop.GetCurrentPlayerLoop();
            var loop = original;
            var list = loop.subSystemList.ToList();
            int i = list.FindIndex(s => s.type == typeof(UnityEngine.PlayerLoop.PreUpdate));
            var pre = list[i];
            var subs = pre.subSystemList.ToList();
            subs.Add(new PlayerLoopSystem { type = typeof(Recorder), updateDelegate = Sample });
            pre.subSystemList = subs.ToArray();
            list[i] = pre;
            loop.subSystemList = list.ToArray();
            PlayerLoop.SetPlayerLoop(loop);
        }

        /// <summary>Once a frame: every control that changed since the last frame, as a replay event.</summary>
        static void Sample()
        {
            var now = new Dictionary<string, object>();
            // The generic layout ("<Gamepad>/leftStick", not "<XInputControllerWindows>/leftStick"): replays press
            // these on a plain virtual Gamepad, Keyboard and Mouse.
            string Layout(InputDevice d) => d is Gamepad ? "Gamepad" : d is Keyboard ? "Keyboard" : d is Mouse ? "Mouse" : d.layout;
            void Add(InputControl c, object v) => now["<" + Layout(c.device) + ">/" + c.path.Substring(c.device.path.Length + 1)] = v;
            if (Keyboard.current != null)
                foreach (var k in Keyboard.current.allKeys.Where(k => k != null)) Add(k, k.isPressed ? 1.0 : 0.0);
            if (Mouse.current != null)
                foreach (var b in new[] { Mouse.current.leftButton, Mouse.current.rightButton, Mouse.current.middleButton }) Add(b, b.isPressed ? 1.0 : 0.0);
            if (Gamepad.current != null)
                foreach (var c in Gamepad.current.allControls)
                {
                    if (c is Vector2Control s && s.parent == Gamepad.current)
                    {
                        var v = s.ReadValue();
                        Add(s, new List<object> { System.Math.Round(v.x, 3), System.Math.Round(v.y, 3) });
                    }
                    else if (c is ButtonControl b && c.parent == Gamepad.current) Add(b, System.Math.Round(b.ReadValue(), 3));
                }
            foreach (var kv in now)
            {
                bool changed = last.TryGetValue(kv.Key, out var was) ? Json.Write(was) != Json.Write(kv.Value) : !IsRest(kv.Value);
                if (changed) events.Add(new Dictionary<string, object> { ["frame"] = frame, ["path"] = kv.Key, ["value"] = kv.Value });
                last[kv.Key] = kv.Value;
            }
            frame++;
        }

        static bool IsRest(object v) => v is double d ? d == 0 : v is List<object> l && l.All(x => System.Convert.ToDouble(x) == 0);

        static void Stop()
        {
            if (!hooked) return;
            hooked = false;
            PlayerLoop.SetPlayerLoop(original);
            Time.captureFramerate = 0;
            string name = Path.GetFileNameWithoutExtension(scene) + "_" + System.DateTime.Now.ToString("yyyyMMdd_HHmmss") + ".json";
            string rel = "verify/replays/" + name;
            Directory.CreateDirectory(Path.Combine(Gv.Project, "verify", "replays"));
            File.WriteAllText(Path.Combine(Gv.Project, rel), Json.Write(new Dictionary<string, object>
            {
                ["scene"] = scene, ["seed"] = 1, ["frames"] = frame, ["events"] = events.ToList(), ["end"] = PlaySession.Snapshot(new List<string>()),
            }));
            Debug.Log($"Game-Dev-Verify: recorded {frame} frames and {events.Count} input change(s) to {rel}. Replay it: tools/gv-unity.sh replay {rel}");
        }
    }
}
