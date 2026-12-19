#!/usr/bin/env python3
"""Game-Dev-Verify dashboard: one static HTML page from the reports the checks wrote.

    python3 core/dashboard.py [REPORTS_DIR]        (default: reports/gv)   ->  REPORTS_DIR/index.html

Engine-neutral: it reads only the report format every engine's checks write (docs/report-format.md):
NAME.json with "count" and "findings" [{check, level, fixer, text, node?}], NAME.md beside it, images
anywhere under the folder (or named by path in a .md), and history.jsonl, one line per gv.sh run:
{"time", "command", "args", "exit"}. Standard library only; the page needs no network.
"""
import html, json, os, re, sys, time
from urllib.parse import quote

SKIP = {"history", "PROJECT_MAP"}
LEVEL_ORDER = {"fail": 0, "warn": 1, "note": 2}


def load_json(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def collect_findings(data, out):
    """Findings anywhere in a report (most tools: top-level "findings"; older ones nest them)."""
    if isinstance(data, dict):
        for k, v in data.items():
            if k == "findings" and isinstance(v, list):
                out.extend(f for f in v if isinstance(f, dict) and "level" in f)
            else:
                collect_findings(v, out)
    elif isinstance(data, list):
        for v in data:
            collect_findings(v, out)
    return out


def status_of(report):
    levels = [f.get("level") for f in report["findings"]]
    if report["count"] == 0:
        return "notrun"
    if "fail" in levels:
        return "fail"
    if "warn" in levels:
        return "warn"
    return "pass"


def read_reports(folder):
    reports = []
    for name in sorted(os.listdir(folder)):
        stem, ext = os.path.splitext(name)
        if ext != ".json" or stem in SKIP:
            continue
        data = load_json(os.path.join(folder, name))
        if not isinstance(data, dict):
            continue
        findings = collect_findings(data, [])
        findings.sort(key=lambda f: LEVEL_ORDER.get(f.get("level"), 3))
        md_path = os.path.join(folder, stem + ".md")
        md = ""
        if os.path.exists(md_path):
            with open(md_path, encoding="utf-8", errors="replace") as fh:
                md = fh.read()
        count = data.get("count", 1 if findings or md else 0)
        report = {"name": stem, "findings": findings, "count": count if isinstance(count, int) else 1, "md": md,
                  "data": data, "time": os.path.getmtime(os.path.join(folder, name))}
        report["status"] = status_of(report)
        reports.append(report)
    return reports


def find_images(folder, reports):
    """Images under the folder, plus .png/.jpg paths named in a report, grouped by the report they belong to."""
    seen, out = set(), []
    for base, _, files in os.walk(folder):
        for f in sorted(files):
            if f.lower().endswith((".png", ".jpg")):
                seen.add(os.path.normcase(os.path.abspath(os.path.join(base, f))))
                out.append(os.path.join(base, f))
    for r in reports:
        for p in re.findall(r"([A-Za-z]:[\\/][^\s,`*|]+?\.(?:png|jpg)|/[^\s,`*|]+?\.(?:png|jpg))", r["md"]):
            key = os.path.normcase(os.path.abspath(p))
            if os.path.exists(p) and key not in seen:
                seen.add(key)
                out.append(p)
    return out


def image_src(path, folder):
    absolute = os.path.abspath(path)
    try:
        rel = os.path.relpath(absolute, os.path.abspath(folder))
        if not rel.startswith(".."):
            return quote(rel.replace(os.sep, "/"))
    except ValueError:
        pass
    return "file:///" + quote(absolute.replace(os.sep, "/").lstrip("/"), safe="/:")


def read_trend(folder, keep=30):
    """report name -> last runs [{"fails", "warns", "time"}], from trend.jsonl (written by every check)."""
    out = {}
    path = os.path.join(folder, "trend.jsonl")
    if os.path.exists(path):
        with open(path, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                try:
                    run = json.loads(line)
                except ValueError:
                    continue
                out.setdefault(run.get("report", "?"), []).append(run)
    return {k: v[-keep:] for k, v in out.items()}


def sparkline(runs, width=150, height=28):
    """Fails (red) and warnings (amber) per run, as a small inline SVG; '' for fewer than two runs."""
    if len(runs) < 2:
        return ""
    top = max(max(r.get("fails", 0) + r.get("warns", 0) for r in runs), 1)
    step = width / (len(runs) - 1)
    def line(key, colour, add=None):
        pts = " ".join("%.1f,%.1f" % (i * step, height - 2 - (height - 4) * (r.get(key, 0) + (r.get(add, 0) if add else 0)) / top)
                       for i, r in enumerate(runs))
        return '<polyline fill="none" stroke="%s" stroke-width="2" points="%s"/>' % (colour, pts)
    last = runs[-1]
    return ('<svg class=spark width="%d" height="%d" viewBox="-2 0 %d %d" role="img" aria-label="%d runs; now %d fails, %d warnings">%s%s</svg>'
            % (width + 4, height, width + 4, height, len(runs), last.get("fails", 0), last.get("warns", 0),
               line("warns", "var(--warn)", "fails"), line("fails", "var(--fail)")))


def read_history(folder, keep=30):
    runs = {}
    path = os.path.join(folder, "history.jsonl")
    if os.path.exists(path):
        with open(path, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                try:
                    run = json.loads(line)
                except ValueError:
                    continue
                runs.setdefault(run.get("command", "?"), []).append(run)
    return {k: v[-keep:] for k, v in runs.items()}


def took(runs):
    """The last run's time, and when it's well over the usual (the median of the earlier ones), by how much:
    "41.2 s, 2.6x its usual 15.8 s"."""
    secs = [r["seconds"] for r in runs if isinstance(r.get("seconds"), (int, float))]
    if not secs:
        return ""
    last, before = secs[-1], sorted(secs[:-1])
    if len(before) >= 3:
        usual = before[len(before) // 2]
        if usual > 0.5 and last > usual * 1.5 and last - usual > 2:
            return "%.1f s, %.1fx its usual %.1f s" % (last, last / usual, usual)
    return "%.1f s" % last


STATUS_TEXT = {"pass": "passed", "warn": "warnings", "fail": "failed", "notrun": "not run"}
EXIT_STATUS = {0: "pass", 1: "fail", 2: "notrun"}


def render(folder, reports, images, history, project, trend=None):
    trend = trend or {}
    e = html.escape
    counts = {s: sum(1 for r in reports if r["status"] == s) for s in STATUS_TEXT}
    parts = []
    parts.append("<header><h1>Game-Dev-Verify</h1><p class=sub>%s &middot; %s</p><div class=tally>%s</div></header>" % (
        e(project), time.strftime("%Y-%m-%d %H:%M", time.localtime()),
        "".join('<span class="pill %s">%d %s</span>' % (s, n, STATUS_TEXT[s]) for s, n in counts.items() if n)))
    if not reports:
        parts.append("<p class=empty>No reports yet. Run a check (gv.sh level ..., gv.sh anim ...) and build this page again.</p>")
    # Overview cards
    parts.append("<section class=cards>")
    for r in sorted(reports, key=lambda r: ["fail", "warn", "notrun", "pass"].index(r["status"])):
        fails = sum(1 for f in r["findings"] if f.get("level") == "fail")
        warns = sum(1 for f in r["findings"] if f.get("level") == "warn")
        parts.append('<a class="card %s" href="#r-%s"><b>%s</b><span>%s</span><small>%d fail &middot; %d warn &middot; %s</small>%s</a>' % (
            r["status"], e(r["name"]), e(r["name"]), STATUS_TEXT[r["status"]], fails, warns,
            time.strftime("%m-%d %H:%M", time.localtime(r["time"])), sparkline(trend.get(r["name"], []))))
    parts.append("</section>")
    # History
    if history:
        parts.append("<section><h2>Recent runs</h2><table class=history>")
        for cmd, runs in sorted(history.items()):
            cells = "".join('<i class="%s" title="%s  %s  exit %s%s"></i>' % (
                EXIT_STATUS.get(run.get("exit"), "notrun"), e(str(run.get("time", ""))), e(str(run.get("args", ""))), run.get("exit"),
                ("  %.1f s" % run["seconds"]) if isinstance(run.get("seconds"), (int, float)) else "")
                for run in runs)
            parts.append("<tr><th>%s</th><td>%s</td><td class=took>%s</td></tr>" % (e(cmd), cells, e(took(runs))))
        parts.append("</table></section>")
    # Design brief
    brief = next((r for r in reports if r["name"] == "brief" and isinstance(r["data"].get("lines"), list)), None)
    if brief:
        parts.append("<section><h2>Design brief</h2><table class=brief>")
        for line in brief["data"]["lines"]:
            g = str(line.get("grade", ""))
            parts.append('<tr class="g-%s"><td>%s</td><td>%s</td><td>%s</td></tr>' % (
                e(g), e(g), e(str(line.get("text", ""))), e(str(line.get("why", "")) if g != "built" else "")))
        parts.append("</table></section>")
    # Each report
    for r in reports:
        parts.append('<section id="r-%s" class="report %s"><h2>%s <small>%s</small></h2>' % (
            e(r["name"]), r["status"], e(r["name"]), STATUS_TEXT[r["status"]]))
        looked = next((l for l in r["md"].splitlines() if l.startswith("Looked at")), "")
        if looked:
            parts.append("<p class=looked>%s</p>" % e(looked))
        if r["findings"]:
            parts.append("<table class=findings>")
            for f in r["findings"][:200]:
                parts.append('<tr class="%s"><td>%s</td><td><code>%s</code></td><td>%s%s</td></tr>' % (
                    e(f.get("level", "")), e(f.get("level", "")), e(f.get("check", "")), e(f.get("text", "")),
                    (' <span class=node>%s</span>' % e(f["node"])) if f.get("node") else ""))
            if len(r["findings"]) > 200:
                parts.append("<tr><td colspan=3>... %d more in %s.md</td></tr>" % (len(r["findings"]) - 200, e(r["name"])))
            parts.append("</table>")
        mine = [p for p in images if os.path.basename(p).startswith(r["name"]) or ("/" + r["name"]) in p.replace("\\", "/")]
        if mine:
            parts.append("<div class=gallery>%s</div>" % "".join(
                '<figure><a href="%s"><img loading=lazy src="%s"></a><figcaption>%s</figcaption></figure>' % (
                    image_src(p, folder), image_src(p, folder), e(os.path.basename(p))) for p in mine[:24]))
        parts.append("</section>")
    return PAGE.replace("{{BODY}}", "\n".join(parts))


PAGE = """<!DOCTYPE html>
<html lang=en><head><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<title>Game-Dev-Verify</title>
<style>
:root{--bg:#f6f7f9;--fg:#1d232b;--mut:#66707c;--card:#fff;--line:#e3e6ea;--pass:#1f8a4c;--warn:#b7791f;--fail:#c53030;--notrun:#7a8594}
@media (prefers-color-scheme:dark){:root{--bg:#15181d;--fg:#e6e9ed;--mut:#9aa3ad;--card:#1e232a;--line:#2d343d}}
*{box-sizing:border-box}body{margin:0;font:14px/1.45 system-ui,-apple-system,Segoe UI,sans-serif;background:var(--bg);color:var(--fg)}
header,section{max-width:1200px;margin:0 auto;padding:16px 20px}h1{margin:0;font-size:22px}h2{font-size:17px;margin:8px 0}
.sub,.looked,small{color:var(--mut)}.tally{margin-top:8px}
.pill{display:inline-block;padding:2px 10px;border-radius:99px;margin-right:6px;color:#fff;font-weight:600;font-size:12px}
.pass{--c:var(--pass)}.warn{--c:var(--warn)}.fail{--c:var(--fail)}.notrun{--c:var(--notrun)}.pill{background:var(--c)}
.cards{display:grid;grid-template-columns:repeat(auto-fill,minmax(190px,1fr));gap:10px}
.card{display:flex;flex-direction:column;gap:2px;padding:12px;background:var(--card);border:1px solid var(--line);border-left:5px solid var(--c);border-radius:8px;color:inherit;text-decoration:none}
.card span{color:var(--c);font-weight:600}.spark{margin-top:6px}
table{border-collapse:collapse;width:100%;background:var(--card);border:1px solid var(--line);border-radius:8px;overflow:hidden}
td,th{padding:6px 10px;border-top:1px solid var(--line);vertical-align:top;text-align:left}
.findings tr td:first-child{font-weight:600;width:56px}.findings tr.fail td:first-child{color:var(--fail)}.findings tr.warn td:first-child{color:var(--warn)}.findings tr.note td:first-child{color:var(--mut)}
code{font-size:12px}.node{color:var(--mut);font-size:12px}
.history th{width:140px;font-weight:600}.history i{display:inline-block;width:12px;height:18px;margin-right:2px;border-radius:2px;background:var(--c)}.history td.took{color:var(--muted,#667);white-space:nowrap;padding-left:12px;font-variant-numeric:tabular-nums}
.brief td:first-child{font-weight:700;width:90px;text-transform:uppercase;font-size:12px}
.g-built td:first-child{color:var(--pass)}.g-broken td:first-child{color:var(--fail)}.g-missing td:first-child{color:var(--warn)}.g-unchecked td:first-child{color:var(--mut)}
.report h2 small{font-weight:400}.report{border-top:1px solid var(--line)}
.gallery{display:grid;grid-template-columns:repeat(auto-fill,minmax(280px,1fr));gap:10px;margin-top:10px}
figure{margin:0;background:var(--card);border:1px solid var(--line);border-radius:8px;overflow:hidden}figure img{width:100%;display:block}
figcaption{padding:4px 8px;font-size:12px;color:var(--mut)}.empty{max-width:1200px;margin:0 auto;padding:0 20px}
</style></head><body>
{{BODY}}
</body></html>
"""


def build(folder, project=None):
    reports = read_reports(folder)
    images = find_images(folder, reports)
    history = read_history(folder)
    trend = read_trend(folder)
    project = project or os.path.basename(os.path.dirname(os.path.dirname(os.path.abspath(folder)))) or "project"
    out = os.path.join(folder, "index.html")
    with open(out, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(render(folder, reports, images, history, project, trend))
    return out, reports


if __name__ == "__main__":
    folder = sys.argv[1] if len(sys.argv) > 1 else os.path.join("reports", "gv")
    if not os.path.isdir(folder):
        print("no reports at %s: run a check first" % folder, file=sys.stderr)
        sys.exit(2)
    out, reports = build(folder)
    print("dashboard: %d report(s) -> %s" % (len(reports), os.path.abspath(out)))
