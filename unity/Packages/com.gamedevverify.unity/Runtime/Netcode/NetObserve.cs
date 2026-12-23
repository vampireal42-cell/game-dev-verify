using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using Unity.Netcode;
using Unity.Netcode.Transports.UTP;
using UnityEngine;

namespace GameDevVerify
{
    /// <summary>
    /// One peer of gv-unity multiplayer or dedicated, inside the built player: starts the scene's NetworkManager as host,
    /// server or client, does what the run folder's files tell it (the protocol is in core/net_run.py) and writes down
    /// what it sees. Keys and the adapter: Runtime/Reader.cs. The players are the NetworkManager's player objects.
    /// Started any other way, the player never creates this: a shipped game pays nothing.
    /// </summary>
    public class NetObserve : MonoBehaviour
    {
        string dir, label, role, adapterName, playerName;
        int port, step;
        bool dedicated, ready, busy, leaving;
        Adapter adapter;
        readonly List<object> errors = new List<object>();

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Boot()
        {
            var args = Environment.GetCommandLineArgs();
            string Arg(string name, string fallback = "") { int i = Array.IndexOf(args, name); return i >= 0 && i + 1 < args.Length ? args[i + 1] : fallback; }
            if (Arg("-gv-net") == "") return;
            var go = new GameObject("GV Net Observe");
            DontDestroyOnLoad(go);
            var p = go.AddComponent<NetObserve>();
            p.dir = Arg("-gv-net");
            p.label = Arg("-gv-label");
            p.role = Arg("-gv-role");
            p.adapterName = Arg("-gv-adapter");
            p.playerName = Arg("-gv-player-name");
            p.port = int.Parse(Arg("-gv-port", "7777"));
            p.step = int.Parse(Arg("-gv-first", "0"));
            p.dedicated = args.Contains("-gv-dedicated");
        }

        void Start()
        {
            Application.runInBackground = true;
            QualitySettings.vSyncCount = 0;
            Application.targetFrameRate = 60;  // a frame is 1/60 s, as the config counts them
            Application.logMessageReceived += (text, trace, type) => { if (type != LogType.Log && type != LogType.Warning) errors.Add(text.Split('\n')[0]); };
            adapter = Adapter.Make(adapterName, out string why);
            var nm = NetworkManager.Singleton;
            var transport = nm != null ? nm.GetComponent<UnityTransport>() : null;
            if (why == null && nm == null) why = "the scene has no NetworkManager";
            if (why == null && transport == null) why = "the NetworkManager has no UnityTransport";
            if (why == null)
            {
                transport.SetConnectionData("127.0.0.1", (ushort)port, role == "host" ? "127.0.0.1" : null);  // this PC only: no firewall prompt
                nm.LogLevel = LogLevel.Developer;  // into the peer's own log
                bool started = role != "host" ? nm.StartClient() : dedicated ? nm.StartServer() : nm.StartHost();
                if (!started) why = $"the NetworkManager couldn't start as {(role != "host" ? "client" : dedicated ? "server" : "host")} on port {port}";
            }
            if (why != null) { Put("error_" + label + ".txt", why); Application.Quit(2); }
        }

        void Put(string name, string text)
        {
            string path = Path.Combine(dir, name);
            File.WriteAllText(path + ".tmp", text);
            if (File.Exists(path)) File.Delete(path);
            File.Move(path + ".tmp", path);
        }

        static bool Online => NetworkManager.Singleton != null && (NetworkManager.Singleton.IsServer || NetworkManager.Singleton.IsConnectedClient);

        void Update()
        {
            if (File.Exists(Path.Combine(dir, "stop"))) { if (!leaving) NetworkManager.Singleton?.Shutdown(); Application.Quit(0); return; }
            if (busy || leaving) return;
            if (!ready)
            {
                if (!Online) return;
                ready = true;
                Put("ready_" + label + ".json", Json.Write(new Dictionary<string, object> { ["id"] = NetworkManager.Singleton.LocalClientId.ToString() }));
                return;
            }
            string file = Path.Combine(dir, $"do_{step}.json");
            if (!File.Exists(file)) return;
            string text;
            try { text = File.ReadAllText(file); }
            catch (IOException) { return; }  // Windows can refuse a file for a moment after it's written: next frame
            StartCoroutine(Run((Dictionary<string, object>)Json.Read(text)));
        }

        static List<string> Strings(Dictionary<string, object> d, string key) => ((List<object>)d[key]).Cast<string>().ToList();

        IEnumerator Run(Dictionary<string, object> todo)
        {
            busy = true;
            if (Strings(todo, "peers").Contains(label))
            {
                int frames = Convert.ToInt32(todo["frames"]), keep = Convert.ToInt32(todo["keep"]);
                // Another peer may be told to go, and act, a moment before this one: what changed here meanwhile counts too.
                var early = new List<object>();
                string before = Json.Write(Sample(todo)), noted = before;
                Put($"before_{step}_{label}.json", before);
                while (!File.Exists(Path.Combine(dir, $"go_{step}")))
                {
                    if (File.Exists(Path.Combine(dir, "stop"))) yield break;
                    yield return null;
                    if (keep < frames) continue;
                    var now = Sample(todo);
                    string text = Json.Write(now);
                    if (text != before && text != noted) early.Add(now);
                    noted = text;
                }
                string problem = null;
                if (((Dictionary<string, object>)todo["do"]).TryGetValue(label, out var action))
                {
                    if ((string)action == "_gv_leave") leaving = true;
                    else problem = adapter == null ? "no adapter" : adapter.Step((string)action, (Dictionary<string, object>)todo["args"]);
                }
                var samples = new List<object>();
                for (int i = 0; i < frames; i++)
                {
                    yield return null;
                    if (i >= frames - keep) samples.Add(Sample(todo));
                }
                if (problem == null && !Online) problem = "it lost its connection";
                Put($"state_{step}_{label}.json", Json.Write(new Dictionary<string, object> { ["samples"] = samples, ["early"] = early, ["errors"] = errors.ToList(), ["problem"] = problem ?? "" }));
                errors.Clear();
                if (leaving)
                {
                    NetworkManager.Singleton.Shutdown();
                    while (NetworkManager.Singleton != null && NetworkManager.Singleton.ShutdownInProgress) yield return null;
                    yield return new WaitForSecondsRealtime(0.2f);
                    Application.Quit(0);
                    yield break;
                }
            }
            step++;
            busy = false;
        }

        Dictionary<string, object> Sample(Dictionary<string, object> todo)
        {
            var nm = NetworkManager.Singleton;
            return new Dictionary<string, object>
            {
                ["values"] = Reader.ReadAll(Strings(todo, "keys"), adapter),
                ["actor"] = todo["actor"] is string actor ? Actor(actor) : null,
                ["roster"] = (bool)todo["roster"] ? Roster() : null,
                ["peers"] = nm.IsServer ? nm.ConnectedClientsIds.Where(i => i != nm.LocalClientId || !nm.IsClient).Select(i => (object)i.ToString()).ToList() : new List<object>(),
            };
        }

        static IEnumerable<NetworkObject> Players() =>
            NetworkManager.Singleton.SpawnManager == null ? Enumerable.Empty<NetworkObject>() : NetworkManager.Singleton.SpawnManager.SpawnedObjectsList.Where(o => o != null && o.IsPlayerObject);

        Dictionary<string, object> Roster()
        {
            var all = new Dictionary<string, object>();
            foreach (var p in Players())
            {
                object name = null;
                if (playerName != "") Reader.ReadOn(p.gameObject, playerName, out name);
                all[p.OwnerClientId.ToString()] = new Dictionary<string, object>
                {
                    ["name"] = name, ["local"] = p.IsOwner, ["pawn"] = p.PrefabIdHash.ToString(), ["position"] = Reader.Plain(p.transform.position),
                };
            }
            return all;
        }

        /// <summary>Who decides about an object here, and whether it is spawned on the network at all.</summary>
        static Dictionary<string, object> Actor(string path)
        {
            var o = path.StartsWith("player:") ? Players().FirstOrDefault(p => p.OwnerClientId.ToString() == path.Substring(7)) : null;
            if (o == null && !path.StartsWith("player:")) { var go = Reader.Find(path); if (go != null) o = go.GetComponentInParent<NetworkObject>(); }
            return new Dictionary<string, object> { ["authority"] = o != null ? (object)o.HasAuthority : null, ["replicates"] = o != null && o.IsSpawned };
        }
    }
}
