using System.Collections.Generic;
using System.Linq;
using UnityEditor.SceneManagement;
using UnityEngine;

namespace GameDevVerify
{
    /// <summary>
    /// gv-unity physics CONFIG: steps each scene's physics from a script (no play mode) and watches every
    /// Rigidbody and Rigidbody2D, then fires fast balls at the thin walls and floors (BoxCollider and BoxCollider2D).
    ///   physics_fell       a body dropped below kill_y: through the floor, or out of the world        FAIL
    ///   physics_explosion  a body faster than max_speed in the first moments: overlapping at spawn   FAIL
    ///   physics_jitter     a body still moving after settle seconds, never resting                    WARN
    ///   physics_tunnel     a ball at tunnel speed passes through a box collider                        FAIL
    /// Config (verify/physics.json):
    ///   {"scenes": [{"scene": "Assets/Scenes/Level1.unity", "seconds": 4, "settle": 2, "kill_y": -10,
    ///                "max_speed": 5, "ignore": ["Player"]}],
    /// max_speed is checked in the first 0.25 s only, when a body at rest can fall no faster than 2.5 m/s. Unity
    /// pushes overlapping bodies apart at up to 10 m/s (Physics.defaultMaxDepenetrationVelocity): keep it below that.
    ///    "tunnel": {"speed": 40, "fall_speed": 20, "radius": 0.05, "max": 20}}
    /// </summary>
    public static class PhysicsCheck
    {
        const float Step = 0.02f;

        public static Result Run(string[] args, Dictionary<string, object> config)
        {
            var r = new Result();
            var tunnel = Gv.Object(config, "tunnel");
            var before = Physics.simulationMode;
            Physics.simulationMode = SimulationMode.Script;
#if GV_PHYSICS2D
            var before2D = Physics2D.simulationMode;
            Physics2D.simulationMode = SimulationMode2D.Script;
#endif
            try
            {
                foreach (var spec in Gv.Objects(config, "scenes"))
                {
                    string path = spec.TryGetValue("scene", out var p) ? p as string : "";
                    if (string.IsNullOrEmpty(path) || !System.IO.File.Exists(System.IO.Path.Combine(Gv.Project, path)))
                    {
                        r.Findings.Add(new Finding("physics_scene", Finding.Fail, "", $"scene not found: {path}"));
                        continue;
                    }
                    EditorSceneManager.OpenScene(path, OpenSceneMode.Single);
                    int bodies = Watch(path, spec, r);
                    var probe = config.ContainsKey("tunnel") ? Tunnels(path, tunnel, r) : (0, 0);
#if GV_PHYSICS2D
                    EditorSceneManager.OpenScene(path, OpenSceneMode.Single);  // afresh: the 3D steps don't move 2D bodies, but the probes were added
                    bodies += Watch2D(path, spec, r);
                    if (config.ContainsKey("tunnel"))
                    {
                        var probe2D = Tunnels2D(path, tunnel, r);
                        probe = (probe.Item1 + probe2D.Item1, probe.Item2 + probe2D.Item2);
                    }
#endif
                    r.Count += bodies + probe.Item1;
                    r.Lines.Add($"{System.IO.Path.GetFileName(path),-24} {bodies} bod(ies) watched; tunnel probes: {probe.Item2} of {probe.Item1} collider(s) let a ball through" +
                        (config.ContainsKey("tunnel") ? $" ({Gv.Number(tunnel, "speed", 40)} m/s into walls, {Gv.Number(tunnel, "fall_speed", 20)} m/s into floors)" : ""));
                }
            }
            finally
            {
                Physics.simulationMode = before;
#if GV_PHYSICS2D
                Physics2D.simulationMode = before2D;
#endif
            }
            r.LookedAt = $"Looked at {r.Count} bod(ies) and collider(s).";
            return r;
        }

        static int Watch(string scene, Dictionary<string, object> spec, Result r)
        {
            var ignore = Gv.Strings(spec, "ignore");
            float seconds = (float)Gv.Number(spec, "seconds", 4), settle = (float)Gv.Number(spec, "settle", 2);
            float killY = (float)Gv.Number(spec, "kill_y", -10), maxSpeed = (float)Gv.Number(spec, "max_speed", 5);
            var bodies = Object.FindObjectsByType<Rigidbody>(FindObjectsInactive.Exclude)
                .Where(b => !b.isKinematic && !ignore.Contains(b.name)).OrderBy(b => LoadCheck.PathOf(b.gameObject)).ToList();
            var flagged = new HashSet<Rigidbody>();
            var startPos = bodies.ToDictionary(b => b, b => b.position);
            float fastest = 0f;
            string fastestName = "";
            var fallen = new HashSet<Rigidbody>();
            float t = 0f;
            while (t < seconds)
            {
                Physics.Simulate(Step);
                t += Step;
                foreach (var b in bodies)
                {
                    if (flagged.Contains(b)) continue;
                    string where = LoadCheck.PathOf(b.gameObject);
                    if (b.position.y < killY)
                    {
                        r.Findings.Add(new Finding("physics_fell", Finding.Fail, "level", $"{scene} {where} fell below {killY} at {t:0.00} s: through the floor, or out of the world").On(where));
                        flagged.Add(b);
                        fallen.Add(b);
                    }
                    if (t <= 0.25f && b.linearVelocity.magnitude > fastest)
                    {
                        fastest = b.linearVelocity.magnitude;
                        fastestName = where;
                    }
                    if (flagged.Contains(b)) continue;
                    // Overlapping bodies push apart: fast (above max_speed), or sideways more than falling allows.
                    Vector3 moved = b.position - startPos[b];
                    if (t <= 0.25f && b.linearVelocity.magnitude > maxSpeed)
                    {
                        r.Findings.Add(new Finding("physics_explosion", Finding.Fail, "level", $"{scene} {where} shot off at {b.linearVelocity.magnitude:0.0} m/s at {t:0.00} s (max {maxSpeed}): it starts inside another collider").On(where));
                        flagged.Add(b);
                    }
                    else if (Mathf.Abs(t - 0.24f) < Step / 2f && new Vector2(moved.x, moved.z).magnitude > 0.25f)
                    {
                        r.Findings.Add(new Finding("physics_explosion", Finding.Fail, "level", $"{scene} {where} was pushed {new Vector2(moved.x, moved.z).magnitude:0.00} m sideways in its first 0.25 s: it starts inside another collider").On(where));
                        flagged.Add(b);
                    }
                }
            }
            foreach (var b in bodies.Where(b => !flagged.Contains(b) && settle < seconds))
            {
                if (!b.IsSleeping() && (b.linearVelocity.magnitude > 0.05f || b.angularVelocity.magnitude > 0.2f))
                {
                    string where = LoadCheck.PathOf(b.gameObject);
                    r.Findings.Add(new Finding("physics_jitter", Finding.Warn, "level", $"{scene} {where} is still moving after {seconds:0.0} s ({b.linearVelocity.magnitude:0.00} m/s): it never comes to rest").On(where));
                }
            }
            r.Lines.Add($"    fastest in the first 0.25 s: {(fastestName == "" ? "-" : fastestName)} {fastest:0.0} m/s");
            return bodies.Count;
        }

        /// <summary>Fires a small ball at the thinnest face of each static box collider. (probed, passed through)</summary>
        static (int, int) Tunnels(string scene, Dictionary<string, object> cfg, Result r)
        {
            float speed = (float)Gv.Number(cfg, "speed", 40), fall = (float)Gv.Number(cfg, "fall_speed", 20);
            float radius = (float)Gv.Number(cfg, "radius", 0.05);
            int max = (int)Gv.Number(cfg, "max", 20);
            var boxes = Object.FindObjectsByType<BoxCollider>(FindObjectsInactive.Exclude)
                .Where(c => c.attachedRigidbody == null && !c.isTrigger).ToList();
            var moving = Object.FindObjectsByType<Rigidbody>(FindObjectsInactive.Exclude).Where(b => !b.isKinematic).ToList();
            foreach (var b in moving) b.isKinematic = true;  // only the ball moves
            var targets = boxes.Select(c =>
            {
                Vector3 size = Vector3.Scale(c.size, c.transform.lossyScale);
                size = new Vector3(Mathf.Abs(size.x), Mathf.Abs(size.y), Mathf.Abs(size.z));
                int axis = size.x <= size.y && size.x <= size.z ? 0 : (size.y <= size.z ? 1 : 2);
                return (c, size, axis, thin: size[axis]);
            }).OrderBy(x => x.thin).Take(max).ToList();
            int passed = 0;
            foreach (var (c, size, axis, thin) in targets)
            {
                Vector3 normal = axis == 0 ? c.transform.right : axis == 1 ? c.transform.up : c.transform.forward;
                bool floor = axis == 1;
                float v = floor ? fall : speed;
                Vector3 centre = c.transform.TransformPoint(c.center);
                // From above for floors, from the side for walls; started far enough that it gets up to speed.
                Vector3 dir = floor ? Vector3.down : -normal;
                // Two and a half steps away: a whole number of steps can land the ball exactly against the face.
                Vector3 start = centre - dir * (thin / 2f + radius + v * Step * 2.5f);
                var ball = new GameObject("gv_probe_ball");
                ball.transform.position = start;
                var sphere = ball.AddComponent<SphereCollider>();
                sphere.radius = radius;
                var rb = ball.AddComponent<Rigidbody>();
                rb.useGravity = false;
                rb.collisionDetectionMode = CollisionDetectionMode.Discrete;
                rb.linearVelocity = dir * v;
                for (int i = 0; i < 10; i++) Physics.Simulate(Step);
                float travelled = Vector3.Dot(ball.transform.position - centre, dir);
                Object.DestroyImmediate(ball);
                if (travelled > thin / 2f + radius)
                {
                    passed++;
                    string where = LoadCheck.PathOf(c.gameObject);
                    r.Findings.Add(new Finding("physics_tunnel", Finding.Fail, "level",
                        $"{scene} {where} is {thin:0.00} m thick: a ball at {v:0} m/s goes straight through (thicker collider, or continuous collision detection on fast bodies)").On(where));
                }
            }
            foreach (var b in moving) b.isKinematic = false;
            return (targets.Count, passed);
        }

#if GV_PHYSICS2D
        /// <summary>Watch, for 2D bodies (x right, y up; "sideways" is x).</summary>
        static int Watch2D(string scene, Dictionary<string, object> spec, Result r)
        {
            var ignore = Gv.Strings(spec, "ignore");
            float seconds = (float)Gv.Number(spec, "seconds", 4), settle = (float)Gv.Number(spec, "settle", 2);
            float killY = (float)Gv.Number(spec, "kill_y", -10), maxSpeed = (float)Gv.Number(spec, "max_speed", 5);
            var bodies = Object.FindObjectsByType<Rigidbody2D>(FindObjectsInactive.Exclude)
                .Where(b => b.bodyType == RigidbodyType2D.Dynamic && b.simulated && !ignore.Contains(b.name)).OrderBy(b => LoadCheck.PathOf(b.gameObject)).ToList();
            if (bodies.Count == 0) return 0;
            var flagged = new HashSet<Rigidbody2D>();
            var startPos = bodies.ToDictionary(b => b, b => b.position);
            float fastest = 0f, t = 0f;
            string fastestName = "";
            while (t < seconds)
            {
                Physics2D.Simulate(Step);
                t += Step;
                foreach (var b in bodies)
                {
                    if (flagged.Contains(b)) continue;
                    string where = LoadCheck.PathOf(b.gameObject);
                    float speed = b.linearVelocity.magnitude;
                    if (b.position.y < killY)
                    {
                        r.Findings.Add(new Finding("physics_fell", Finding.Fail, "level", $"{scene} {where} fell below {killY} at {t:0.00} s: through the floor, or out of the world").On(where));
                        flagged.Add(b);
                        continue;
                    }
                    if (t <= 0.25f && speed > fastest)
                    {
                        fastest = speed;
                        fastestName = where;
                    }
                    float sideways = Mathf.Abs(b.position.x - startPos[b].x);
                    if (t <= 0.25f && speed > maxSpeed)
                    {
                        r.Findings.Add(new Finding("physics_explosion", Finding.Fail, "level", $"{scene} {where} shot off at {speed:0.0} units/s at {t:0.00} s (max {maxSpeed}): it starts inside another collider").On(where));
                        flagged.Add(b);
                    }
                    else if (Mathf.Abs(t - 0.24f) < Step / 2f && (sideways > 0.25f || b.position.y - startPos[b].y > 0.1f))
                    {
                        // Unity's 2D physics pushes overlapping bodies apart by moving them, not by speed: a body at rest
                        // that went up, or sideways, by itself was inside another collider.
                        r.Findings.Add(new Finding("physics_explosion", Finding.Fail, "level", sideways > 0.25f
                            ? $"{scene} {where} was pushed {sideways:0.00} units sideways in its first 0.25 s: it starts inside another collider"
                            : $"{scene} {where} was pushed {b.position.y - startPos[b].y:0.00} units up in its first 0.25 s: it starts inside another collider").On(where));
                        flagged.Add(b);
                    }
                }
            }
            foreach (var b in bodies.Where(b => !flagged.Contains(b) && settle < seconds))
                if (b.IsAwake() && (b.linearVelocity.magnitude > 0.05f || Mathf.Abs(b.angularVelocity) > 10f))
                {
                    string where = LoadCheck.PathOf(b.gameObject);
                    r.Findings.Add(new Finding("physics_jitter", Finding.Warn, "level", $"{scene} {where} is still moving after {seconds:0.0} s ({b.linearVelocity.magnitude:0.00} units/s): it never comes to rest").On(where));
                }
            r.Lines.Add($"    2D: fastest in the first 0.25 s: {(fastestName == "" ? "-" : fastestName)} {fastest:0.0} units/s");
            return bodies.Count;
        }

        /// <summary>Tunnels, for 2D: a small ball at the thinnest side of each static BoxCollider2D.</summary>
        static (int, int) Tunnels2D(string scene, Dictionary<string, object> cfg, Result r)
        {
            float speed = (float)Gv.Number(cfg, "speed", 40), fall = (float)Gv.Number(cfg, "fall_speed", 20);
            float radius = (float)Gv.Number(cfg, "radius", 0.05);
            int max = (int)Gv.Number(cfg, "max", 20);
            var boxes = Object.FindObjectsByType<BoxCollider2D>(FindObjectsInactive.Exclude)
                .Where(c => (c.attachedRigidbody == null || c.attachedRigidbody.bodyType == RigidbodyType2D.Static) && !c.isTrigger).ToList();
            var moving = Object.FindObjectsByType<Rigidbody2D>(FindObjectsInactive.Exclude).Where(b => b.bodyType == RigidbodyType2D.Dynamic).ToList();
            foreach (var b in moving) b.simulated = false;  // only the ball moves
            var targets = boxes.Select(c =>
            {
                Vector2 size = Vector2.Scale(c.size, c.transform.lossyScale);
                size = new Vector2(Mathf.Abs(size.x), Mathf.Abs(size.y));
                bool floor = size.y <= size.x;
                return (c, floor, thin: floor ? size.y : size.x);
            }).OrderBy(x => x.thin).Take(max).ToList();
            int passed = 0;
            foreach (var (c, floor, thin) in targets)
            {
                float v = floor ? fall : speed;
                Vector2 centre = c.transform.TransformPoint(c.offset);
                Vector2 dir = floor ? Vector2.down : (Vector2)(-c.transform.right);
                Vector2 start = centre - dir * (thin / 2f + radius + v * Step * 2.5f);
                var ball = new GameObject("gv_probe_ball");
                ball.transform.position = start;
                ball.AddComponent<CircleCollider2D>().radius = radius;
                var rb = ball.AddComponent<Rigidbody2D>();
                rb.gravityScale = 0f;
                rb.collisionDetectionMode = CollisionDetectionMode2D.Discrete;
                rb.linearVelocity = dir * v;
                for (int i = 0; i < 10; i++) Physics2D.Simulate(Step);
                float travelled = Vector2.Dot((Vector2)ball.transform.position - centre, dir);
                Object.DestroyImmediate(ball);
                if (travelled > thin / 2f + radius)
                {
                    passed++;
                    string where = LoadCheck.PathOf(c.gameObject);
                    r.Findings.Add(new Finding("physics_tunnel", Finding.Fail, "level",
                        $"{scene} {where} is {thin:0.00} units thick: a ball at {v:0} units/s goes straight through (thicker collider, or continuous collision detection on fast bodies)").On(where));
                }
            }
            foreach (var b in moving) b.simulated = true;
            return (targets.Count, passed);
        }
#endif
    }
}
