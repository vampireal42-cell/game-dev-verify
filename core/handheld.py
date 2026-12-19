"""The handheld check for Unity and Unreal (Godot's is handheld/ in the addon): a PC handheld (Steam Deck and the
like) is a 1280x800 screen at arm's length, a gamepad and no mouse or keyboard.
  handheld_no_gamepad   an action with keys or mouse but nothing on a gamepad (from the input check)       FAIL
  handheld_stretch      the UI doesn't scale with the screen (Unity: a Canvas with no Canvas Scaler, or one
                        on Constant Pixel Size)                                                            WARN
  handheld_text_input   a screen with a text field: the player needs the on-screen keyboard               NOTE
  and every ui finding (cut text, overlap, font size, contrast, focus...) on each screen at that size.
Config (verify/handheld.json, all optional; screens default to verify/ui.json's):
  Unity  {"screens": [{"scene": "Assets/Scenes/Menu.unity"}], "size": [1280, 800], "min_font_px": 12}
  Unreal {"widgets": ["/Game/UI/WBP_Menu"], "size": [1280, 800], "min_font_px": 12}
Font sizes on a handheld are a choice: 12 px at 1280x800 is a common floor; ask the user.
"""
import json
import os
import re

import report as core_report

F = core_report.finding
UGUI_INPUT_FIELDS = ("d199490a83bb2b844b9695cbf13b01ef", "2da0c512f12947e489f739169773d7ca")  # InputField, TMP_InputField
CANVAS_SCALER = "0cd44c1031e13a943bb63640046fad76"


def load(project, path):
    try:
        return json.load(open(os.path.join(project, path), encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def unity_static(project, screens):
    found = []
    for screen in screens:
        path = screen.get("scene", "")
        try:
            text = open(os.path.join(project, path), encoding="utf-8", errors="replace").read()
        except OSError:
            continue
        if any(g in text for g in UGUI_INPUT_FIELDS) or "<ui:TextField" in text:
            found.append(F("handheld_text_input", "note", "ui", "%s has a text field: on a handheld the player types with the "
                           "on-screen keyboard (Steam: open it when the field gets focus, or offer a name picker)" % path, path))
        canvases = text.count("\nCanvas:")
        scalers = re.findall(r"m_Script: \{fileID: 11500000, guid: %s[^\n]*\n(?:.*\n){0,12}?\s*m_UiScaleMode: (\d)" % CANVAS_SCALER, text)
        if canvases and (len(scalers) < canvases or "0" in scalers):
            found.append(F("handheld_stretch", "warn", "ui", "%s: a Canvas has %s, so its UI stays the same pixel size on every "
                           "screen: tiny at arm's length on 1280x800 (Canvas Scaler > Scale With Screen Size)"
                           % (path, "no Canvas Scaler" if len(scalers) < canvases else "Constant Pixel Size"), path))
    return found


def unreal_static(project, widgets):
    found = []
    for widget in widgets:
        rel = widget[len("/Game/"):] if widget.startswith("/Game/") else widget
        path = os.path.join(project, "Content", rel.replace("/", os.sep) + ".uasset")
        try:
            blob = open(path, "rb").read()
        except OSError:
            continue
        if re.search(rb"\x00(EditableText|EditableTextBox|MultiLineEditableText|MultiLineEditableTextBox)\x00", blob):
            found.append(F("handheld_text_input", "note", "ui", "%s has a text field: on a handheld the player types with the "
                           "on-screen keyboard (Steam: open it when the field gets focus, or offer a name picker)" % widget, widget))
    return found


def run(project, engine, args, run_check):
    """RUN_CHECK([command, args...]) -> exit code runs a check of this engine's (ui, input)."""
    cfg = load(project, args[0]) if args and not args[0].startswith("-") else load(project, "verify/handheld.json")
    ui_cfg = load(project, "verify/ui.json")
    size = cfg.get("size", [1280, 800])
    key = "screens" if engine == "unity" else "widgets"
    screens = cfg.get(key, ui_cfg.get(key, []))
    found, lines = [], []
    if not screens:
        lines.append("no screens to lay out: list them in verify/handheld.json (\"%s\") or verify/ui.json" % key)
    folder = os.path.join(project, "reports", "gv")
    os.makedirs(folder, exist_ok=True)
    codes = {}
    if screens:
        run_cfg = {key: screens, "sizes": [size], "min_font_px": cfg.get("min_font_px", 12),
                   "min_contrast": cfg.get("min_contrast", ui_cfg.get("min_contrast", 4.5))}
        for extra in ("overlap_share",):
            if extra in ui_cfg:
                run_cfg[extra] = ui_cfg[extra]
        cfg_path = os.path.join(folder, "handheld_ui.json")
        json.dump(run_cfg, open(cfg_path, "w", encoding="utf-8"), indent=1)
        codes["ui"] = run_check(["ui", os.path.relpath(cfg_path, project).replace(os.sep, "/")])
        for f in load(project, "reports/gv/ui.json").get("findings", []):
            f = dict(f, text="%dx%d: %s" % (size[0], size[1], f["text"]))
            found.append(f)
    codes["input"] = run_check(["input"])
    for f in load(project, "reports/gv/input.json").get("findings", []):
        if f.get("check") == "input_no_gamepad":
            found.append(dict(f, check="handheld_no_gamepad", level="fail" if f.get("level") != "note" else "note"))
    found += unity_static(project, screens) if engine == "unity" else unreal_static(project, screens)
    lines.append("%d screen(s) at %dx%d; ui %s, input %s" % (len(screens), size[0], size[1],
                                                            {0: "ran", 1: "ran"}.get(codes.get("ui"), "not run"),
                                                            {0: "ran", 1: "ran"}.get(codes.get("input"), "not run")))
    not_run = [c for c, rc in codes.items() if rc not in (0, 1)]
    if not_run:
        found.append(F("handheld_not_run", "fail", "", "the %s check didn't run: read its lines above" % " and ".join(not_run)))
    res = {"count": len(screens) + 1, "findings": found, "lines": lines,
           "looked_at": "Looked at %d screen(s) at %dx%d, the input actions for a gamepad, and text fields." % (len(screens), size[0], size[1])}
    return core_report.finish("handheld", res, cfg, os.path.join(folder, "handheld.md"))
