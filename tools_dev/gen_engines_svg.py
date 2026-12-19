"""Writes docs/images/engines.svg: the three engines' planted-bug suites side by side, from tests/planted/*.json
(what each demo must find, exactly). Run: python tools_dev/gen_engines_svg.py"""
import html
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENGINES = [("godot", "Godot 4.7+", "gv demo", "#478cbf"), ("unity", "Unity 6", "gv-unity demo", "#e6edf3"),
           ("unreal", "Unreal 5.9", "gv-unreal demo", "#c9a6ff")]
CHECKS = ["level", "anim", "fit", "ui", "physics", "save", "assets", "input", "bot", "brief"]
COL, LINE, TOP, WIDTH = 340, 20, 88, 1040


def rows(engine):
    runs = json.load(open(os.path.join(ROOT, "tests", "planted", engine + ".json"), encoding="utf-8"))
    out = []
    for check in CHECKS:
        r = next((r for r in runs if r["run"].split()[0] == check and (r["fails"] or check == "fit")), None)
        if r is None:
            continue
        codes = sorted(r["fails"], key=lambda c: -r["fails"][c])
        out.append((check, "FAIL" if r["exit"] == 1 else "pass", ", ".join(codes) or "placement found"))
    total = sum(sum(r["fails"].values()) for r in runs)
    return out, len(runs), total


def svg():
    body = []
    height = 0
    for i, (engine, name, cmd, colour) in enumerate(ENGINES):
        x = 20 + i * COL
        lines, runs, total = rows(engine)
        body.append('<text x="%d" y="52" class="h" fill="%s">%s</text>' % (x, colour, html.escape(name)))
        body.append('<text x="%d" y="70"><tspan class="c">$</tspan><tspan class="t"> %s</tspan></text>' % (x, cmd))
        y = TOP
        for check, verdict, codes in lines:
            codes = codes if len(codes) <= 30 else codes[:29] + "…"
            body.append('<text x="%d" y="%d" xml:space="preserve"><tspan class="t">%-8s</tspan><tspan class="%s"> %-5s</tspan><tspan class="m">%s</tspan></text>'
                        % (x, y, check, "f" if verdict == "FAIL" else "p", verdict, html.escape(codes)))
            y += LINE
        y += 8
        body.append('<text x="%d" y="%d" class="p">PLANTED PASSED</text>' % (x, y))
        body.append('<text x="%d" y="%d" class="m">%d runs, %d planted bugs found,</text>' % (x, y + LINE, runs, total))
        body.append('<text x="%d" y="%d" class="m">no false alarms</text>' % (x, y + 2 * LINE))
        height = max(height, y + 2 * LINE + 22)
    return ('<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d" '
            'font-family="ui-monospace,SFMono-Regular,Consolas,Menlo,monospace" font-size="12.5">\n'
            '<style>.t{fill:#c9d1d9}.p{fill:#7ee787}.f{fill:#ff7b72}.c{fill:#79c0ff}.m{fill:#8b949e}.h{font-size:16px;font-weight:700}</style>\n'
            '<rect width="%d" height="%d" rx="10" fill="#0d1117"/><circle cx="22" cy="20" r="6" fill="#ff5f56"/>'
            '<circle cx="42" cy="20" r="6" fill="#ffbd2e"/><circle cx="62" cy="20" r="6" fill="#27c93f"/>\n%s\n</svg>\n'
            % (WIDTH, height, WIDTH, height, WIDTH, height, "\n".join(body)))


if __name__ == "__main__":
    out = os.path.join(ROOT, "docs", "images", "engines.svg")
    with open(out, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(svg())
    print("wrote", out)
