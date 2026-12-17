using System.Collections.Generic;
using System.IO;
using System.Linq;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.Rendering;

namespace GameDevVerify
{
    /// <summary>
    /// gv-unity shots CONFIG [--accept NAME|all]: renders each shot to reports/gv/shots/new/NAME.png; gv-unity
    /// then compares them with their baselines (core/shots.py, the same comparison as Godot's shots check).
    /// Needs a GPU: gv-unity runs this one without -nographics.
    /// Config (verify/shots.json):
    ///   {"shots": [{"name": "menu", "scene": "Assets/Scenes/Menu.unity", "size": [640, 360],
    ///               "camera": "Main Camera" (optional; else the scene's main or first camera), "seed": 1,
    ///               "hide": ["HUD/Clock"] (objects switched off first), "ignore": [[x, y, w, h]]}],
    ///    "baselines": "verify/baselines", "pixel_tolerance": 0.1, "max_changed": 0.0005, "shift": 1}
    /// Screen Space Overlay canvases are drawn by the camera for the shot.
    /// </summary>
    public static class ShotsCheck
    {
        public static Result Run(string[] args, Dictionary<string, object> config)
        {
            var r = new Result { Partial = true };
            if (SystemInfo.graphicsDeviceType == GraphicsDeviceType.Null)
            {
                r.Error = "screenshots need a GPU: Unity was started with -nographics";
                return r;
            }
            string outDir = Path.Combine(Gv.Project, "reports", "gv", "shots", "new");
            Directory.CreateDirectory(outDir);
            foreach (var f in Directory.GetFiles(outDir, "*.png")) File.Delete(f);
            string only = Gv.Arg(args, "--only");
            foreach (var spec in Gv.Objects(config, "shots"))
            {
                string name = spec.TryGetValue("name", out var n) ? n as string : "shot";
                if (!string.IsNullOrEmpty(only) && only != name) continue;
                string scene = spec.TryGetValue("scene", out var s) ? s as string : "";
                if (!File.Exists(Path.Combine(Gv.Project, scene)))
                {
                    Gv.Print($"  {name}: can't open {scene}");
                    continue;
                }
                var size = spec.TryGetValue("size", out var sz) && sz is List<object> l && l.Count == 2
                    ? new Vector2Int(System.Convert.ToInt32(l[0]), System.Convert.ToInt32(l[1])) : new Vector2Int(640, 360);
                Random.InitState((int)Gv.Number(spec, "seed", 1));
                EditorSceneManager.OpenScene(scene, OpenSceneMode.Single);
                foreach (string path in Gv.Strings(spec, "hide"))
                {
                    var go = GameObject.Find(path);
                    if (go != null) go.SetActive(false);
                    else Gv.Print($"  {name}: nothing called {path} to hide");
                }
                string camName = spec.TryGetValue("camera", out var c) ? c as string : null;
                var cams = Object.FindObjectsByType<Camera>(FindObjectsInactive.Exclude, FindObjectsSortMode.InstanceID);
                var cam = camName != null ? cams.FirstOrDefault(x => x.name == camName || GameObject.Find(camName) == x.gameObject)
                    : cams.FirstOrDefault(x => x.CompareTag("MainCamera")) ?? cams.FirstOrDefault();
                bool temp = false;
                if (cam == null)
                {
                    if (camName != null)
                    {
                        Gv.Print($"  {name}: no camera called {camName} in {scene}");
                        continue;
                    }
                    // A UI-only scene: a plain camera behind the canvases.
                    cam = new GameObject("gv shot camera").AddComponent<Camera>();
                    cam.clearFlags = CameraClearFlags.SolidColor;
                    cam.backgroundColor = Color.black;
                    temp = true;
                }
                foreach (var canvas in Object.FindObjectsByType<Canvas>(FindObjectsInactive.Exclude, FindObjectsSortMode.InstanceID))
                    if (canvas.isRootCanvas && canvas.renderMode == RenderMode.ScreenSpaceOverlay)
                    {
                        canvas.renderMode = RenderMode.ScreenSpaceCamera;
                        canvas.worldCamera = cam;
                        canvas.planeDistance = cam.nearClipPlane + 0.1f;
                    }
                var rt = new RenderTexture(size.x, size.y, 24, RenderTextureFormat.ARGB32) { antiAliasing = 1 };
                var tex = new Texture2D(size.x, size.y, TextureFormat.RGBA32, false);
                try
                {
                    cam.targetTexture = rt;
                    cam.aspect = size.x / (float)size.y;
                    Canvas.ForceUpdateCanvases();
                    cam.Render();
                    var was = RenderTexture.active;
                    RenderTexture.active = rt;
                    tex.ReadPixels(new Rect(0, 0, size.x, size.y), 0, 0);
                    tex.Apply();
                    RenderTexture.active = was;
                    var pixels = tex.GetPixels32();
                    for (int i = 0; i < pixels.Length; i++) pixels[i].a = 255;
                    tex.SetPixels32(pixels);
                    File.WriteAllBytes(Path.Combine(outDir, name + ".png"), tex.EncodeToPNG());
                    r.Count++;
                    r.Lines.Add($"{name,-20} rendered {size.x}x{size.y} from {scene} ({cam.name})");
                }
                finally
                {
                    cam.targetTexture = null;
                    Object.DestroyImmediate(rt);
                    Object.DestroyImmediate(tex);
                    if (temp) Object.DestroyImmediate(cam.gameObject);
                }
            }
            return r;
        }
    }
}
