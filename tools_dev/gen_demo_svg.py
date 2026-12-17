"""Writes docs/images/demo.svg: an animated terminal of a real `gv demo` run, a line at a time.

    python tools_dev/gen_demo_svg.py            (runs bin/gv.py demo, about a minute)
    python tools_dev/gen_demo_svg.py demo.txt   (from a saved run)
"""
import html
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WIDTH, LINE, TOP, STEP = 980, 21, 52, 0.6


def run_demo():
    res = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "bin", "gv.py"), "--project", ROOT, "demo"],
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    return res.stdout.decode("utf-8", "replace")


def rows(text):
    out = [("$", " gv demo", "", "")]
    for line in text.splitlines():
        parts = line.split(None, 2)
        if len(parts) >= 2 and parts[1] in ("pass", "FAIL", "not"):
            verdict = "not run" if parts[1] == "not" else parts[1]
            rest = line.split(verdict, 1)[1].strip() if verdict in line else ""
            rest = rest[:89] + ("..." if len(rest) > 89 else "")
            out.append(("", parts[0].ljust(12), verdict.ljust(9), rest))
        elif line.startswith("dashboard:"):
            out.append(("", "dashboard: ", "", "reports/gv/index.html"))
    return out


def svg(lines):
    n = len(lines)
    total = STEP * (n + 4)
    height = TOP + LINE * n + 14
    style = []
    for i in range(n):
        start = 100 * STEP * (i + 1) / total
        style.append("@keyframes l%d{0%%,%.2f%%{opacity:0}%.2f%%,96%%{opacity:1}100%%{opacity:0}} .l%d{opacity:0;animation:l%d %.1fs infinite}"
                     % (i, start, start + 0.5, i, i, total))
    body = []
    for i, (prompt, name, verdict, rest) in enumerate(lines):
        y = TOP + LINE * i
        cls = "p" if verdict.startswith("pass") else "f" if verdict.startswith("FAIL") else "m"
        spans = ('<tspan class="c">$</tspan><tspan class="t">%s</tspan>' % html.escape(name)) if prompt else \
                '<tspan class="t">%s</tspan><tspan class="%s">%s</tspan><tspan class="m">%s</tspan>' % (
                    html.escape(name), cls, html.escape(verdict), html.escape(rest))
        body.append('<text class="l%d" x="20" y="%d" xml:space="preserve">%s</text>' % (i, y, spans))
    return ('<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d" '
            'font-family="ui-monospace,SFMono-Regular,Consolas,Menlo,monospace" font-size="13">\n<style>\n%s\n'
            '.t{fill:#c9d1d9}.p{fill:#7ee787}.f{fill:#ff7b72}.c{fill:#79c0ff}.m{fill:#8b949e}</style>\n'
            '<rect width="%d" height="%d" rx="10" fill="#0d1117"/><circle cx="22" cy="20" r="6" fill="#ff5f56"/>'
            '<circle cx="42" cy="20" r="6" fill="#ffbd2e"/><circle cx="62" cy="20" r="6" fill="#27c93f"/>\n%s\n</svg>\n'
            % (WIDTH, height, WIDTH, height, "\n".join(style), WIDTH, height, "\n".join(body)))


if __name__ == "__main__":
    text = open(sys.argv[1], encoding="utf-8").read() if len(sys.argv) > 1 else run_demo()
    lines = rows(text)
    with open(os.path.join(ROOT, "docs", "images", "demo.svg"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(svg(lines))
    print("docs/images/demo.svg: %d lines" % len(lines))
