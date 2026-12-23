using System.Collections.Generic;
using System.Linq;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.AI;

namespace GameDevVerify
{
    /// <summary>
    /// gv-unity level CONFIG: bakes a NavMesh from the scene's colliders in memory (Unity's built-in builder:
    /// no package, nothing saved) and checks the level the way Godot's level audit does.
    ///   reach            no path from a start marker to a goal for the agent                         FAIL
    ///   door_clearance   a body in must_fit doesn't fit through a door (others: a note)              FAIL
    ///   stuck            a marker inside solid geometry: whatever spawns there is stuck              FAIL
    ///   budget           more triangles, meshes, lights or shadow-casting lights than the budget     WARN
    ///   navmesh          the bake produced nothing to walk on                                        FAIL
    /// Config (verify/level.json; the keys of Godot's level config):
    ///   {"scene": "Assets/Scenes/Level1.unity", "mask": -1,
    ///    "agent": {"radius": 0.3, "height": 2.0, "climb": 0.25, "slope": 45, "cell": 0.075 (voxel size; default radius / 4)},
    ///    "bodies": {"small": [0.3, 1.0], "large": [0.75, 1.95]}, "must_fit": ["small"],
    ///    "markers": {"spawn": "Spawn_", "door": "Door_", "goal": "Goal_"},
    ///    "checks": {"reach": {"from": "spawn", "to": ["goal"]}, "door_clearance": {"markers": "door", "depth": 1.0},
    ///               "stuck": {"markers": ["spawn", "goal"]},
    ///               "budget": {"tris": 250000, "meshes": 450, "lights": 6, "shadow_lights": 2}}}
    /// Markers are GameObjects whose name starts with the prefix; a door's forward (blue) axis points through it.
    /// </summary>
    public static class LevelCheck
    {
        public static Result Run(string[] args, Dictionary<string, object> config)
        {
            var r = new Result();
            string scene = config.TryGetValue("scene", out var s) ? s as string : "";
            if (string.IsNullOrEmpty(scene) || !System.IO.File.Exists(System.IO.Path.Combine(Gv.Project, scene)))
            {
                r.Error = $"scene not found: {scene} (set \"scene\" in the config)";
                return r;
            }
            EditorSceneManager.OpenScene(scene, OpenSceneMode.Single);
            Physics.SyncTransforms();
            var checks = Gv.Object(config, "checks");
            var agent = Gv.Object(config, "agent");
            float radius = (float)Gv.Number(agent, "radius", 0.3), height = (float)Gv.Number(agent, "height", 2.0);
            int mask = (int)Gv.Number(config, "mask", -1);
            string file = System.IO.Path.GetFileName(scene);

            // Markers by kind.
            var prefixes = Gv.Object(config, "markers").ToDictionary(kv => kv.Key, kv => kv.Value as string ?? "");
            var all = Object.FindObjectsByType<Transform>(FindObjectsInactive.Exclude);
            Dictionary<string, List<Transform>> markers = prefixes.ToDictionary(
                kv => kv.Key, kv => all.Where(t => kv.Value.Length > 0 && t.name.StartsWith(kv.Value)).OrderBy(t => t.name).ToList());
            int markerCount = markers.Values.Sum(l => l.Count);

            // NavMesh, baked from colliders, in memory.
            var data = Bake(agent, mask);
            var tri = NavMesh.CalculateTriangulation();
            int polys = tri.indices.Length / 3;
            if (polys == 0)
                r.Findings.Add(new Finding("navmesh", Finding.Fail, "layout", $"{file}: the NavMesh bake found nothing to walk on (colliders on the mask? agent slope and climb?)"));
            r.Lines.Add($"{file}: navmesh {polys} triangle(s); {markerCount} marker(s) ({string.Join(", ", markers.Select(kv => $"{kv.Value.Count} {kv.Key}"))})");

            if (checks.TryGetValue("reach", out var rc) && rc is Dictionary<string, object> reach)
            {
                var from = markers.TryGetValue(reach.TryGetValue("from", out var f) ? f as string ?? "" : "", out var fl) ? fl : new List<Transform>();
                foreach (string kind in Gv.Strings(reach, "to"))
                    foreach (var goal in markers.TryGetValue(kind, out var gl) ? gl : new List<Transform>())
                        foreach (var start in from)
                        {
                            r.Count++;
                            string why = Path(start.position, goal.position, radius);
                            if (why != null)
                                r.Findings.Add(new Finding("reach", Finding.Fail, "layout", $"{file}: {goal.name} can't be reached from {start.name}: {why}").On(goal.name));
                        }
            }
            if (checks.TryGetValue("door_clearance", out var dc) && dc is Dictionary<string, object> door)
            {
                float depth = (float)Gv.Number(door, "depth", 1.0);
                var mustFit = Gv.Strings(config, "must_fit");
                var bodies = Gv.Object(config, "bodies");
                foreach (var d in markers.TryGetValue(door.TryGetValue("markers", out var dm) ? dm as string ?? "door" : "door", out var dl) ? dl : new List<Transform>())
                    foreach (var body in bodies)
                    {
                        r.Count++;
                        var size = body.Value as List<object>;
                        if (size == null || size.Count < 2) continue;
                        float br = (float)(double)size[0], bh = (float)(double)size[1];
                        float? blocked = Sweep(d, br, bh, depth, mask);
                        if (blocked.HasValue)
                        {
                            bool must = mustFit.Contains(body.Key);
                            r.Findings.Add(new Finding("door_clearance", must ? Finding.Fail : Finding.Note, "art",
                                $"{file}: {body.Key} ({br * 2:0.00} m wide, {bh:0.00} m tall) doesn't fit through {d.name}: blocked {blocked.Value:0.00} m into the doorway" +
                                (must ? "" : " (not in must_fit)")).On(d.name));
                        }
                    }
            }
            if (checks.TryGetValue("stuck", out var sc) && sc is Dictionary<string, object> stuck)
            {
                foreach (string kind in Gv.Strings(stuck, "markers"))
                    foreach (var m in markers.TryGetValue(kind, out var ml) ? ml : new List<Transform>())
                    {
                        r.Count++;
                        Vector3 bottom = m.position + Vector3.up * (radius + 0.05f), top = m.position + Vector3.up * Mathf.Max(radius + 0.05f, height - radius);
                        var hits = Physics.OverlapCapsule(bottom, top, radius * 0.9f, mask, QueryTriggerInteraction.Ignore);
                        if (hits.Length > 0)
                            r.Findings.Add(new Finding("stuck", Finding.Fail, "layout", $"{file}: {m.name}: whatever is placed there is inside {hits[0].name}").On(m.name));
                    }
            }
            if (checks.TryGetValue("budget", out var bc) && bc is Dictionary<string, object> budget)
            {
                r.Count++;
                long tris = Object.FindObjectsByType<MeshFilter>(FindObjectsInactive.Exclude).Where(mf => mf.sharedMesh != null)
                    .Sum(mf => Enumerable.Range(0, mf.sharedMesh.subMeshCount).Sum(i => (long)mf.sharedMesh.GetIndexCount(i)) / 3);
                int meshes = Object.FindObjectsByType<MeshRenderer>(FindObjectsInactive.Exclude).Length + Object.FindObjectsByType<SkinnedMeshRenderer>(FindObjectsInactive.Exclude).Length;
                var lights = Object.FindObjectsByType<Light>(FindObjectsInactive.Exclude).Where(l => l.enabled).ToList();
                int shadows = lights.Count(l => l.shadows != LightShadows.None);
                void Over(string key, long have)
                {
                    if (budget.ContainsKey(key) && have > Gv.Number(budget, key, 0))
                        r.Findings.Add(new Finding("budget", Finding.Warn, "art", $"{file}: {have} {key.Replace('_', ' ')}, budget {Gv.Number(budget, key, 0)}"));
                }
                Over("tris", tris);
                Over("meshes", meshes);
                Over("lights", lights.Count);
                Over("shadow_lights", shadows);
                r.Lines.Add($"    {tris} triangle(s), {meshes} mesh(es), {lights.Count} light(s), {shadows} casting shadows");
            }
            NavMesh.RemoveAllNavMeshData();
            Object.DestroyImmediate(data);
            r.LookedAt = $"Looked at {markerCount} marker(s) and {r.Count} measurement(s) in {file}.";
            if (r.Count == 0) r.LookedAt += " (no checks configured, or no markers with these prefixes)";
            return r;
        }

        public static NavMeshData Bake(Dictionary<string, object> agent, int mask)
        {
            // A copy of the built-in agent type's settings. NavMesh.CreateSettings() would register a new agent type,
            // which Unity saves in the project's NavMeshAreas.asset: one more "New Agent" on every run.
            var settings = NavMesh.GetSettingsByID(0);
            settings.minRegionArea = 2f;
            settings.overrideTileSize = false;
            settings.agentRadius = (float)Gv.Number(agent, "radius", 0.3);
            settings.agentHeight = (float)Gv.Number(agent, "height", 2.0);
            settings.agentClimb = (float)Gv.Number(agent, "climb", 0.25);
            settings.agentSlope = (float)Gv.Number(agent, "slope", 45);
            // Unity's default voxel (a third of the radius) closes gaps a little wider than the agent: a doorway
            // that fits would read as blocked. A quarter, or "cell" when given.
            settings.overrideVoxelSize = true;
            settings.voxelSize = (float)Gv.Number(agent, "cell", settings.agentRadius / 4f);
            var sources = new List<NavMeshBuildSource>();
            var bounds = new Bounds(Vector3.zero, Vector3.one * 10000f);
            NavMeshBuilder.CollectSources(bounds, mask, NavMeshCollectGeometry.PhysicsColliders, 0, new List<NavMeshBuildMarkup>(), sources);
            var data = NavMeshBuilder.BuildNavMeshData(settings, sources, bounds, Vector3.zero, Quaternion.identity);
            NavMesh.AddNavMeshData(data);
            return data;
        }

        /// <summary>Null when the agent can walk from a to b; else why not.</summary>
        static string Path(Vector3 a, Vector3 b, float radius)
        {
            if (!NavMesh.SamplePosition(a, out var ha, 1.5f, NavMesh.AllAreas)) return $"the start {Fmt(a)} isn't on the NavMesh";
            if (!NavMesh.SamplePosition(b, out var hb, 1.5f, NavMesh.AllAreas)) return $"the goal {Fmt(b)} isn't on the NavMesh (nothing walkable within 1.5 m)";
            var path = new NavMeshPath();
            NavMesh.CalculatePath(ha.position, hb.position, NavMesh.AllAreas, path);
            if (path.status == NavMeshPathStatus.PathComplete) return null;
            var end = path.corners.Length > 0 ? path.corners[path.corners.Length - 1] : ha.position;
            return $"the closest the agent gets is {Vector3.Distance(end, hb.position):0.0} m away, at {Fmt(end)}";
        }

        /// <summary>Moves a body's capsule through the doorway along the door's forward axis; the first blocked offset, or null.</summary>
        static float? Sweep(Transform door, float radius, float height, float depth, int mask)
        {
            for (float o = -depth / 2f; o <= depth / 2f + 0.001f; o += 0.1f)
            {
                Vector3 at = door.position + door.forward * o;
                Vector3 bottom = at + Vector3.up * (radius + 0.05f), top = at + Vector3.up * Mathf.Max(radius + 0.05f, height - radius);
                if (Physics.CheckCapsule(bottom, top, radius, mask, QueryTriggerInteraction.Ignore)) return o + depth / 2f;
            }
            return null;
        }

        static string Fmt(Vector3 v) => $"({v.x:0.0}, {v.y:0.0}, {v.z:0.0})";
    }
}
