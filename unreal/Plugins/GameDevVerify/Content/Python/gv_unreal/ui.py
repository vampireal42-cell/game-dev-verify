"""ui CONFIG: lays out each UMG widget at several screen sizes and checks what a player would hit, as the Godot
and Unity ui checks do: offscreen, text_cut, overlap, font_size, contrast, focus_start, focus_unreachable,
touch_small, and pseudo_text_cut with every string longer by "pseudo_stretch".
Each widget is created in a play session (no window) so Slate measures its text and controls with the real
fonts; the layout at each size is then worked out here from those sizes and the panels' slots, under the
project's DPI scale rule (Project Settings > User Interface). Canvas panels, vertical and horizontal boxes,
overlays, size boxes, buttons and borders are laid out as Unreal does; other panels give each child the whole
panel.
Config (verify/ui.json):
  {"widgets": ["/Game/UI/WBP_Menu"], "sizes": [[1920, 1080], [1280, 800], [2560, 1080], [1280, 720]],
   "min_font_px": 16, "min_contrast": 4.5, "overlap_share": 0.1, "pseudo_stretch": 1.4,
   "gamepad": true, "touch": {"dpi": 400, "min_dp": 48}, "map": "/Game/Maps/L_Empty" (where it's created)}"""
import unreal

from gv_unreal import common

PT_TO_PX = 96.0 / 72.0  # Slate font sizes are points at 96 DPI


def prop(obj, *names, default=None):
    for n in names:
        try:
            return obj.get_editor_property(n)
        except Exception:  # noqa: BLE001
            continue
    return default


def children(w):
    try:
        return list(w.get_all_children())
    except Exception:  # noqa: BLE001
        pass
    try:
        c = w.get_content()
        return [c] if c else []
    except Exception:  # noqa: BLE001
        return []


def margin(m):
    if m is None:
        return (0, 0, 0, 0)
    return (prop(m, "left", default=0), prop(m, "top", default=0), prop(m, "right", default=0), prop(m, "bottom", default=0))


def enum_name(v):
    return getattr(v, "name", str(v)).upper()


def place(avail, size, halign, valign, pad):
    """A child of desired size in the area avail (x, y, w, h), with alignment and padding."""
    x, y, w, h = avail
    l, t, r, b = pad
    x, y, w, h = x + l, y + t, max(0, w - l - r), max(0, h - t - b)
    cw = w if "FILL" in halign else min(size[0], w)  # a child never gets more room than its parent has
    ch = h if "FILL" in valign else min(size[1], h)
    cx = x + (w - cw) / 2 if "CENTER" in halign else x + w - cw if "RIGHT" in halign else x
    cy = y + (h - ch) / 2 if "CENTER" in valign else y + h - ch if "BOTTOM" in valign else y
    return (cx, cy, cw, ch)


class Layout:
    def __init__(self, desired, stretch=1.0):
        self.desired, self.stretch = desired, stretch
        self.rects = {}

    def size(self, w):
        d = self.desired.get(w.get_name(), (0, 0))
        if isinstance(w, unreal.TextBlock):
            return (d[0] * self.stretch, d[1])
        return d

    def arrange(self, w, rect):
        self.rects[w.get_name()] = rect
        kids = children(w)
        if not kids:
            return
        x, y, W, H = rect
        if isinstance(w, unreal.CanvasPanel):
            for c in kids:
                s = c.get_editor_property("slot")
                layout = s.get_layout()
                a = layout.get_editor_property("anchors")
                amin, amax = a.get_editor_property("minimum"), a.get_editor_property("maximum")
                off = margin(layout.get_editor_property("offsets"))
                al = layout.get_editor_property("alignment")
                auto = s.get_auto_size()
                d = self.size(c)
                ax0, ay0, ax1, ay1 = x + amin.x * W, y + amin.y * H, x + amax.x * W, y + amax.y * H
                if amin.x == amax.x:
                    cw = d[0] if auto else off[2]
                    cx = ax0 + off[0] - al.x * cw
                else:
                    cx, cw = ax0 + off[0], (ax1 - off[2]) - (ax0 + off[0])
                if amin.y == amax.y:
                    ch = d[1] if auto else off[3]
                    cy = ay0 + off[1] - al.y * ch
                else:
                    cy, ch = ay0 + off[1], (ay1 - off[3]) - (ay0 + off[1])
                self.arrange(c, (cx, cy, cw, ch))
        elif isinstance(w, (unreal.VerticalBox, unreal.HorizontalBox)):
            vertical = isinstance(w, unreal.VerticalBox)
            infos, fixed, fills = [], 0.0, 0.0
            for c in kids:
                s = c.get_editor_property("slot")
                pad = margin(prop(s, "padding"))
                rule = prop(s, "size")
                fill = rule is not None and "FILL" in enum_name(prop(rule, "size_rule", default=""))
                value = prop(rule, "value", default=1.0) if rule is not None else 1.0
                d = self.size(c)
                main = (d[1] + pad[1] + pad[3]) if vertical else (d[0] + pad[0] + pad[2])
                infos.append((c, s, pad, fill, value, d, main))
                if fill:
                    fills += value
                else:
                    fixed += main
            left = max(0.0, (H if vertical else W) - fixed)
            pos = y if vertical else x
            for c, s, pad, fill, value, d, main in infos:
                length = left * value / fills if fill and fills else main
                area = (x, pos, W, length) if vertical else (pos, y, length, H)
                h = enum_name(prop(s, "horizontal_alignment", default="FILL"))
                v = enum_name(prop(s, "vertical_alignment", default="FILL"))
                self.arrange(c, place(area, d, h, v, pad))
                pos += length
        elif isinstance(w, unreal.SizeBox):
            c = kids[0]
            d = self.desired.get(w.get_name(), (0, 0))
            wo, ho = prop(w, "width_override", default=0), prop(w, "height_override", default=0)
            # overridden when the flag says so, or when Slate measured the box at exactly the override
            wo = wo if wo and (prop(w, "override_width_override", "b_override_width_override", default=False) or abs(d[0] - wo) < 0.5) else None
            ho = ho if ho and (prop(w, "override_height_override", "b_override_height_override", default=False) or abs(d[1] - ho) < 0.5) else None
            s = c.get_editor_property("slot")
            pad = margin(prop(s, "padding"))
            area = (x, y, wo if wo else W, ho if ho else H)
            h = enum_name(prop(s, "horizontal_alignment", default="FILL"))
            v = enum_name(prop(s, "vertical_alignment", default="FILL"))
            self.arrange(c, place(area, self.size(c), h, v, pad))
        elif isinstance(w, (unreal.Button, unreal.Border, unreal.Overlay, unreal.ScaleBox)):
            for c in kids:
                s = c.get_editor_property("slot")
                pad = margin(prop(s, "padding"))
                h = enum_name(prop(s, "horizontal_alignment", default="CENTER" if isinstance(w, unreal.Button) else "FILL"))
                v = enum_name(prop(s, "vertical_alignment", default="CENTER" if isinstance(w, unreal.Button) else "FILL"))
                self.arrange(c, place(rect, self.size(c), h, v, pad))
        else:
            for c in kids:
                self.arrange(c, rect)


def scale_for(size):
    """The project's DPI scale at this screen size (its rule and curve; Unreal's default is the shortest side / 1080)."""
    s = unreal.load_object(None, "/Script/Engine.Default__UserInterfaceSettings")
    rule = enum_name(prop(s, "ui_scale_rule", default="SHORTEST_SIDE")) if s else "SHORTEST_SIDE"
    w, h = size
    x = {"SHORTEST_SIDE": min(w, h), "LONGEST_SIDE": max(w, h), "HORIZONTAL": w, "VERTICAL": h}.get(rule.replace("DPI_SCALE_RULE_", ""), min(w, h))
    try:
        keys = [(k.get_editor_property("time"), k.get_editor_property("value"))
                for k in prop(s, "ui_scale_curve").get_editor_property("editor_curve_data").get_editor_property("keys")]
    except Exception:  # noqa: BLE001
        keys = []
    if not keys:  # Unreal's default curve
        keys = [(480, 0.444), (720, 0.666), (1080, 1.0), (8640, 8.0)]
    keys.sort()
    if x <= keys[0][0]:
        return keys[0][1]
    for (t0, v0), (t1, v1) in zip(keys, keys[1:]):
        if x <= t1:
            return v0 + (v1 - v0) * (x - t0) / (t1 - t0)
    return keys[-1][1]


def luminance(c):
    def ch(v):
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
    # UMG colours are linear already
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def contrast(a, b):
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def encode(v):
    return v * 12.92 if v <= 0.0031308 else 1.055 * v ** (1 / 2.4) - 0.055


def decode(v):
    return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4


def contrast_range(text, layers):
    """(least, most) contrast of a text on what's drawn behind it: layers of (colour, opacity), the backmost first.
    Under see-through layers the game itself shows, anywhere from black to white. Slate blends as the screen does."""
    ends = []
    for scene in (0.0, 1.0):
        back = (scene,) * 3
        for colour, alpha in layers:
            alpha = min(1.0, max(0.0, alpha))
            back = tuple(decode(encode(max(0.0, min(1.0, c))) * alpha + encode(b) * (1 - alpha)) for c, b in zip(colour, back))
        ends.append((luminance(back), contrast(text, back)))
    (dark, a), (light, b) = ends
    least = 1.0 if dark <= luminance(text) <= light else min(a, b)
    return least, max(a, b)


def alpha_of(lc):
    try:
        return float(lc.a)
    except Exception:  # noqa: BLE001
        return 1.0


def rgb(lc):
    return (lc.r, lc.g, lc.b)


def text_color(t):
    sc = prop(t, "color_and_opacity")
    try:
        return rgb(sc.get_editor_property("specified_color"))
    except Exception:  # noqa: BLE001
        return (1, 1, 1)


def tint(brush):
    """A Slate brush's tint, as drawn (white when it can't be read)."""
    try:
        return rgb(brush.get_editor_property("tint_color").get_editor_property("specified_color"))
    except Exception:  # noqa: BLE001
        return (1, 1, 1)


def times(a, b):
    return tuple(x * y for x, y in zip(a, b))


def back_color(w):
    """What's drawn behind a widget's content: the colour times its brush's tint, as Slate draws it (a button's
    normal style, a border's background, an image's brush)."""
    if isinstance(w, unreal.Button):
        style = prop(w, "widget_style")
        return times(rgb(prop(w, "background_color")), tint(style.get_editor_property("normal")) if style is not None else (1, 1, 1))
    if isinstance(w, unreal.Image):
        return times(rgb(prop(w, "color_and_opacity")), tint(prop(w, "brush")))
    if isinstance(w, unreal.Border):
        return times(rgb(prop(w, "brush_color")), tint(prop(w, "background")))
    return None


def back_alpha(w):
    """How opaque that is: its own colour's alpha, its brush's, and the opacity of the widget and its panels."""
    def brush(b):
        try:
            if "NO_DRAW" in enum_name(b.get_editor_property("draw_as")):
                return 0.0
            return alpha_of(b.get_editor_property("tint_color").get_editor_property("specified_color"))
        except Exception:  # noqa: BLE001
            return 1.0
    if isinstance(w, unreal.Button):
        style = prop(w, "widget_style")
        alpha = alpha_of(prop(w, "background_color")) * (brush(style.get_editor_property("normal")) if style is not None else 1)
    elif isinstance(w, unreal.Image):
        alpha = alpha_of(prop(w, "color_and_opacity")) * brush(prop(w, "brush"))
    else:
        alpha = alpha_of(prop(w, "brush_color")) * brush(prop(w, "background"))
    while w is not None:
        alpha *= float(prop(w, "render_opacity", default=1.0))
        w = w.get_parent()
    return alpha


def shown(w):
    """On screen as the widget opens: it and every panel it's in are visible (a collapsed or hidden panel, such as
    a list opened by a button, holds controls that aren't there yet)."""
    while w is not None:
        if not w.is_visible() or enum_name(prop(w, "visibility", default="")) in ("COLLAPSED", "HIDDEN"):
            return False
        w = w.get_parent()
    return True


def inside(r, p):
    return r[0] <= p[0] <= r[0] + r[2] and r[1] <= p[1] <= r[1] + r[3]


def check_widget(path, inst, cfg, found, lines):
    name = path.rsplit("/", 1)[-1]
    root = None
    bp = unreal.load_asset(path)
    names = [i.get_editor_property("widget").get_name() for i in unreal.get_editor_subsystem(unreal.WidgetBlueprintEditorSubsystem).get_widgets(bp).get_editor_property("widgets")]
    for n in names:
        try:
            v = inst.get_editor_property(n)
        except Exception:  # noqa: BLE001
            v = None
        if v is not None:
            root = v
            while root.get_parent() is not None:
                root = root.get_parent()
            break
    if root is None:
        found.append(common.finding("ui_unreadable", "warn", "", "%s: no widget in it is a variable, so its tree can't be read (tick Is Variable on any one)" % name))
        return 0
    order, stack = [], [root]
    while stack:
        w = stack.pop(0)
        order.append(w)
        stack = children(w) + stack
    desired = {w.get_name(): (w.get_desired_size().x, w.get_desired_size().y) for w in order}
    texts = [w for w in order if isinstance(w, unreal.TextBlock) and shown(w)]
    controls = [w for w in order if isinstance(w, (unreal.Button, unreal.CheckBox, unreal.Slider, unreal.ComboBoxString, unreal.EditableTextBox)) and shown(w)]
    owner = {}
    for c in controls:
        stack = children(c)
        while stack:
            k = stack.pop()
            owner[k.get_name()] = c
            stack += children(k)
    seen = set()

    def add(check, level, fixer, text, node):
        key = (check, node)
        if key in seen:
            return
        seen.add(key)
        found.append(common.finding(check, level, fixer, "%s: %s" % (name, text), "%s/%s" % (name, node)))

    min_font, min_con = cfg.get("min_font_px", 16), cfg.get("min_contrast", 4.5)
    for size in cfg.get("sizes", [[1920, 1080], [1280, 800], [2560, 1080], [1280, 720]]):
        s = scale_for(size)
        screen = (0, 0, size[0] / s, size[1] / s)
        lay = Layout(desired)
        lay.arrange(root, screen)
        R = lay.rects
        at = "at %dx%d" % tuple(size)
        for w in controls + [t for t in texts if t.get_name() not in owner]:
            r = R.get(w.get_name())
            if r and (r[0] < -1 or r[1] < -1 or r[0] + r[2] > screen[2] + 1 or r[1] + r[3] > screen[3] + 1):
                add("offscreen", "fail", "art", "%s is off the screen %s (it spans %d..%d x %d..%d px of %dx%d): anchor it to the side it sits on" % (
                    w.get_name(), at, r[0] * s, (r[0] + r[2]) * s, r[1] * s, (r[1] + r[3]) * s, size[0], size[1]), w.get_name())
        for t in texts:
            r, need = R.get(t.get_name()), desired[t.get_name()][0]
            if r and not prop(t, "auto_wrap_text", default=False) and need > r[2] + 1:
                add("text_cut", "fail", "art", "\"%s\" is cut off %s: it needs %d px, its box is %d px (let the box grow, wrap it, or shorten it)" % (
                    str(t.get_text()), at, need * s, r[2] * s), t.get_name())
            px = t.get_font_size() * PT_TO_PX * s if hasattr(t, "get_font_size") else prop(t, "font").get_editor_property("size") * PT_TO_PX * s
            if px < min_font:
                add("font_size", "fail", "art", "\"%s\" is %.0f px tall %s; the smallest readable is %d px (font size %d)" % (
                    str(t.get_text()), px, at, min_font, round(min_font / PT_TO_PX / s + 0.49)), t.get_name())
        for i, a in enumerate(controls):
            ra = R.get(a.get_name())
            for b in controls[i + 1:]:
                rb = R.get(b.get_name())
                if not ra or not rb:
                    continue
                ox = max(0, min(ra[0] + ra[2], rb[0] + rb[2]) - max(ra[0], rb[0]))
                oy = max(0, min(ra[1] + ra[3], rb[1] + rb[3]) - max(ra[1], rb[1]))
                small = min(ra[2] * ra[3], rb[2] * rb[3]) or 1
                if ox * oy / small > cfg.get("overlap_share", 0.1):
                    add("overlap", "fail", "art", "%s and %s overlap %s: a press can hit the wrong one" % (a.get_name(), b.get_name(), at), a.get_name() + "+" + b.get_name())
        stretch = cfg.get("pseudo_stretch", 1.4)
        if stretch and stretch != 1:
            pl = Layout(desired, stretch)
            pl.arrange(root, screen)
            for t in texts:
                r = pl.rects.get(t.get_name())
                if r and not prop(t, "auto_wrap_text", default=False) and desired[t.get_name()][0] * stretch > r[2] + 1 and desired[t.get_name()][0] <= R[t.get_name()][2] + 1:
                    add("pseudo_text_cut", "warn", "art", "\"%s\" fits in English but not %d%% longer, as German or French often are (%s)" % (
                        str(t.get_text()), round((stretch - 1) * 100), at), t.get_name())
        touch = cfg.get("touch")
        if touch:
            min_px = touch.get("min_dp", 48) * touch.get("dpi", 400) / 160.0 * min(size) / max(min(size), 1)
            for c in controls:
                r = R.get(c.get_name())
                if r and min(r[2], r[3]) * s * touch.get("dpi", 400) / 160.0 / (touch.get("dpi", 400) / 160.0) < touch.get("min_dp", 48) * size[0] / 1920.0:
                    add("touch_small", "warn", "art", "%s is %dx%d px %s: too small to tap" % (c.get_name(), r[2] * s, r[3] * s, at), c.get_name())
        if size == cfg.get("sizes", [[1920, 1080]])[0]:
            for t in texts:
                r = R.get(t.get_name())
                if not r:
                    continue
                centre = (r[0] + r[2] / 2, r[1] + r[3] / 2)
                back, layers = None, []
                for w in order:
                    if w is t:
                        break
                    col = back_color(w)
                    if col is not None and R.get(w.get_name()) and inside(R[w.get_name()], centre):
                        alpha = back_alpha(w)
                        if alpha > 0:
                            back = w
                            layers.append((col, alpha))
                if back:
                    least, ratio = contrast_range(text_color(t), layers)
                    if ratio >= min_con > least:
                        add("contrast", "note", "art", "\"%s\" is on %s, which the game shows through: its contrast can fall to %.1f:1 over some scenes" % (
                            str(t.get_text()), back.get_name(), least), t.get_name())
                    if ratio < min_con:
                        add("contrast", "fail", "art", "\"%s\" on %s has contrast %.1f:1; text needs %.1f:1 to be read" % (
                            str(t.get_text()), back.get_name(), ratio, min_con), t.get_name())
    if cfg.get("gamepad", True) and controls:
        focusable = [c for c in controls if prop(c, "is_focusable", default=True)]
        for c in controls:
            if c not in focusable:
                add("focus_unreachable", "fail", "code", "%s can't take focus (Is Focusable is off): a gamepad or keyboard can't reach it" % c.get_name(), c.get_name())
        start = prop(unreal.get_default_object(bp.generated_class()), "desired_focus_widget")
        start_name = str(prop(start, "widget_name", default="")) if start is not None else ""
        if not start_name or start_name == "None":
            add("focus_start", "warn", "code", "nothing has focus when it opens (set Desired Focus Widget, or SetUserFocus when it's shown): a gamepad does nothing until the mouse is used", "")
    lines.append("%-24s %d widget(s): %d control(s), %d text(s); %s" % (name, len(order), len(controls), len(texts),
                                                                  ", ".join("%dx%d @%.2f" % (w, h, scale_for((w, h))) for w, h in cfg.get("sizes", [[1920, 1080]]))))
    return len(controls) + len(texts)


class UI:
    def __init__(self, argv):
        self.cfg = common.config(argv)
        self.paths = [str(d.package_name) for d in common.assets(self.cfg.get("widgets", ["/Game/*"]), ("WidgetBlueprint",))]
        self.found, self.lines, self.count = [], [], 0
        self.stage, self.wait, self.handle, self.made = "start", 3, None, []

    def start(self):
        self.handle = unreal.register_slate_post_tick_callback(self.tick)

    def tick(self, _dt):
        try:
            if self.wait > 0:
                self.wait -= 1
                return
            levels = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
            if self.stage == "start":
                m = self.cfg.get("map")
                if m:
                    levels.load_level(m)
                else:
                    common.new_temp_level("GV_UI")
                levels.editor_request_begin_play()
                self.stage, self.waited = "starting", 0
                return
            w = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()
            if self.stage == "starting":
                self.waited += 1
                if self.waited > 1200:
                    raise RuntimeError("play in editor didn't start")
                if w is None or unreal.GameplayStatics.get_player_controller(w, 0) is None:
                    return
                pc = unreal.GameplayStatics.get_player_controller(w, 0)
                lib = unreal.get_default_object(unreal.WidgetLibrary)
                for p in self.paths:
                    inst = lib.call_method("Create", (w, unreal.load_asset(p).generated_class(), pc))
                    inst.add_to_viewport()
                    self.made.append((p, inst))
                self.stage, self.wait = "measure", 5
                return
            if self.stage == "measure":
                for p, inst in self.made:
                    try:
                        inst.call_method("ForceLayoutPrepass")
                    except Exception:  # noqa: BLE001
                        pass
                    self.count += check_widget(p, inst, self.cfg, self.found, self.lines)
                levels.editor_request_end_play()
                self.finish()
        except Exception as e:  # noqa: BLE001 - reported, and the editor still stops
            self.found.append(common.finding("ui_unreadable", "fail", "", "the check stopped: %s" % e))
            try:
                unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).editor_request_end_play()
            except Exception:  # noqa: BLE001
                pass
            self.finish()

    def finish(self):
        unreal.unregister_slate_post_tick_callback(self.handle)
        common.finish("ui", {"count": self.count, "findings": self.found, "lines": self.lines,
                             "looked_at": "Looked at %d control(s) and text(s) in %d widget(s)." % (self.count, len(self.paths))}, self.cfg)
        common.done()


UI_RUN = None


def run(argv):
    global UI_RUN
    UI_RUN = UI(argv)  # kept alive for its tick callback
    UI_RUN.start()
