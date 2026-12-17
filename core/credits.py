"""Credits for any engine: every asset needs a row in the project's credits table (a markdown table) saying
who made it, the licence, and which AI tool, if any. Standard library only.

check(project, cfg, assets) -> (findings, {AI tool: count}); assets: [(label, names)] where names are what a
row's file column may say for it (the asset's name, its source file, its path).
cfg: {"file": "CREDITS.md", "file_column": "File", "ai_column": "AI tool"}"""
import os

import report


def table(text):
    """Rows of the first markdown table, as dictionaries keyed by the header cells."""
    rows, head = [], None
    for raw in text.splitlines():
        line = raw.strip()
        if not line.startswith("|"):
            if head is not None:
                break
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if head is None:
            head = cells
        elif all(not c.strip("-: ") for c in cells):
            continue
        else:
            rows.append(dict(zip(head, cells)))
    return rows


def check(project, cfg, assets):
    credits = cfg.get("file", "CREDITS.md")
    file_col = cfg.get("file_column", "File")
    ai_col = cfg.get("ai_column", "AI tool")
    path = os.path.join(project, credits)
    found, tools = [], {}
    if not os.path.exists(path):
        found.append(report.finding("credits_missing", "fail", "art",
                                    "no credits file at %s: every asset needs a row saying who made it, the licence and the AI tool, if any" % credits))
        return found, tools
    rows = table(open(path, encoding="utf-8").read())
    for label, names in assets:
        wanted = {n.lower() for n in names if n}
        row = next((r for r in rows if r.get(file_col, "").strip("` ").lower() in wanted), None)
        if row is None:
            found.append(report.finding("credits_missing", "fail", "art", "%s has no row in %s" % (label, credits), label))
            continue
        ai = row.get(ai_col, "").strip()
        if not ai:
            found.append(report.finding("credits_ai_blank", "warn", "art",
                                        "%s's %s column is empty in %s (write \"none\" if no AI tool was used)" % (label, ai_col, credits), label))
        else:
            tools[ai] = tools.get(ai, 0) + 1
    return found, tools
