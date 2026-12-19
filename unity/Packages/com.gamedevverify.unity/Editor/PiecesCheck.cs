using System.Collections.Generic;
using System.IO;
using System.Linq;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;

namespace GameDevVerify
{
    /// <summary>
    /// gv-unity pieces CONFIG [--only PREFIX]: modular kit pieces (prefabs) before you build with them, as Godot's
    /// piece check does. Each piece stands alone at the origin of an empty scene; Unity runs the structure and physics
    /// probes, writes reports/gv/pieces_raw.json with its visible triangles, and gv-unity finishes with the z-fighting
    /// search and the report (core/pieces.py, which lists the codes).
    /// Config (verify/pieces.json; metres, in the piece's own space):
    ///   {"pieces": ["Assets/Kit", "Assets/Kit/Door.prefab"], "mask": -1 (layers that count as solid world),
    ///    "bodies": {"small": [0.3, 1.0]} (capsule radius, full height), "must_fit": ["small"], "blocker": "small",
    ///    "climber": "small", "max_slope": 40, "root_type": "" (a component the root must have), "skip_meshes": ["Fx*"],
    ///    "rules": {"Door*": {"passes": [[0, 0, -1], [0, 0, 1]], "blocks": [[x, y, z], [x, y, z]],
    ///              "top": {"rect": [x0, z0, x1, z1], "low": 0.0, "high": 0.0},
    ///              "climb": {"from": [x, y, z], "to": [x, y, z], "grounds": [{"min": [..], "max": [..]}]},
    ///              "run": 4.0 (spacing along +X when butted in a run; 0 = stacked), "no_collision": true}}}
    /// A LODGroup's lower levels are its far stand-in: searched on their own, left out of the collision box.
    /// </summary>
    public static class PiecesCheck
    {
        const float ShortSlack = 0.02f, LongSlack = 0.35f, StepLift = 0.12f, Leg = 0.25f, ClimbMiss = 0.3f;
        const int TopGrid = 8, MaxTris = 20000;

        public static Result Run(string[] args, Dictionary<string, object> config)
        {
            var r = new Result { Partial = true };
            var errors = new List<string>();
            var paths = PiecePaths(config, Gv.Arg(args, "--only"), errors);
            if (errors.Count > 0) { r.Error = string.Join("; ", errors); return r; }
            if (paths.Count == 0) { r.Error = "no pieces matched (set \"pieces\" in the config: folders or .prefab files)"; return r; }
            var probe = new Probe(config);
            var pieces = new List<object>();
            EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Single);
            foreach (var path in paths) pieces.Add(probe.Check(path));
            var raw = new Dictionary<string, object> { ["unit"] = 1.0, ["up"] = 1, ["pieces"] = pieces };
            Directory.CreateDirectory(Report.Folder(Gv.Project));
            File.WriteAllText(Path.Combine(Report.Folder(Gv.Project), "pieces_raw.json"), Json.Write(raw));
            r.Lines.Add($"probed {paths.Count} piece(s); z-fighting next");
            r.Count = paths.Count;
            return r;
        }

        public static List<string> PiecePaths(Dictionary<string, object> config, string only, List<string> errors)
        {
            var outp = new List<string>();
            foreach (var entry in Gv.Strings(config, "pieces"))
            {
                if (entry.EndsWith(".prefab"))
                {
                    if (File.Exists(Path.Combine(Gv.Project, entry))) outp.Add(entry);
                    else errors.Add("piece not found: " + entry);
                    continue;
                }
                string dir = Path.Combine(Gv.Project, entry);
                if (!Directory.Exists(dir)) { errors.Add("pieces folder not found: " + entry); continue; }
                outp.AddRange(Directory.GetFiles(dir, "*.prefab").Select(f => entry.TrimEnd('/') + "/" + Path.GetFileName(f)).OrderBy(p => p));
            }
            if (!string.IsNullOrEmpty(only)) outp = outp.Where(p => Path.GetFileName(p).StartsWith(only)).ToList();
            return outp;
        }

        class Probe
        {
            readonly Dictionary<string, object> config;
            readonly int mask;
            readonly Dictionary<string, Vector2> bodies = new Dictionary<string, Vector2>();
            readonly List<string> mustFit;

            public Probe(Dictionary<string, object> cfg)
            {
                config = cfg;
                mask = (int)Gv.Number(cfg, "mask", Physics.DefaultRaycastLayers);
                foreach (var kv in Gv.Object(cfg, "bodies"))
                    if (kv.Value is List<object> pair && pair.Count >= 2)
                        bodies[kv.Key] = new Vector2(System.Convert.ToSingle(pair[0]), System.Convert.ToSingle(pair[1]));
                if (bodies.Count == 0) bodies["default"] = new Vector2(0.3f, 1.0f);
                mustFit = Gv.Strings(cfg, "must_fit");
                if (mustFit.Count == 0) mustFit.Add(bodies.Keys.First());
            }

            Dictionary<string, object> RuleFor(string name)
            {
                var rules = Gv.Object(config, "rules");
                if (rules.TryGetValue(name, out var exact) && exact is Dictionary<string, object> d) return d;
                foreach (var kv in rules)
                    if ((kv.Key.Contains("*") || kv.Key.Contains("?")) && Gv.Glob(name, kv.Key) && kv.Value is Dictionary<string, object> g) return g;
                return new Dictionary<string, object>();
            }

            public Dictionary<string, object> Check(string path)
            {
                string name = Path.GetFileNameWithoutExtension(path);
                var rule = RuleFor(name);
                var findings = new List<object>();
                var notes = new List<object>();
                var result = new Dictionary<string, object> { ["name"] = name, ["path"] = path, ["rule"] = rule.Count > 0, ["findings"] = findings, ["notes"] = notes };
                void Fault(string code, string fixer, string text) => findings.Add(new Dictionary<string, object>
                    { ["check"] = code, ["level"] = "fail", ["fixer"] = fixer, ["text"] = name + ": " + text, ["node"] = path });
                var prefab = AssetDatabase.LoadAssetAtPath<GameObject>(path);
                if (prefab == null) { Fault("piece_load", "art", "does not load"); return result; }
                var piece = (GameObject)PrefabUtility.InstantiatePrefab(prefab);
                piece.transform.SetPositionAndRotation(Vector3.zero, Quaternion.identity);
                Physics.SyncTransforms();
                try
                {
                    Structure(piece, rule, Fault);
                    var near = new List<object>();
                    var far = new List<object>();
                    Triangles(piece, near, far, notes);
                    result["tris"] = near;
                    if (far.Count > 0) result["far"] = far;
                    if (rule.TryGetValue("run", out var run)) result["run"] = System.Convert.ToDouble(run);
                    if (rule.TryGetValue("passes", out var p)) Passes(Points(p), Fault, notes);
                    if (rule.TryGetValue("blocks", out var b)) Blocks(Points(b), Fault);
                    if (rule.TryGetValue("top", out var t) && t is Dictionary<string, object> top) Top(top, Fault);
                    if (rule.TryGetValue("climb", out var c) && c is Dictionary<string, object> climb) Climb(climb, Fault);
                    if (rule.Count == 0) notes.Add("no rule: structure and z-fighting only");
                }
                finally
                {
                    Object.DestroyImmediate(piece);
                    Physics.SyncTransforms();
                }
                return result;
            }

            static List<Vector3> Points(object v) =>
                v is List<object> list ? list.OfType<List<object>>().Select(Vec).ToList() : new List<Vector3>();

            static Vector3 Vec(object v) => v is List<object> l && l.Count >= 3
                ? new Vector3(System.Convert.ToSingle(l[0]), System.Convert.ToSingle(l[1]), System.Convert.ToSingle(l[2])) : Vector3.zero;

            static string Fmt(Vector3 v) => $"({v.x:0.00}, {v.y:0.00}, {v.z:0.00})";

            bool Skipped(Component c) => Gv.Strings(config, "skip_meshes").Any(p => Gv.Glob(c.name, p));

            /// <summary>Renderers drawn only from a LODGroup's lower levels: the far stand-in.</summary>
            static HashSet<Renderer> FarOnly(GameObject piece)
            {
                var far = new HashSet<Renderer>();
                foreach (var group in piece.GetComponentsInChildren<LODGroup>())
                {
                    var lods = group.GetLODs();
                    if (lods.Length < 2) continue;
                    var first = new HashSet<Renderer>(lods[0].renderers.Where(x => x != null));
                    foreach (var lod in lods.Skip(1))
                        foreach (var rend in lod.renderers)
                            if (rend != null && !first.Contains(rend)) far.Add(rend);
                }
                return far;
            }

            void Structure(GameObject piece, Dictionary<string, object> rule, System.Action<string, string, string> fault)
            {
                string rootType = config.TryGetValue("root_type", out var rt) ? rt as string ?? "" : "";
                if (rootType.Length > 0 && !piece.GetComponents<Component>().Any(c => c != null && c.GetType().Name == rootType))
                    fault("piece_structure", "art", $"the root has no {rootType}");
                foreach (var body in piece.GetComponentsInChildren<Rigidbody>())
                    if (!body.isKinematic) fault("piece_structure", "art", $"{body.name} has a Rigidbody that isn't kinematic: a kit piece shouldn't move");
                var cols = piece.GetComponentsInChildren<Collider>().Where(c => c.enabled && !c.isTrigger).ToList();
                bool none = rule.TryGetValue("no_collision", out var nc) && nc is bool nb && nb;
                if (none)
                {
                    if (cols.Count > 0) fault("piece_structure", "art", $"marked no_collision but has {cols.Count} collider(s)");
                    return;
                }
                if (cols.Count == 0) { fault("piece_structure", "art", "no collider"); return; }
                foreach (var c in cols)
                    if (((1 << c.gameObject.layer) & mask) == 0)
                        fault("piece_structure", "art", $"{c.name} is on layer {LayerMask.LayerToName(c.gameObject.layer)}, not one of the world layers (mask {mask})");
                var box = cols[0].bounds;
                foreach (var c in cols.Skip(1)) box.Encapsulate(c.bounds);
                var farOnly = FarOnly(piece);
                var rends = piece.GetComponentsInChildren<Renderer>().Where(x => x.enabled && !farOnly.Contains(x) && !Skipped(x)
                    && (x is MeshRenderer || x is SkinnedMeshRenderer)).ToList();
                if (rends.Count == 0) return;
                var vis = rends[0].bounds;
                foreach (var x in rends.Skip(1)) vis.Encapsulate(x.bounds);
                bool shortOf = box.min.x > vis.min.x + ShortSlack || box.min.y > vis.min.y + ShortSlack || box.min.z > vis.min.z + ShortSlack
                    || box.max.x < vis.max.x - ShortSlack || box.max.y < vis.max.y - ShortSlack || box.max.z < vis.max.z - ShortSlack;
                var grown = vis;
                grown.Expand(LongSlack * 2f);
                bool past = !(grown.Contains(box.min) && grown.Contains(box.max));
                if (shortOf || past)
                    fault("piece_collision_box", "art", $"collision box {Fmt(box.min)}..{Fmt(box.max)} doesn't match the mesh box {Fmt(vis.min)}..{Fmt(vis.max)} ({(shortOf ? "stops short of the mesh" : "reaches far past the mesh")})");
            }

            void Triangles(GameObject piece, List<object> near, List<object> far, List<object> notes)
            {
                var farOnly = FarOnly(piece);
                int total = 0;
                foreach (var rend in piece.GetComponentsInChildren<Renderer>())
                {
                    if (!rend.enabled || Skipped(rend)) continue;
                    Mesh mesh = rend is SkinnedMeshRenderer sk ? sk.sharedMesh : rend.GetComponent<MeshFilter>()?.sharedMesh;
                    if (mesh == null) continue;
                    var verts = mesh.vertices;
                    var m = rend.transform.localToWorldMatrix;
                    var into = farOnly.Contains(rend) ? far : near;
                    for (int s = 0; s < mesh.subMeshCount; s++)
                    {
                        if (mesh.GetTopology(s) != MeshTopology.Triangles) continue;
                        var idx = mesh.GetTriangles(s);
                        for (int i = 0; i + 2 < idx.Length; i += 3)
                        {
                            if (total >= MaxTris) { notes.Add($"z-fighting searched the first {MaxTris} triangles only"); return; }
                            Vector3 a = m.MultiplyPoint3x4(verts[idx[i]]), b = m.MultiplyPoint3x4(verts[idx[i + 1]]), c = m.MultiplyPoint3x4(verts[idx[i + 2]]);
                            var n = Vector3.Cross(b - a, c - a);  // Unity: front faces wind clockwise
                            if (n.sqrMagnitude < 1e-16f) continue;
                            n.Normalize();
                            into.Add(new List<object> { a.x, a.y, a.z, b.x, b.y, b.z, c.x, c.y, c.z, n.x, n.y, n.z });
                            total++;
                        }
                    }
                }
            }

            bool BodyPasses(Vector3 from, Vector3 to, Vector2 body)
            {
                float r = body.x, h = Mathf.Max(body.y, body.x * 2f);
                float lift = h * 0.5f + StepLift;
                int legs = Mathf.Max(Mathf.CeilToInt(Vector3.Distance(from, to) / Leg), 1);
                for (int i = 0; i < legs; i++)
                {
                    Vector3 a = Vector3.Lerp(from, to, (float)i / legs), b = Vector3.Lerp(from, to, (float)(i + 1) / legs);
                    Vector3 centre = a + Vector3.up * lift, half = Vector3.up * (h * 0.5f - r);
                    if (Physics.CheckCapsule(centre - half, centre + half, r, mask, QueryTriggerInteraction.Ignore)) return false;
                    var move = b - a;
                    if (move.sqrMagnitude > 0f && Physics.CapsuleCast(centre - half, centre + half, r, move.normalized, move.magnitude, mask, QueryTriggerInteraction.Ignore))
                        return false;
                }
                return true;
            }

            void Passes(List<Vector3> ends, System.Action<string, string, string> fault, List<object> notes)
            {
                if (ends.Count < 2) { fault("piece_structure", "", "rule error: passes needs two points"); return; }
                var fits = new List<string>();
                var stuck = new List<string>();
                foreach (var kv in bodies)
                    (BodyPasses(ends[0], ends[1], kv.Value) && BodyPasses(ends[1], ends[0], kv.Value) ? fits : stuck).Add(kv.Key);
                notes.Add("gets through: " + (fits.Count > 0 ? string.Join(", ", fits) : "nobody"));
                if (stuck.Count > 0) notes.Add("too big: " + string.Join(", ", stuck));
                foreach (var b in mustFit)
                    if (stuck.Contains(b)) fault("piece_passes", "level", $"{b} can't get through");
            }

            void Blocks(List<Vector3> ends, System.Action<string, string, string> fault)
            {
                if (ends.Count < 2) { fault("piece_structure", "", "rule error: blocks needs two points"); return; }
                string blocker = config.TryGetValue("blocker", out var bl) ? bl as string ?? mustFit[0] : mustFit[0];
                var body = bodies.TryGetValue(blocker, out var bb) ? bb : new Vector2(0.3f, 1f);
                if (BodyPasses(ends[0], ends[1], body)) fault("piece_blocks", "level", $"{blocker} walks through it from {Fmt(ends[0])} to {Fmt(ends[1])}");
                else if (BodyPasses(ends[1], ends[0], body)) fault("piece_blocks", "level", $"{blocker} walks through it from {Fmt(ends[1])} to {Fmt(ends[0])}");
            }

            void Top(Dictionary<string, object> spec, System.Action<string, string, string> fault)
            {
                var rect = spec.TryGetValue("rect", out var rv) && rv is List<object> rl && rl.Count >= 4
                    ? rl.Select(System.Convert.ToSingle).ToArray() : new[] { -0.5f, -0.5f, 0.5f, 0.5f };
                float low = (float)Gv.Number(spec, "low", 0), high = (float)Gv.Number(spec, "high", low);
                float maxSlope = (float)Gv.Number(config, "max_slope", 40);
                int holes = 0, steep = 0, off = 0;
                for (int i = 0; i <= TopGrid; i++)
                    for (int j = 0; j <= TopGrid; j++)
                    {
                        float x = Mathf.Lerp(rect[0], rect[2], (float)i / TopGrid), z = Mathf.Lerp(rect[1], rect[3], (float)j / TopGrid);
                        var start = new Vector3(x, high + 2f, z);
                        if (!Physics.Raycast(start, Vector3.down, out var hit, high - low + 4f, mask, QueryTriggerInteraction.Ignore)) { holes++; continue; }
                        if (Vector3.Angle(hit.normal, Vector3.up) > maxSlope) steep++;
                        if (hit.point.y < low - 0.03f || hit.point.y > high + 0.03f) off++;
                    }
                int probes = (TopGrid + 1) * (TopGrid + 1);
                if (holes > 0) fault("piece_top", "art", $"{holes} of {probes} probes on its top fall through");
                if (steep > 0) fault("piece_top", "art", $"{steep} of {probes} probes land on ground steeper than {maxSlope:0}°");
                if (off > 0) fault("piece_top", "art", $"{off} of {probes} probes land off the expected height {low:0.00}-{high:0.00} m");
            }

            void Climb(Dictionary<string, object> spec, System.Action<string, string, string> fault)
            {
                Vector3 from = spec.TryGetValue("from", out var f) ? Vec(f) : Vector3.zero, to = spec.TryGetValue("to", out var t) ? Vec(t) : Vector3.zero;
                string climber = config.TryGetValue("climber", out var cl) ? cl as string ?? mustFit[0] : mustFit[0];
                var body = bodies.TryGetValue(climber, out var bb) ? bb : new Vector2(0.3f, 1f);
                var extra = new List<GameObject>();
                if (from.y >= -0.01f) extra.Add(Box(new Vector3(0f, -0.5f, 0f), new Vector3(60f, 1f, 60f)));
                foreach (var g in Gv.Objects(spec, "grounds"))
                {
                    Vector3 lo = Vec(g.TryGetValue("min", out var mn) ? mn : null), hi = Vec(g.TryGetValue("max", out var mx) ? mx : null);
                    extra.Add(Box((lo + hi) * 0.5f, hi - lo));
                }
                var walker = new GameObject("gv_walker");
                var cc = walker.AddComponent<CharacterController>();
                float h = Mathf.Max(body.y, body.x * 2f);
                cc.radius = body.x; cc.height = h; cc.center = Vector3.up * (h * 0.5f); cc.slopeLimit = 45f;
                cc.stepOffset = Mathf.Min(0.3f, h * 0.3f); cc.skinWidth = Mathf.Max(0.01f, body.x * 0.1f);
                walker.transform.position = from + Vector3.up * 0.05f;
                Physics.SyncTransforms();
                const float dt = 1f / 60f, speed = 4f, gravity = 20f;
                float limit = Mathf.Max(4f, Vector3.Distance(from, to) / speed * 1.6f), fall = 0f;
                for (int i = 0; i < (int)(limit / dt); i++)
                {
                    var p = walker.transform.position;
                    var flat = new Vector3(to.x - p.x, 0f, to.z - p.z);
                    if (flat.magnitude <= 0.1f) break;
                    fall = cc.isGrounded ? -1f : fall - gravity * dt;
                    cc.Move((flat.normalized * speed + Vector3.up * fall) * dt);
                }
                var end = walker.transform.position;
                float miss = Mathf.Max(new Vector2(to.x - end.x, to.z - end.z).magnitude, Mathf.Abs(end.y - to.y) - 0.1f);
                Object.DestroyImmediate(walker);
                foreach (var e in extra) Object.DestroyImmediate(e);
                Physics.SyncTransforms();
                if (miss > ClimbMiss) fault("piece_climb", "level", $"{climber} walking from {Fmt(from)} to {Fmt(to)} stops {miss:0.0} m short");
            }

            static GameObject Box(Vector3 centre, Vector3 size)
            {
                var go = new GameObject("gv_ground");
                go.transform.position = centre;
                go.AddComponent<BoxCollider>().size = size;
                return go;
            }
        }
    }
}
