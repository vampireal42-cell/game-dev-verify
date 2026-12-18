using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text.RegularExpressions;

namespace GameDevVerify
{
    /// <summary>
    /// gv-unity input [CONFIG]: the Input System's action assets (.inputactions), the old Input Manager's
    /// axes, and what the C# code asks of them. Reads the files: no package needed.
    ///   input_missing           code asks for an action or axis that doesn't exist (it throws or never fires) FAIL
    ///   input_legacy_disabled   code uses UnityEngine.Input, but the project only has the Input System on       FAIL
    ///   input_unbound           an action with no binding                                                       FAIL
    ///   input_shared            one control on two actions of the same map: one press does both                 WARN
    ///   input_no_gamepad        an action with keys or mouse but nothing on a gamepad                           WARN
    ///   input_no_keys           an action only a gamepad can press                                              WARN
    ///   input_system_disabled   action assets, but Active Input Handling is the old Input Manager only          WARN
    ///   input_no_remap          nothing in the code rebinds: players can't change their keys                    WARN
    /// Config (verify/input.json, all optional): {"gamepad": true, "keyboard": true, "remap": true,
    ///   "allow_shared": [["Fire", "Submit"]], "ignore": ["Debug*"], "skip": ["Assets/ThirdParty"]}
    /// </summary>
    public static class InputCheck
    {
        static readonly string[] Pads = { "<Gamepad>", "<XInputController>", "<DualShockGamepad>", "<DualSenseGamepadHID>", "<SwitchProControllerHID>", "<Joystick>" };
        static readonly string[] Keys = { "<Keyboard>", "<Mouse>", "<Pointer>" };

        public static Result Run(string[] args, Dictionary<string, object> config)
        {
            var r = new Result();
            var skip = Gv.Strings(config, "skip");
            var ignore = Gv.Strings(config, "ignore").Select(p => new Regex("^" + Regex.Escape(p).Replace("\\*", ".*") + "$")).ToList();
            bool Want(string key) => !(config.TryGetValue(key, out var v) && v is bool b && !b);
            string assets = Path.Combine(Gv.Project, "Assets");
            IEnumerable<string> Files(string pattern) => Directory.GetFiles(assets, pattern, SearchOption.AllDirectories)
                .Select(f => "Assets/" + Path.GetRelativePath(assets, f).Replace('\\', '/'))
                .Where(f => !skip.Any(s => f.StartsWith(s))).OrderBy(f => f);
            var code = Files("*.cs").ToDictionary(f => f, f => StripComments(File.ReadAllText(Path.Combine(Gv.Project, f))));

            // Input System action assets.
            var maps = new Dictionary<string, Dictionary<string, List<string>>>();  // map -> action -> binding paths
            int actions = 0;
            foreach (string file in Files("*.inputactions"))
            {
                var doc = Json.Read(File.ReadAllText(Path.Combine(Gv.Project, file))) as Dictionary<string, object>;
                foreach (var map in Gv.Objects(doc ?? new Dictionary<string, object>(), "maps"))
                {
                    string mapName = map.TryGetValue("name", out var mn) ? mn as string : "";
                    var acts = maps.TryGetValue(mapName, out var existing) ? existing : maps[mapName] = new Dictionary<string, List<string>>();
                    foreach (var a in Gv.Objects(map, "actions"))
                        acts[a["name"] as string] = new List<string>();
                    foreach (var b in Gv.Objects(map, "bindings"))
                    {
                        string action = b.TryGetValue("action", out var an) ? an as string : "";
                        string path = b.TryGetValue("path", out var bp) ? bp as string ?? "" : "";
                        bool composite = b.TryGetValue("isComposite", out var ic) && ic is bool icb && icb;
                        if (!composite && path.Length > 0 && acts.TryGetValue(action, out var list)) list.Add(path);
                    }
                }
            }
            foreach (var map in maps)
            {
                var owner = new Dictionary<string, List<string>>();
                foreach (var act in map.Value)
                {
                    string full = $"{map.Key}/{act.Key}";
                    if (ignore.Any(x => x.IsMatch(act.Key) || x.IsMatch(full))) continue;
                    actions++;
                    var paths = act.Value;
                    if (paths.Count == 0)
                    {
                        r.Findings.Add(new Finding("input_unbound", Finding.Fail, "code", $"'{full}' has no binding: nothing triggers it").On(full));
                        continue;
                    }
                    bool pad = paths.Any(p => Pads.Any(p.StartsWith)), keys = paths.Any(p => Keys.Any(p.StartsWith));
                    if (!pad && keys && Want("gamepad"))
                    {
                        // A pointer action (Point, Click, ScrollWheel: Unity's UI map has them) or a desktop one
                        // (fullscreen, a screenshot, a debug view): a gamepad player doesn't look for these.
                        bool pointer = paths.All(p => p.StartsWith("<Mouse>") || p.StartsWith("<Pointer>") || p.StartsWith("<Pen>") || p.StartsWith("<Touchscreen>") || p.StartsWith("<XRController>") || p.Contains("TrackedDevice"));
                        bool desktop = Regex.IsMatch(act.Key, "fullscreen|screenshot|debug|console|wireframe", RegexOptions.IgnoreCase);
                        r.Findings.Add(new Finding("input_no_gamepad", pointer || desktop ? Finding.Note : Finding.Warn, "code",
                            $"'{full}' has nothing on a gamepad" + (pointer ? " (a pointer action: a gamepad works the UI by navigating instead)" : desktop ? " (a desktop action: fine if gamepad players never need it)" : "")).On(full));
                    }
                    if (pad && !keys && Want("keyboard"))
                        r.Findings.Add(new Finding("input_no_keys", Finding.Warn, "code", $"'{full}' has nothing on the keyboard or mouse").On(full));
                    foreach (var p in paths.Distinct())
                        (owner.TryGetValue(p, out var o) ? o : owner[p] = new List<string>()).Add(act.Key);
                }
                var allowed = config.TryGetValue("allow_shared", out var al) && al is List<object> pairs
                    ? pairs.OfType<List<object>>().Select(x => x.Select(y => y as string).ToList()).ToList() : new List<List<string>>();
                foreach (var shared in owner.Where(o => o.Value.Count > 1))
                {
                    var names = shared.Value;
                    if (allowed.Any(pair => names.All(pair.Contains))) continue;
                    r.Findings.Add(new Finding("input_shared", Finding.Warn, "code",
                        $"{shared.Key} is on {string.Join(" and ", names.Select(n => $"'{map.Key}/{n}'"))}: one press does both (allow_shared, or put them in different maps, if that's meant)").On($"{map.Key}/{names[0]}"));
                }
            }
            // Code that asks for Input System actions by name.
            var findAction = new Regex("(?:FindAction|FindActionMap)\\s*\\(\\s*\"([^\"]+)\"|\\[\\s*\"([^\"]+/[^\"]+)\"\\s*\\]|\"([A-Za-z0-9 _-]+)/([A-Za-z0-9 _-]+)\"");
            int asked = 0;
            if (maps.Count > 0)
            {
                foreach (var file in code)
                    foreach (Match m in findAction.Matches(file.Value))
                    {
                        string name = m.Groups[1].Success ? m.Groups[1].Value : m.Groups[2].Success ? m.Groups[2].Value : $"{m.Groups[3].Value}/{m.Groups[4].Value}";
                        string mapPart = name.Contains("/") ? name.Split('/')[0] : null;
                        string actPart = name.Contains("/") ? name.Split('/')[1] : name;
                        // "Map/Action" literals only count when the map exists (they could be paths of anything).
                        if (m.Groups[3].Success && !maps.ContainsKey(mapPart)) continue;
                        asked++;
                        bool isMap = m.Value.StartsWith("FindActionMap");
                        bool exists = isMap ? maps.ContainsKey(name)
                            : mapPart != null ? maps.TryGetValue(mapPart, out var mp) && mp.ContainsKey(actPart)
                            : maps.Values.Any(mp2 => mp2.ContainsKey(actPart));
                        if (!exists)
                            r.Findings.Add(new Finding("input_missing", Finding.Fail, "code",
                                $"{file.Key}:{Line(file.Value, m.Index)} asks for the {(isMap ? "action map" : "action")} '{name}', which no .inputactions asset has (null at run time)").On(name));
                    }
            }
            // The old Input Manager.
            var legacy = new Regex("\\bInput\\.(GetAxis|GetAxisRaw|GetButton|GetButtonDown|GetButtonUp)\\s*\\(\\s*\"([^\"]+)\"");
            var anyLegacy = new Regex("\\bInput\\.(GetAxis|GetAxisRaw|GetButton|GetButtonDown|GetButtonUp|GetKey|GetKeyDown|GetKeyUp|GetMouseButton|GetMouseButtonDown|GetMouseButtonUp|mousePosition|touchCount|GetTouch)\\b");
            var axes = new HashSet<string>(Regex.Matches(Read("ProjectSettings/InputManager.asset"), "m_Name: (.+)").Cast<Match>().Select(m => m.Groups[1].Value.Trim()));
            int handler = int.TryParse(Regex.Match(Read("ProjectSettings/ProjectSettings.asset"), "activeInputHandler: (\\d)").Groups[1].Value, out var h) ? h : 0;
            string firstLegacy = null;
            foreach (var file in code)
            {
                foreach (Match m in legacy.Matches(file.Value))
                {
                    asked++;
                    if (!axes.Contains(m.Groups[2].Value))
                        r.Findings.Add(new Finding("input_missing", Finding.Fail, "code",
                            $"{file.Key}:{Line(file.Value, m.Index)} calls Input.{m.Groups[1].Value}(\"{m.Groups[2].Value}\"), but the Input Manager has no axis '{m.Groups[2].Value}' (it throws at run time)").On(m.Groups[2].Value));
                }
                var any = anyLegacy.Match(file.Value);
                if (any.Success && firstLegacy == null) firstLegacy = $"{file.Key}:{Line(file.Value, any.Index)} (Input.{any.Groups[1].Value})";
            }
            if (handler == 1 && firstLegacy != null)
                r.Findings.Add(new Finding("input_legacy_disabled", Finding.Fail, "code",
                    $"{firstLegacy} uses the old Input Manager, but Active Input Handling (Player settings) is the Input System only: it throws InvalidOperationException"));
            if (handler == 0 && maps.Count > 0)
                r.Findings.Add(new Finding("input_system_disabled", Finding.Warn, "code",
                    $"the project has Input System action assets, but Active Input Handling (Player settings) is the old Input Manager only: they never fire"));
            if (maps.Count > 0 && Want("remap") && !code.Values.Any(c => c.Contains("PerformInteractiveRebinding") || c.Contains("ApplyBindingOverride")))
                r.Findings.Add(new Finding("input_no_remap", Finding.Warn, "code",
                    "nothing in the code rebinds (PerformInteractiveRebinding, ApplyBindingOverride): players can't change their keys, which many players need"));
            r.Count = actions + asked;
            r.Lines.Add($"{maps.Count} action map(s), {actions} action(s); {asked} place(s) in {code.Count} script(s) ask for one; Active Input Handling: {new[] { "old Input Manager", "Input System", "both" }[System.Math.Min(2, System.Math.Max(0, handler))]}");
            r.LookedAt = $"Looked at {actions} action(s) and {asked} use(s) in code.";
            return r;
        }

        static string Read(string rel)
        {
            string p = Path.Combine(Gv.Project, rel);
            return File.Exists(p) ? File.ReadAllText(p) : "";
        }

        static int Line(string text, int index) => text.Take(index).Count(c => c == '\n') + 1;

        /// <summary>Blanks // and /* */ comments, keeping line numbers.</summary>
        public static string StripComments(string code) =>
            Regex.Replace(code, "//[^\n]*|/\\*.*?\\*/|\"(?:[^\"\\\\]|\\\\.)*\"", m => m.Value.StartsWith("\"") ? m.Value : Regex.Replace(m.Value, "[^\n]", " "), RegexOptions.Singleline);
    }
}
