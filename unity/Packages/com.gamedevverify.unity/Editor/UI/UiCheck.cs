using System.Collections.Generic;
using System.Linq;
using TMPro;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.EventSystems;
using UnityEngine.UI;

namespace GameDevVerify
{
    [InitializeOnLoad]
    static class UiCheckRegistration
    {
        static UiCheckRegistration() => Gv.Register("ui", UiCheck.Run);
    }

    /// <summary>
    /// gv-unity ui CONFIG: lays out each uGUI screen at several screen sizes (under its CanvasScaler) and
    /// checks what a player would hit, as Godot's ui check does:
    ///   offscreen, text_cut, overlap, font_size, contrast, focus_start (scenes; a prefab without an EventSystem of its
    ///   own is opened by the game, which chooses the start), focus_unreachable, touch_small,
    ///   touch_crowded, and pseudo_text_cut / pseudo_overlap with every string 40% longer.
    /// Config (verify/ui.json):
    ///   {"screens": [{"scene": "Assets/Scenes/Menu.unity"}, {"prefab": "Assets/UI/Pause.prefab"}],
    ///    "sizes": [[1920, 1080], [1280, 800], [2560, 1080], [1280, 720]],
    ///    "min_font_px": 16, "min_contrast": 4.5, "overlap_share": 0.1, "pseudo_stretch": 1.4,
    ///    "gamepad": true, "touch": {"dpi": 400, "min_dp": 48, "gap_dp": 8}}
    /// </summary>
    public static class UiCheck
    {
        class Item
        {
            public GameObject Go;
            public Rect Px;      // on screen, in pixels, y down
            public string Path;
        }

        public static Result Run(string[] args, Dictionary<string, object> config)
        {
            var r = new Result();
            var seen = new HashSet<string>();
            void Add(string check, string level, string text, string key, string node)
            {
                if (seen.Add(key ?? text)) r.Findings.Add(new Finding(check, level, "ui", text).On(node));
            }
            var sizes = config.TryGetValue("sizes", out var sz) && sz is List<object> l
                ? l.OfType<List<object>>().Select(s => new Vector2((float)(double)s[0], (float)(double)s[1])).ToList()
                : new List<Vector2> { new Vector2(1920, 1080), new Vector2(1280, 800), new Vector2(2560, 1080), new Vector2(1280, 720) };
            foreach (var screen in Gv.Objects(config, "screens"))
            {
                string scene = screen.TryGetValue("scene", out var s1) ? s1 as string : null;
                string prefab = screen.TryGetValue("prefab", out var s2) ? s2 as string : null;
                string asset = scene ?? prefab ?? "";
                if (!System.IO.File.Exists(System.IO.Path.Combine(Gv.Project, asset)))
                {
                    r.Findings.Add(new Finding("setup", Finding.Fail, "", $"screen not found: {asset}"));
                    continue;
                }
                r.Count++;
                var smallest = sizes.OrderBy(v => v.x * v.y).First();
                for (int i = 0; i < sizes.Count; i++)
                    CheckScreen(scene, prefab, asset, sizes[i], config, i == 0, false, Add, r);
                CheckScreen(scene, prefab, asset, smallest, config, false, true, Add, r);
            }
            r.LookedAt = $"Looked at {r.Count} screen(s) at {sizes.Count} size(s), plus longer text at the smallest.";
            return r;
        }

        static void CheckScreen(string scene, string prefab, string asset, Vector2 size, Dictionary<string, object> config, bool focus, bool pseudo,
            System.Action<string, string, string, string, string> add, Result r)
        {
            if (scene != null) EditorSceneManager.OpenScene(scene, OpenSceneMode.Single);
            else
            {
                EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Single);
                PrefabUtility.InstantiatePrefab(AssetDatabase.LoadAssetAtPath<GameObject>(prefab));
            }
            string file = System.IO.Path.GetFileName(asset);
            string tag = $"{file} @ {(int)size.x}x{(int)size.y}{(pseudo ? " (longer text)" : "")}";
            int before = r.Findings.Count;
            var canvases = Object.FindObjectsByType<Canvas>(FindObjectsInactive.Exclude).Where(c => c.isRootCanvas && c.renderMode != RenderMode.WorldSpace).ToList();
            var items = new List<Item>();
            var images = new List<Item>();  // solid images, in drawing order
            var scales = new Dictionary<Canvas, float>();
            foreach (var canvas in canvases)
            {
                float s = ScaleFor(canvas, size);
                scales[canvas] = s;
                var scaler = canvas.GetComponent<CanvasScaler>();
                if (scaler != null) scaler.enabled = false;
                canvas.renderMode = RenderMode.WorldSpace;
                var rt = (RectTransform)canvas.transform;
                rt.localScale = Vector3.one;
                rt.position = Vector3.zero;
                rt.rotation = Quaternion.identity;
                rt.sizeDelta = size / s;
                if (pseudo) Stretch(canvas.gameObject, (float)Gv.Number(config, "pseudo_stretch", 1.4));
                for (int pass = 0; pass < 2; pass++)
                {
                    Canvas.ForceUpdateCanvases();
                    LayoutRebuilder.ForceRebuildLayoutImmediate(rt);
                }
                foreach (var go in Content(canvas.gameObject))
                    items.Add(new Item { Go = go, Px = ScreenRect((RectTransform)go.transform, rt, s), Path = LoadCheck.PathOf(go) });
                foreach (var gr in canvas.GetComponentsInChildren<Graphic>(false))
                    if ((gr is Image || gr is RawImage) && gr.enabled && gr.color.a > 0.5f)
                        images.Add(new Item { Go = gr.gameObject, Px = ScreenRect(gr.rectTransform, rt, s), Path = LoadCheck.PathOf(gr.gameObject) });
            }
            // Off-screen.
            foreach (var it in items)
            {
                if (it.Px.xMin < -1 || it.Px.yMin < -1 || it.Px.xMax > size.x + 1 || it.Px.yMax > size.y + 1)
                    add(pseudo ? "pseudo_offscreen" : "offscreen", Finding.Fail, $"{tag}: {it.Path} is partly off-screen (x {it.Px.xMin:0}..{it.Px.xMax:0}, y {it.Px.yMin:0}..{it.Px.yMax:0})", null, it.Path);
            }
            // Cut text.
            foreach (var it in items)
                if (Cut(it.Go))
                    add(pseudo ? "pseudo_text_cut" : "text_cut", Finding.Fail, $"{tag}: {it.Path} cuts its text off: \"{Short(TextOf(it.Go))}\"", null, it.Path);
            // Overlap: two pieces of content on top of each other, neither inside the other.
            float share = (float)Gv.Number(config, "overlap_share", 0.1);
            for (int i = 0; i < items.Count; i++)
                for (int j = i + 1; j < items.Count; j++)
                {
                    var a = items[i]; var b = items[j];
                    if (a.Go.transform.IsChildOf(b.Go.transform) || b.Go.transform.IsChildOf(a.Go.transform)) continue;
                    float w = Mathf.Min(a.Px.xMax, b.Px.xMax) - Mathf.Max(a.Px.xMin, b.Px.xMin);
                    float h = Mathf.Min(a.Px.yMax, b.Px.yMax) - Mathf.Max(a.Px.yMin, b.Px.yMin);
                    float smaller = Mathf.Min(a.Px.width * a.Px.height, b.Px.width * b.Px.height);
                    if (w > 0 && h > 0 && smaller > 0 && w * h > share * smaller)
                        add(pseudo ? "pseudo_overlap" : "overlap", Finding.Warn, $"{tag}: {a.Path} and {b.Path} overlap", null, b.Path);
                }
            if (!pseudo)
            {
                float minFont = (float)Gv.Number(config, "min_font_px", 16);
                float minContrast = (float)Gv.Number(config, "min_contrast", 4.5);
                foreach (var it in items)
                {
                    var canvas = it.Go.GetComponentInParent<Canvas>().rootCanvas;
                    float px = FontSize(it.Go) * scales[canvas];
                    if (px > 0 && px < minFont)
                        add("font_size", Finding.Fail, $"{file}: {it.Path}'s text is {px:0} px tall at {(int)size.x}x{(int)size.y} (minimum {minFont:0} px)", $"font:{asset}:{it.Path}", it.Path);
                    var fg = TextColor(it.Go);
                    var bg = Background(it, images);
                    if (fg.HasValue && bg.HasValue)
                    {
                        float c = Contrast(fg.Value, bg.Value);
                        if (c < minContrast)
                            add("contrast", Finding.Warn, $"{file}: {it.Path}'s text contrast is {c:0.0}:1 (minimum {minContrast:0.0}:1)", $"contrast:{asset}:{it.Path}", it.Path);
                    }
                }
                if (config.TryGetValue("touch", out var t) && t is Dictionary<string, object> touch) Touch(items, touch, file, size, add);
            }
            if (focus && !(config.TryGetValue("gamepad", out var g) && g is bool gb && !gb)) Focus(file, asset, prefab != null, add);
            r.Lines.Add($"{tag,-42} {items.Count,3} controls, {r.Findings.Count - before} finding(s)");
        }

        /// <summary>The CanvasScaler's scale factor at this screen size.</summary>
        public static float ScaleFor(Canvas canvas, Vector2 screen)
        {
            var scaler = canvas.GetComponent<CanvasScaler>();
            if (scaler == null) return 1f;
            switch (scaler.uiScaleMode)
            {
                case CanvasScaler.ScaleMode.ConstantPixelSize:
                    return scaler.scaleFactor;
                case CanvasScaler.ScaleMode.ScaleWithScreenSize:
                    var refRes = scaler.referenceResolution;
                    switch (scaler.screenMatchMode)
                    {
                        case CanvasScaler.ScreenMatchMode.Expand: return Mathf.Min(screen.x / refRes.x, screen.y / refRes.y);
                        case CanvasScaler.ScreenMatchMode.Shrink: return Mathf.Max(screen.x / refRes.x, screen.y / refRes.y);
                        default:
                            float lw = Mathf.Log(screen.x / refRes.x, 2), lh = Mathf.Log(screen.y / refRes.y, 2);
                            return Mathf.Pow(2, Mathf.Lerp(lw, lh, scaler.matchWidthOrHeight));
                    }
                default:
                    return 1f;
            }
        }

        /// <summary>What a player reads or presses: selectables, and text that isn't part of one.</summary>
        static IEnumerable<GameObject> Content(GameObject root) =>
            root.GetComponentsInChildren<RectTransform>(false)
                .Select(t => t.gameObject)
                .Where(go => go.GetComponent<Selectable>() != null || (TextOf(go) != null && go.GetComponentInParent<Selectable>() == null));

        static Rect ScreenRect(RectTransform t, RectTransform canvas, float s)
        {
            var corners = new Vector3[4];
            t.GetWorldCorners(corners);
            Vector2 min = canvas.InverseTransformPoint(corners[0]), max = canvas.InverseTransformPoint(corners[2]);
            var c = canvas.rect;
            // y down, from the top-left of the screen.
            return Rect.MinMaxRect((min.x - c.xMin) * s, (c.yMax - max.y) * s, (max.x - c.xMin) * s, (c.yMax - min.y) * s);
        }

        static string TextOf(GameObject go)
        {
            var t = go.GetComponent<Text>();
            if (t != null && t.enabled) return t.text;
            var tmp = go.GetComponent<TMP_Text>();
            if (tmp != null && tmp.enabled) return tmp.text;
            return null;
        }

        static bool Cut(GameObject go)
        {
            var t = go.GetComponent<Text>();
            if (t != null && t.enabled && !t.resizeTextForBestFit)
            {
                var rect = t.rectTransform.rect;
                bool wrapCut = t.horizontalOverflow == HorizontalWrapMode.Wrap && t.verticalOverflow == VerticalWrapMode.Truncate && t.preferredHeight > rect.height + 0.5f;
                bool lineCut = t.horizontalOverflow == HorizontalWrapMode.Wrap && t.preferredWidth > rect.width + 0.5f && !t.text.Contains(" ") && t.text.Length > 1;
                return wrapCut || lineCut;
            }
            var tmp = go.GetComponent<TMP_Text>();
            if (tmp != null && tmp.enabled && tmp.font != null && tmp.overflowMode != TextOverflowModes.Overflow)
            {
                tmp.ForceMeshUpdate();
                return tmp.isTextOverflowing;
            }
            return false;
        }

        static float FontSize(GameObject go)
        {
            var t = go.GetComponent<Text>();
            if (t != null && t.enabled) return t.resizeTextForBestFit ? t.resizeTextMinSize : t.fontSize;
            var tmp = go.GetComponent<TMP_Text>();
            if (tmp != null && tmp.enabled) return tmp.enableAutoSizing ? tmp.fontSizeMin : tmp.fontSize;
            return 0f;
        }

        static Color? TextColor(GameObject go)
        {
            var t = go.GetComponent<Text>();
            if (t != null && t.enabled) return t.color;
            var tmp = go.GetComponent<TMP_Text>();
            if (tmp != null && tmp.enabled) return tmp.color;
            return null;
        }

        /// <summary>The solid image drawn last before the text that covers its centre (often a parent, or a
        /// panel beside it in the hierarchy).</summary>
        static Color? Background(Item it, List<Item> images)
        {
            var self = it.Go.GetComponent<Image>() as Graphic ?? it.Go.GetComponent<RawImage>();
            if (self != null && self.enabled && self.color.a > 0.5f) return self.color;
            var textTransform = it.Go.transform;
            Color? found = null;
            foreach (var img in images)
            {
                if (img.Go == it.Go) continue;
                // Drawing order is hierarchy order: anything after the text is in front of it.
                if (!textTransform.IsChildOf(img.Go.transform) && string.CompareOrdinal(Order(img.Go.transform), Order(textTransform)) > 0) continue;
                if (img.Px.Contains(it.Px.center)) found = img.Go.GetComponent<Graphic>().color;
            }
            return found;
        }

        static string Order(Transform t)
        {
            var parts = new List<string>();
            for (; t != null; t = t.parent) parts.Insert(0, t.GetSiblingIndex().ToString("D5"));
            return string.Join("/", parts);
        }

        public static float Contrast(Color a, Color b)
        {
            float la = Lum(a), lb = Lum(b);
            return (Mathf.Max(la, lb) + 0.05f) / (Mathf.Min(la, lb) + 0.05f);
        }

        static float Lum(Color c)
        {
            float Ch(float v) => v <= 0.03928f ? v / 12.92f : Mathf.Pow((v + 0.055f) / 1.055f, 2.4f);
            return 0.2126f * Ch(c.r) + 0.7152f * Ch(c.g) + 0.0722f * Ch(c.b);
        }

        static void Stretch(GameObject root, float ratio)
        {
            foreach (var t in root.GetComponentsInChildren<Text>(true))
                t.text = "[" + t.text + " " + new string('~', Mathf.Max(1, Mathf.RoundToInt(t.text.Length * (ratio - 1f)))) + "]";
            foreach (var t in root.GetComponentsInChildren<TMP_Text>(true))
                t.text = "[" + t.text + " " + new string('~', Mathf.Max(1, Mathf.RoundToInt(t.text.Length * (ratio - 1f)))) + "]";
        }

        static string Short(string s) => s == null ? "" : (s.Length > 60 ? s.Substring(0, 60) + "..." : s);

        /// <summary>Gamepad and keyboard: something selected at the start, and every control reachable from it.</summary>
        static void Focus(string file, string asset, bool prefab, System.Action<string, string, string, string, string> add)
        {
            var selectables = Object.FindObjectsByType<Selectable>(FindObjectsInactive.Exclude).Where(s => s.interactable && s.navigation.mode != Navigation.Mode.None).ToList();
            if (selectables.Count == 0) return;
            var es = Object.FindAnyObjectByType<EventSystem>();
            GameObject first = es != null ? es.firstSelectedGameObject : null;
            if (first == null && prefab && es == null)
                // A menu kept as a prefab has no EventSystem of its own: the scene's one, and the menu's own script
                // when it opens, choose the start. Reachability is still checked, from the top control.
                first = selectables.OrderBy(s => -s.transform.position.y).ThenBy(s => s.transform.position.x).First().gameObject;
            if (first == null)
            {
                add("focus_start", Finding.Warn, $"{file}: nothing is selected when the screen opens, so a gamepad can't start (set the EventSystem's First Selected, or call Select() on open)", $"start:{asset}", "");
                first = selectables.OrderBy(s => -s.transform.position.y).ThenBy(s => s.transform.position.x).First().gameObject;
            }
            var start = first.GetComponent<Selectable>();
            if (start == null) return;
            var reached = new HashSet<Selectable> { start };
            var todo = new Queue<Selectable>();
            todo.Enqueue(start);
            while (todo.Count > 0)
            {
                var s = todo.Dequeue();
                foreach (var next in new[] { s.FindSelectableOnUp(), s.FindSelectableOnDown(), s.FindSelectableOnLeft(), s.FindSelectableOnRight() })
                    if (next != null && reached.Add(next)) todo.Enqueue(next);
            }
            foreach (var s in selectables.Where(s => !reached.Contains(s)))
            {
                string path = LoadCheck.PathOf(s.gameObject);
                add("focus_unreachable", Finding.Fail, $"{file}: {path} can't be reached with a gamepad or arrow keys from {LoadCheck.PathOf(start.gameObject)}", $"reach:{asset}:{path}", path);
            }
        }

        static void Touch(List<Item> items, Dictionary<string, object> touch, string file, Vector2 size, System.Action<string, string, string, string, string> add)
        {
            float dpi = (float)Gv.Number(touch, "dpi", 400), pxPerDp = dpi / 160f;
            float minDp = (float)Gv.Number(touch, "min_dp", 48), gapDp = (float)Gv.Number(touch, "gap_dp", 8);
            var targets = items.Where(i => i.Go.GetComponent<Selectable>() != null).ToList();
            foreach (var t in targets)
                if (t.Px.width < minDp * pxPerDp - 0.5f || t.Px.height < minDp * pxPerDp - 0.5f)
                    add("touch_small", Finding.Fail, $"{file}: {t.Path} is {t.Px.width:0}x{t.Px.height:0} px on a {(int)size.x}x{(int)size.y} screen at {dpi:0} dpi; a finger needs {minDp:0} dp = {minDp * pxPerDp:0} px", $"touch:{file}:{t.Path}", t.Path);
            for (int i = 0; i < targets.Count; i++)
                for (int j = i + 1; j < targets.Count; j++)
                {
                    var a = targets[i].Px; var b = targets[j].Px;
                    float dx = Mathf.Max(0, Mathf.Max(a.xMin - b.xMax, b.xMin - a.xMax)), dy = Mathf.Max(0, Mathf.Max(a.yMin - b.yMax, b.yMin - a.yMax));
                    float gap = Mathf.Sqrt(dx * dx + dy * dy);
                    if (gap < gapDp * pxPerDp)
                        add("touch_crowded", Finding.Warn, $"{file}: {targets[i].Path} and {targets[j].Path} are {gap:0} px apart ({gap / pxPerDp:0} dp: fingers hit the wrong one under {gapDp:0} dp)", $"crowd:{file}:{targets[i].Path}:{targets[j].Path}", targets[j].Path);
                }
        }
    }
}
