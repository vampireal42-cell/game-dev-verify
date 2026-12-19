using System;
using System.Collections;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Text;
using Unity.Netcode;
using Unity.Netcode.Transports.UTP;
using UnityEngine;

namespace GameDevVerify
{
    /// <summary>
    /// One player of game-dev-verify's co-op smoke test (gv-unity coop), inside the built player:
    ///   Game.exe -batchmode -nographics -gv-coop RUN_DIR -gv-role host|client -gv-index K -gv-clients N -gv-port P [-gv-connect-port P2]
    /// The host starts the scene's NetworkManager as host on P; a client connects to 127.0.0.1:P2 (a lag relay) or P.
    /// Steps come as files in RUN_DIR: step_N.txt holds this step's action for each peer ("host=spawn") and its wait in
    /// seconds ("wait=0.5"). The peer runs its action through the adapter, waits, and writes state_N_LABEL.json: what the
    /// adapter reports, the engine errors since the last step, and the round trip time. RUN_DIR/stop ends it.
    /// The adapter is any MonoBehaviour in the scene with
    ///   public void SmokeStep(string action)                     do one thing on this peer
    ///   public Dictionary&lt;string, object&gt; SmokeState()         what this peer sees (numbers, strings, bools, lists, dicts)
    /// Started any other way, the player never creates this: a shipped game pays nothing.
    /// </summary>
    public class CoopPeer : MonoBehaviour
    {
        string dir, role, label;
        int index, clients, port, connectPort, step, errors;
        MonoBehaviour adapter;
        MethodInfo doStep, getState;
        bool ready, busy;

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Boot()
        {
            var args = Environment.GetCommandLineArgs();
            string Arg(string name) { int i = Array.IndexOf(args, name); return i >= 0 && i + 1 < args.Length ? args[i + 1] : null; }
            if (Arg("-gv-coop") == null) return;
            var go = new GameObject("GV Coop Peer");
            DontDestroyOnLoad(go);
            var p = go.AddComponent<CoopPeer>();
            p.dir = Arg("-gv-coop");
            p.role = Arg("-gv-role") ?? "host";
            p.index = int.Parse(Arg("-gv-index") ?? "0");
            p.clients = int.Parse(Arg("-gv-clients") ?? "1");
            p.port = int.Parse(Arg("-gv-port") ?? "7777");
            p.connectPort = int.Parse(Arg("-gv-connect-port") ?? p.port.ToString());
            p.label = p.role == "host" ? "host" : "client" + p.index;
        }

        void Start()
        {
            Application.runInBackground = true;
            Application.logMessageReceived += (text, trace, type) => { if (type == LogType.Error || type == LogType.Exception) errors++; };
            var nm = NetworkManager.Singleton;
            if (nm == null) { Fail("the scene has no NetworkManager"); return; }
            var transport = nm.GetComponent<UnityTransport>();
            if (transport == null) { Fail("the NetworkManager has no UnityTransport"); return; }
            adapter = FindObjectsByType<MonoBehaviour>(FindObjectsSortMode.None).FirstOrDefault(m => m.GetType().GetMethod("SmokeState") != null);
            if (adapter == null) { Fail("no adapter in the scene (a MonoBehaviour with SmokeStep and SmokeState)"); return; }
            doStep = adapter.GetType().GetMethod("SmokeStep", new[] { typeof(string) });
            getState = adapter.GetType().GetMethod("SmokeState");
            if (role == "host")
            {
                transport.SetConnectionData("127.0.0.1", (ushort)port, "0.0.0.0");
                if (!nm.StartHost()) Fail("StartHost failed on port " + port);
            }
            else
            {
                transport.SetConnectionData("127.0.0.1", (ushort)connectPort);
                if (!nm.StartClient()) Fail("StartClient failed");
            }
        }

        void Fail(string why)
        {
            Write("error_" + label + ".txt", why);
            Application.Quit(2);
        }

        void Write(string name, string text)
        {
            string tmp = Path.Combine(dir, name + ".tmp");
            File.WriteAllText(tmp, text);
            string final = Path.Combine(dir, name);
            if (File.Exists(final)) File.Delete(final);
            File.Move(tmp, final);
        }

        void Update()
        {
            if (dir == null || adapter == null) return;
            if (File.Exists(Path.Combine(dir, "stop"))) { NetworkManager.Singleton?.Shutdown(); Application.Quit(0); return; }
            var nm = NetworkManager.Singleton;
            if (!ready)
            {
                ready = role == "host" ? nm.IsHost && nm.ConnectedClientsIds.Count >= clients + 1 : nm.IsConnectedClient;
                if (ready) Write("ready_" + label, "1");
                return;
            }
            string stepFile = Path.Combine(dir, "step_" + step + ".txt");
            if (!busy && File.Exists(stepFile)) StartCoroutine(RunStep(File.ReadAllLines(stepFile)));
        }

        IEnumerator RunStep(string[] lines)
        {
            busy = true;
            var kv = lines.Where(l => l.Contains("=")).ToDictionary(l => l.Substring(0, l.IndexOf('=')), l => l.Substring(l.IndexOf('=') + 1));
            float wait = kv.TryGetValue("wait", out var w) ? float.Parse(w, CultureInfo.InvariantCulture) : 0.5f;
            int before = errors;
            bool leaving = false;
            if (kv.TryGetValue(label, out var action) && action.Length > 0)
            {
                if (action == "_gv_leave") leaving = true;
                else
                {
                    try { doStep?.Invoke(adapter, new object[] { action }); }
                    catch (Exception e) { Debug.LogError("smoke step '" + action + "' failed: " + (e.InnerException ?? e).Message); }
                }
            }
            yield return new WaitForSecondsRealtime(wait);
            var state = new Dictionary<string, object>();
            try { state = getState.Invoke(adapter, null) as Dictionary<string, object> ?? state; }
            catch (Exception e) { Debug.LogError("smoke state failed: " + (e.InnerException ?? e).Message); }
            var nm = NetworkManager.Singleton;
            if (role != "host" && nm != null && nm.IsConnectedClient)
            {
                var transport = nm.GetComponent<UnityTransport>();
                state["net"] = new Dictionary<string, object> { ["rtt_ms"] = (double)transport.GetCurrentRtt(NetworkManager.ServerClientId) };
            }
            if (role == "host" && nm != null) state["peers"] = (double)(nm.ConnectedClientsIds.Count - 1);
            state["engine_errors"] = (double)(errors - before);
            Write("state_" + step + "_" + label + ".json", Json(state));
            step++;
            busy = false;
            if (leaving) { nm?.Shutdown(); Application.Quit(0); }
        }

        static string Json(object v)
        {
            var sb = new StringBuilder();
            void W(object o)
            {
                switch (o)
                {
                    case null: sb.Append("null"); break;
                    case bool b: sb.Append(b ? "true" : "false"); break;
                    case string s: sb.Append('"').Append(s.Replace("\\", "\\\\").Replace("\"", "\\\"").Replace("\n", "\\n")).Append('"'); break;
                    case IDictionary<string, object> d:
                        sb.Append('{');
                        bool first = true;
                        foreach (var kv in d) { if (!first) sb.Append(','); first = false; W(kv.Key); sb.Append(':'); W(kv.Value); }
                        sb.Append('}');
                        break;
                    case IEnumerable e:
                        sb.Append('[');
                        bool f2 = true;
                        foreach (var x in e) { if (!f2) sb.Append(','); f2 = false; W(x); }
                        sb.Append(']');
                        break;
                    case IFormattable n: sb.Append(n.ToString(null, CultureInfo.InvariantCulture)); break;
                    default: W(o.ToString()); break;
                }
            }
            W(v);
            return sb.ToString();
        }
    }
}
