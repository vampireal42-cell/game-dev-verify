#if GV_PHYSICS2D
using System.Collections.Generic;
using System.Linq;
using UnityEditor.SceneManagement;
using UnityEngine;
#if GV_TILEMAP
using UnityEngine.Tilemaps;
#endif

namespace GameDevVerify
{
    /// <summary>
    /// gv-unity level2d CONFIG: a 2D level, as Godot's level2d audits one (world units, y up).
    ///   reach            topdown: no path for the body (a grid walked with the body's circle); platformer: no chain of
    ///                    jumps from the spawn's platform to the goal's                                         FAIL
    ///   door_clearance   a must_fit body stops in a door (its local +X, the red arrow, points through it)      FAIL
    ///   stuck            a body standing on a marker is inside solid geometry                                  FAIL
    ///   budget           more GameObjects, renderers, 2D lights or colliders than the budget                  WARN
    /// Solid: enabled, non-trigger Collider2Ds on the mask that aren't on a moving Rigidbody2D, and the cells of
    /// Tilemaps with a TilemapCollider2D whose tiles collide.
    /// Config (verify/level2d.json; Godot's keys, in world units):
    ///   {"scene": "Assets/Scenes/Platformer.unity" (or "scenes": [...], every level with the same rules),
    ///    "mode": "platformer" | "topdown", "mask": -1,
    ///    "bodies": {"player": [0.3, 1.0]} (capsule radius, full height), "must_fit": ["player"],
    ///    "markers": {"spawn": "Spawn_", "door": "Door_", "goal": "Goal_"},
    ///    "checks": {"reach": {"from": "spawn", "to": ["goal"]}, "jumps": {"height": 2, "distance": 4, "fall_bonus": 0.5},
    ///               "door_clearance": {"markers": "door", "depth": 1}, "stuck": {"markers": ["spawn", "goal"]},
    ///               "budget": {"nodes": 3000, "canvas_items": 2000, "lights": 8, "shadow_lights": 2, "shapes": 1500}}}
    /// </summary>
    public static class LevelCheck2D
    {
        const float Tol = 0.05f;

        public static Result Run(string[] args, Dictionary<string, object> config)
        {
            var r = new Result();
            // "scene": one level, or "scenes": every level of a game, each with the same rules (findings name their level).
            var scenes = Gv.Strings(config, "scenes");
            if (scenes.Count == 0) scenes = new List<string> { config.TryGetValue("scene", out var s) ? s as string : "" };
            foreach (var scene in scenes)
            {
                if (string.IsNullOrEmpty(scene) || !System.IO.File.Exists(System.IO.Path.Combine(Gv.Project, scene)))
                {
                    r.Error = $"scene not found: {scene} (set \"scene\" or \"scenes\" in the config)";
                    return r;
                }
                EditorSceneManager.OpenScene(scene, OpenSceneMode.Single);
                Physics2D.SyncTransforms();
                new Audit(config, r, System.IO.Path.GetFileName(scene)).Go();
            }
            return r;
        }

        class Audit
        {
            readonly Dictionary<string, object> config;
            readonly Result r;
            readonly string file;
            readonly int mask;
            readonly Dictionary<string, List<Transform>> markers = new Dictionary<string, List<Transform>>();

            public Audit(Dictionary<string, object> cfg, Result result, string sceneFile)
            {
                config = cfg; r = result; file = sceneFile;
                mask = (int)Gv.Number(cfg, "mask", Physics2D.DefaultRaycastLayers);
            }

            void Add(string code, string level, string text, string node = "") =>
                r.Findings.Add(new Finding(code, level, "layout", $"{file}: {text}").On(node));

            Vector2 Body(string name)
            {
                var bodies = Gv.Object(config, "bodies");
                if (bodies.TryGetValue(name, out var v) && v is List<object> l && l.Count >= 2)
                    return new Vector2(System.Convert.ToSingle(l[0]), System.Convert.ToSingle(l[1]));
                return new Vector2(0.3f, 1f);
            }

            List<string> Fits()
            {
                var m = Gv.Strings(config, "must_fit");
                if (m.Count > 0) return m;
                var keys = Gv.Object(config, "bodies").Keys.ToList();
                return keys.Count > 0 ? keys : new List<string> { "player" };
            }

            static Vector2 Size(Vector2 body) => new Vector2(body.x * 2f, Mathf.Max(body.y, body.x * 2f));

            bool Overlaps(Vector2 body, Vector2 centre) =>
                Physics2D.OverlapCapsuleAll(centre, Size(body), CapsuleDirection2D.Vertical, 0f, mask).Any(Solid);

            /// <summary>What a body can't stand inside: not a trigger (a coin, a zone), and not on a moving body (the
            /// player itself, a crate): those move out of the way or aren't there to stand in.</summary>
            static bool Solid(Collider2D c) =>
                c != null && !c.isTrigger && (c.attachedRigidbody == null || c.attachedRigidbody.bodyType == RigidbodyType2D.Static);

            public void Go()
            {
                var prefixes = Gv.Object(config, "markers");
                if (prefixes.Count == 0) prefixes = new Dictionary<string, object> { ["spawn"] = "Spawn_", ["door"] = "Door_", ["goal"] = "Goal_" };
                var all = Object.FindObjectsByType<Transform>(FindObjectsInactive.Exclude);
                foreach (var kv in prefixes)
                {
                    string p = kv.Value as string ?? "";
                    markers[kv.Key] = all.Where(t => p.Length > 0 && t.name.StartsWith(p)).OrderBy(t => t.name).ToList();
                }
                var checks = Gv.Object(config, "checks");
                var rects = SolidRects();
                r.Count += 1;
                if (checks.TryGetValue("budget", out var b) && b is Dictionary<string, object> budget) Budget(budget);
                if (checks.TryGetValue("stuck", out var st) && st is Dictionary<string, object> stuck) Stuck(stuck);
                if (checks.TryGetValue("door_clearance", out var dc) && dc is Dictionary<string, object> doors) Doors(doors);
                if (checks.TryGetValue("reach", out var rc) && rc is Dictionary<string, object> reach)
                {
                    if ((config.TryGetValue("mode", out var m) ? m as string : "topdown") == "platformer")
                        ReachJumps(reach, checks.TryGetValue("jumps", out var j) && j is Dictionary<string, object> jumps ? jumps : new Dictionary<string, object>(), rects);
                    else ReachGrid(reach, rects);
                }
                r.LookedAt = (string.IsNullOrEmpty(r.LookedAt) ? "Looked at " : r.LookedAt.TrimEnd('.') + "; ") + $"{file}: {rects.Count} solid collider(s) and tile cell(s), " + string.Join(", ", markers.Select(kv => $"{kv.Value.Count} {kv.Key}")) + ".";
            }

            /// <summary>World rects of the level's static collision: colliders, and each colliding tile.</summary>
            public List<Rect> SolidRects()
            {
                var outp = new List<Rect>();
                foreach (var c in Object.FindObjectsByType<Collider2D>(FindObjectsInactive.Exclude))
                {
                    if (!c.enabled || c.isTrigger || ((1 << c.gameObject.layer) & mask) == 0) continue;
                    if (c.attachedRigidbody != null && c.attachedRigidbody.bodyType == RigidbodyType2D.Dynamic) continue;
                    if (c is CompositeCollider2D) continue;
#if GV_TILEMAP
                    if (c is TilemapCollider2D tc)
                    {
                        var map = tc.GetComponent<Tilemap>();
                        foreach (var cell in map.cellBounds.allPositionsWithin)
                        {
                            if (!map.HasTile(cell) || map.GetColliderType(cell) == Tile.ColliderType.None) continue;
                            Vector3 lo = map.CellToWorld(cell), hi = map.CellToWorld(cell + new Vector3Int(1, 1, 0));
                            outp.Add(Rect.MinMaxRect(Mathf.Min(lo.x, hi.x), Mathf.Min(lo.y, hi.y), Mathf.Max(lo.x, hi.x), Mathf.Max(lo.y, hi.y)));
                        }
                        continue;
                    }
#endif
                    var bb = c.bounds;
                    outp.Add(Rect.MinMaxRect(bb.min.x, bb.min.y, bb.max.x, bb.max.y));
                }
                return outp;
            }

            void Budget(Dictionary<string, object> spec)
            {
                var gos = Object.FindObjectsByType<GameObject>(FindObjectsInactive.Include);
                var comps = gos.SelectMany(g => g.GetComponents<Component>()).Where(c => c != null).ToList();
                var counts = new Dictionary<string, int>
                {
                    ["nodes"] = gos.Length,
                    ["canvas_items"] = comps.Count(c => c is Renderer),
                    ["lights"] = comps.Count(c => c.GetType().Name == "Light2D"),
                    ["shadow_lights"] = comps.Count(c => c.GetType().Name == "Light2D" && ShadowsOn(c)),
                    ["shapes"] = comps.Count(c => c is Collider2D),
                };
                foreach (var kv in counts)
                    if (spec.TryGetValue(kv.Key, out var lim) && kv.Value > System.Convert.ToInt32(lim))
                        Add("budget", Finding.Warn, $"{kv.Value} {kv.Key.Replace('_', ' ')}, budget {System.Convert.ToInt32(lim)}");
                r.Lines.Add(file + ": " + string.Join(", ", counts.Select(kv => $"{kv.Value} {kv.Key.Replace('_', ' ')}")));
            }

            static bool ShadowsOn(Component light)
            {
                var p = light.GetType().GetProperty("shadowsEnabled");
                return p != null && p.GetValue(light) is bool on && on;
            }

            void Stuck(Dictionary<string, object> spec)
            {
                foreach (var kind in Gv.Strings(spec, "markers").DefaultIfEmpty("spawn"))
                    foreach (var m in markers.TryGetValue(kind, out var l) ? l : new List<Transform>())
                        foreach (var body in Fits())
                        {
                            var size = Size(Body(body));
                            var centre = (Vector2)m.position + Vector2.up * (size.y / 2f + 0.02f);
                            if (Overlaps(Body(body), centre))
                                Add("stuck", Finding.Fail, $"{m.name}: a {body} placed there is inside solid geometry", m.name);
                        }
            }

            void Doors(Dictionary<string, object> spec)
            {
                float depth = (float)Gv.Number(spec, "depth", 1.0);
                string kind = spec.TryGetValue("markers", out var k) ? k as string ?? "door" : "door";
                foreach (var door in markers.TryGetValue(kind, out var l) ? l : new List<Transform>())
                {
                    Vector2 dir = ((Vector2)door.right).normalized;
                    foreach (var body in Fits())
                    {
                        var b = Body(body);
                        var size = Size(b);
                        Vector2 from = (Vector2)door.position - dir * depth, to = (Vector2)door.position + dir * depth;
                        if (Overlaps(b, from))
                        {
                            Add("door_clearance", Finding.Warn, $"{door.name}: a {body} can't even stand {depth:0.##} before it", door.name);
                            continue;
                        }
                        var hit = Physics2D.CapsuleCast(from, size, CapsuleDirection2D.Vertical, 0f, dir, depth * 2f, mask);
                        if (hit.collider != null)
                            Add("door_clearance", Finding.Fail, $"{door.name}: a {body} (radius {b.x:0.##}, height {size.y:0.##}) stops {hit.distance:0.##} into a {depth * 2f:0.##} pass", door.name);
                    }
                }
            }

            // ------------------------------------------------------------------ topdown: a grid walked by the body

            void ReachGrid(Dictionary<string, object> spec, List<Rect> rects)
            {
                string fromKind = spec.TryGetValue("from", out var f) ? f as string ?? "spawn" : "spawn";
                var froms = markers.TryGetValue(fromKind, out var fl) ? fl : new List<Transform>();
                if (froms.Count == 0) { Add("reach", Finding.Warn, $"no '{fromKind}' markers to start from"); return; }
                float radius = Body(Fits()[0]).x;
                var area = rects.Count > 0 ? rects.Aggregate((x, y) => Rect.MinMaxRect(Mathf.Min(x.xMin, y.xMin), Mathf.Min(x.yMin, y.yMin), Mathf.Max(x.xMax, y.xMax), Mathf.Max(x.yMax, y.yMax)))
                    : new Rect(froms[0].position, Vector2.zero);
                float grow = radius * 4f + 2f;
                area = Rect.MinMaxRect(area.xMin - grow, area.yMin - grow, area.xMax + grow, area.yMax + grow);
                float cell = Mathf.Max(radius / 2f, Mathf.Max(area.width, area.height) / 400f);
                int nx = Mathf.CeilToInt(area.width / cell), ny = Mathf.CeilToInt(area.height / cell);
                Vector2 Centre(int i, int j) => new Vector2(area.xMin + (i + 0.5f) * cell, area.yMin + (j + 0.5f) * cell);
                var free = new bool[nx, ny];
                for (int i = 0; i < nx; i++)
                    for (int j = 0; j < ny; j++)
                        free[i, j] = !Physics2D.OverlapCircleAll(Centre(i, j), radius * 0.98f, mask).Any(Solid);
                (int, int) Nearest(Vector2 p)
                {
                    var best = (-1, -1);
                    float bd = float.MaxValue;
                    for (int i = 0; i < nx; i++)
                        for (int j = 0; j < ny; j++)
                            if (free[i, j]) { float d = (Centre(i, j) - p).sqrMagnitude; if (d < bd) { bd = d; best = (i, j); } }
                    return best;
                }
                var start = Nearest(froms[0].position);
                var seen = new bool[nx, ny];
                if (start.Item1 >= 0)
                {
                    var queue = new Queue<(int, int)>();
                    queue.Enqueue(start);
                    seen[start.Item1, start.Item2] = true;
                    while (queue.Count > 0)
                    {
                        var (i, j) = queue.Dequeue();
                        for (int di = -1; di <= 1; di++)
                            for (int dj = -1; dj <= 1; dj++)
                            {
                                int a = i + di, b = j + dj;
                                if ((di == 0 && dj == 0) || a < 0 || b < 0 || a >= nx || b >= ny || seen[a, b] || !free[a, b]) continue;
                                if (di != 0 && dj != 0 && (!free[i + di, j] || !free[i, j + dj])) continue;
                                seen[a, b] = true;
                                queue.Enqueue((a, b));
                            }
                    }
                }
                r.Lines.Add($"{file}: a {nx}x{ny} grid of {cell:0.###}-unit cells walked by a {radius:0.##}-radius body");
                foreach (var kind in Gv.Strings(spec, "to").DefaultIfEmpty("goal"))
                    foreach (var goal in markers.TryGetValue(kind, out var gl) ? gl : new List<Transform>())
                    {
                        float bd = float.MaxValue;
                        for (int i = 0; i < nx; i++)
                            for (int j = 0; j < ny; j++)
                                if (seen[i, j]) bd = Mathf.Min(bd, (Centre(i, j) - (Vector2)goal.position).magnitude);
                        if (bd > radius * 2f + cell)
                            Add("reach", Finding.Fail, $"{goal.name} can't be reached from {froms[0].name}: the nearest a {radius:0.##}-radius body gets is {(bd == float.MaxValue ? "nowhere" : bd.ToString("0.##"))} away", goal.name);
                    }
            }

            // ------------------------------------------------------------------ platformer: chains of jumps

            public static List<Vector3> Platforms(List<Rect> rects)
            {
                // A platform: the top of a solid rect that no other rect sits on; touching tops at one height join.
                var tops = new List<Vector3>();  // (y, x0, x1)
                foreach (var a in rects)
                {
                    bool covered = rects.Any(o => o != a && Mathf.Abs(o.yMin - a.yMax) < Tol && o.xMin <= a.xMin + Tol && o.xMax >= a.xMax - Tol);
                    if (!covered) tops.Add(new Vector3(a.yMax, a.xMin, a.xMax));
                }
                // Tops at one height (to Tol) together, left to right; only ones that touch join (a step at 1.75 and a
                // ledge at 1.8 far to the right are two platforms).
                tops = tops.OrderByDescending(t => Mathf.Round(t.x / Tol)).ThenBy(t => t.y).ToList();
                var merged = new List<Vector3>();
                foreach (var t in tops)
                {
                    if (merged.Count > 0)
                    {
                        var last = merged[merged.Count - 1];
                        if (Mathf.Round(last.x / Tol) == Mathf.Round(t.x / Tol) && t.y >= last.y - Tol && t.y <= last.z + Tol) { last.z = Mathf.Max(last.z, t.z); merged[merged.Count - 1] = last; continue; }
                    }
                    merged.Add(t);
                }
                return merged;
            }

            static int Under(List<Vector3> plats, Vector2 at, float reach)
            {
                int best = -1;
                float bestDy = float.MaxValue;
                for (int i = 0; i < plats.Count; i++)
                {
                    var p = plats[i];
                    float dy = at.y - p.x;  // y up: how far the point is above the top
                    if (at.x >= p.y - Tol && at.x <= p.z + Tol && dy >= -Tol * 2f && dy <= reach && dy < bestDy) { best = i; bestDy = dy; }
                }
                return best;
            }

            public static float JumpExcess(Vector3 a, Vector3 b, Dictionary<string, object> jump)
            {
                float gap = Mathf.Max(0f, Mathf.Max(b.y - a.z, a.y - b.z));
                float rise = b.x - a.x;
                float height = (float)Gv.Number(jump, "height", 2.0), distance = (float)Gv.Number(jump, "distance", 4.0);
                float allowed = distance;
                if (rise < 0f) allowed += Mathf.Min(-rise / Mathf.Max(height, 0.01f), 2f) * distance * (float)Gv.Number(jump, "fall_bonus", 0.5);
                // Landing higher up happens on the way down: the arc (a parabola, its top `height` at half `distance`)
                // is still `rise` up only until distance/2 x (1 + sqrt(1 - rise/height)) along.
                else if (rise > 0f && rise <= height) allowed = distance / 2f * (1f + Mathf.Sqrt(1f - rise / Mathf.Max(height, 0.01f)));
                return Mathf.Max(rise - height, gap - allowed);
            }

            /// <summary>Can a jump from platform p pass through `at` (a pickup in the air), for a body `bodyHeight` tall?
            /// Taking off anywhere on the platform, the feet get `height` up within distance/2 of its edge, then come down
            /// along the arc; past the arc's end a fall reaches lower points. How far it misses (&lt;= 0: it can).</summary>
            public static float AirExcess(Vector3 p, Vector2 at, Dictionary<string, object> jump, float bodyHeight)
            {
                float height = (float)Gv.Number(jump, "height", 2.0), distance = Mathf.Max((float)Gv.Number(jump, "distance", 4.0), 0.01f);
                float d = Mathf.Max(0f, Mathf.Max(p.y - at.x, at.x - p.z));
                float up = at.y - p.x - bodyHeight;  // y up: how high the feet must get for the body to touch it
                if (up <= 0f)
                {
                    float below = p.x - at.y;
                    float reach = distance + (below > 0f ? Mathf.Min(below / Mathf.Max(height, 0.01f), 2f) * distance * (float)Gv.Number(jump, "fall_bonus", 0.5) : 0f);
                    return d - reach;
                }
                float top = d <= distance / 2f ? height : d <= distance ? 4f * height * (d / distance) * (1f - d / distance) : float.NegativeInfinity;
                return up - top;
            }

            void ReachJumps(Dictionary<string, object> spec, Dictionary<string, object> jump, List<Rect> rects)
            {
                var plats = Platforms(rects);
                string fromKind = spec.TryGetValue("from", out var f) ? f as string ?? "spawn" : "spawn";
                var froms = markers.TryGetValue(fromKind, out var fl) ? fl : new List<Transform>();
                r.Lines.Add($"{file}: {plats.Count} platform(s)");
                if (froms.Count == 0 || plats.Count == 0) { Add("reach", Finding.Warn, $"nothing to check: {froms.Count} start markers, {plats.Count} platforms"); return; }
                float stand = Size(Body(Fits()[0])).y * 2f;
                int start = Under(plats, froms[0].position, stand);
                if (start < 0) { Add("reach", Finding.Fail, $"{froms[0].name} isn't above any platform", froms[0].name); return; }
                var seen = new HashSet<int> { start };
                var queue = new Queue<int>();
                queue.Enqueue(start);
                while (queue.Count > 0)
                {
                    int at = queue.Dequeue();
                    for (int j = 0; j < plats.Count; j++)
                        if (!seen.Contains(j) && JumpExcess(plats[at], plats[j], jump) <= 0f) { seen.Add(j); queue.Enqueue(j); }
                }
                foreach (var kind in Gv.Strings(spec, "to").DefaultIfEmpty("goal"))
                    foreach (var goal in markers.TryGetValue(kind, out var gl) ? gl : new List<Transform>())
                    {
                        int target = Under(plats, goal.position, stand);
                        if (target < 0)
                        {
                            // In the air (a coin over a gap): reachable if a jump from a reached platform passes through it.
                            Vector2 at = goal.position;
                            bool inside = rects.Any(rc => rc.Contains(at));
                            float miss = inside ? float.PositiveInfinity : seen.Min(i => AirExcess(plats[i], at, jump, stand / 2f));
                            if (miss > 0f)
                                Add("reach", Finding.Fail, float.IsPositiveInfinity(miss) ? $"{goal.name} isn't above any platform"
                                    : $"{goal.name} is in the air and no jump from a reachable platform passes through it (the closest misses by {miss:0.##})", goal.name);
                        }
                        else if (!seen.Contains(target))
                        {
                            float best = seen.Min(i => JumpExcess(plats[i], plats[target], jump));
                            Add("reach", Finding.Fail, $"{goal.name} can't be reached by jumping from {froms[0].name}: the closest jump to its platform (y {plats[target].x:0.##}) is {best:0.##} too far or too high", goal.name);
                        }
                    }
            }
        }
    }
}
#endif
