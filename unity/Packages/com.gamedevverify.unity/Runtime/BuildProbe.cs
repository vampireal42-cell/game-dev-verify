using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Text;
using UnityEngine;
using UnityEngine.SceneManagement;
#if GV_INPUTSYSTEM
using UnityEngine.InputSystem;
using UnityEngine.InputSystem.Controls;
using UnityEngine.InputSystem.LowLevel;
#endif

namespace GameDevVerify
{
    /// <summary>
    /// The build probe: game-dev-verify's build check starts the built player with
    ///   Game.exe -gv-probe OUT.json [-gv-seconds N] [-gv-warmup N] [-gv-inputs] [-gv-seed N] [-gv-scene NAME]
    /// and this notes when the first frames came (it writes OUT.first), records the real time of every frame for N
    /// seconds after the warmup, with vsync and frame caps off, pressing random bound controls with -gv-inputs,
    /// writes OUT and quits. Started any other way, the player never creates it: a shipped game pays nothing.
    /// Memory, crashes and errors are measured from outside, by the check.
    /// </summary>
    public class BuildProbe : MonoBehaviour
    {
        string outPath;
        float seconds = 20, warmup = 3;
        bool inputs;
        System.Random rng;
        readonly List<float> frames = new List<float>();
        int settleFrames;
        double started = -1, last;
        bool measuring;
        string scene = "", error = "";
        int presses;

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Begin()
        {
            var args = Environment.GetCommandLineArgs();
            if (Arg(args, "-gv-probe") == null) return;
            var go = new GameObject("GV Build Probe");
            DontDestroyOnLoad(go);
            go.AddComponent<BuildProbe>().Init(args);
        }

        static string Arg(string[] args, string name)
        {
            int at = Array.IndexOf(args, name);
            return at >= 0 && at + 1 < args.Length ? args[at + 1] : null;
        }

        static float Number(string s, float fallback) =>
            s != null && float.TryParse(s, NumberStyles.Float, CultureInfo.InvariantCulture, out var v) ? v : fallback;

        void Init(string[] args)
        {
            outPath = Arg(args, "-gv-probe");
            seconds = Number(Arg(args, "-gv-seconds"), 20);
            warmup = Number(Arg(args, "-gv-warmup"), 3);
            inputs = Array.IndexOf(args, "-gv-inputs") >= 0;
            rng = new System.Random((int)Number(Arg(args, "-gv-seed"), 1));
            // What a frame costs, not what the screen's refresh rate allows.
            QualitySettings.vSyncCount = 0;
            Application.targetFrameRate = -1;
            scene = SceneManager.GetActiveScene().path;
            string wanted = Arg(args, "-gv-scene");
            if (!string.IsNullOrEmpty(wanted))
            {
                scene = wanted;
                try
                {
                    SceneManager.LoadScene(wanted);
                }
                catch (Exception e)
                {
                    error = "the scene " + wanted + " didn't load: " + e.Message;
                }
            }
#if GV_INPUTSYSTEM
            if (inputs) MakeDevices();
#endif
        }

        void Update()
        {
            if (error.Length > 0)
            {
                Write();
                Application.Quit(2);
                enabled = false;
                return;
            }
            double now = Time.realtimeSinceStartupAsDouble;
            if (started < 0)
            {
                if (++settleFrames < 2) return;  // the first scene loaded, awake, two frames
                File.WriteAllText(outPath + ".first", "");
                started = last = now;
                return;
            }
            float frameMs = (float)((now - last) * 1000.0);
            last = now;
            float clock = (float)(now - started);
#if GV_INPUTSYSTEM
            if (inputs) Press(clock);
#endif
            if (clock < warmup) return;
            if (!measuring)
            {
                measuring = true;
                return;
            }
            frames.Add(frameMs);
            if (clock >= warmup + seconds)
            {
                enabled = false;
                Write();
                Application.Quit(0);
            }
        }

        void Write()
        {
            var sb = new StringBuilder();
            sb.Append("{\"engine\":\"unity\",\"scene\":\"").Append(scene.Replace("\\", "/").Replace("\"", "'")).Append("\",");
            sb.Append("\"presses\":").Append(presses).Append(",");
            sb.Append("\"error\":\"").Append(error.Replace("\\", "/").Replace("\"", "'")).Append("\",\"frames_ms\":[");
            sb.Append(string.Join(",", frames.Select(f => f.ToString("0.###", CultureInfo.InvariantCulture))));
            sb.Append("]}");
            File.WriteAllText(outPath, sb.ToString());
        }

#if GV_INPUTSYSTEM
        readonly List<InputDevice> devices = new List<InputDevice>();
        readonly List<InputControl> controls = new List<InputControl>();
        readonly Dictionary<InputControl, float> held = new Dictionary<InputControl, float>();
        float nextPress;

        void MakeDevices()
        {
            devices.Add(InputSystem.AddDevice<Keyboard>("GV Keyboard"));
            devices.Add(InputSystem.AddDevice<Gamepad>("GV Gamepad"));
            // The controls the game's enabled actions are bound to, on these devices.
            foreach (var action in InputSystem.ListEnabledActions())
                foreach (var b in action.bindings)
                    foreach (var d in devices)
                    {
                        var c = InputControlPath.TryFindControl(d, b.effectivePath);
                        if (c != null && !controls.Contains(c)) controls.Add(c);
                    }
        }

        void Press(float clock)
        {
            foreach (var c in held.Where(h => clock >= h.Value).Select(h => h.Key).ToList())
            {
                Set(c, false);
                held.Remove(c);
            }
            if (clock < nextPress) return;
            if (controls.Count == 0)  // actions enabled after the first scene: look again
            {
                foreach (var action in InputSystem.ListEnabledActions())
                    foreach (var b in action.bindings)
                        foreach (var d in devices)
                        {
                            var c = InputControlPath.TryFindControl(d, b.effectivePath);
                            if (c != null && !controls.Contains(c)) controls.Add(c);
                        }
                if (controls.Count == 0) return;
            }
            nextPress = clock + 0.1f + (float)rng.NextDouble() * 0.3f;
            var pick = controls[rng.Next(controls.Count)];
            if (held.ContainsKey(pick)) return;
            Set(pick, true);
            presses++;
            held[pick] = clock + 0.05f + (float)rng.NextDouble() * 0.55f;
        }

        void Set(InputControl c, bool down)
        {
            try
            {
                if (c is ButtonControl button) InputSystem.QueueDeltaStateEvent(button, down ? 1f : 0f);
                else if (c is StickControl stick)
                    InputSystem.QueueDeltaStateEvent(stick, down ? new Vector2((float)rng.NextDouble() * 2 - 1, (float)rng.NextDouble() * 2 - 1).normalized : Vector2.zero);
                else if (c is Vector2Control v2)
                    InputSystem.QueueDeltaStateEvent(v2, down ? Vector2.up : Vector2.zero);
                else if (c is AxisControl axis) InputSystem.QueueDeltaStateEvent(axis, down ? 1f : 0f);
            }
            catch (Exception)
            {
                controls.Remove(c);  // a control this way can't drive
            }
        }

        void OnDestroy()
        {
            foreach (var d in devices)
                if (d.added) InputSystem.RemoveDevice(d);
        }
#endif
    }
}
