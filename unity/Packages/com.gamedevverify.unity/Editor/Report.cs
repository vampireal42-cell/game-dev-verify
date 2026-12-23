using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Text;

namespace GameDevVerify
{
    /// <summary>One finding, as in docs/report-format.md.</summary>
    public class Finding
    {
        public const string Fail = "fail", Warn = "warn", Note = "note";
        public string Check, Level, Fixer, Text, Node = "";

        public Finding(string check, string level, string fixer, string text)
        {
            Check = check; Level = level; Fixer = fixer; Text = text;
        }

        public Finding On(string node) { Node = node ?? ""; return this; }

        public override string ToString() => $"[{Level}] {Check} ({Fixer}): {Text}";
    }

    /// <summary>What a check returns: how many things it looked at, its findings, lines for the report.</summary>
    public class Result
    {
        public int Count;
        public List<Finding> Findings = new List<Finding>();
        public List<string> Lines = new List<string>();
        public string LookedAt = "";
        public Dictionary<string, object> Data = new Dictionary<string, object>();
        public string Error;  // set when the check couldn't run (exit 2)
        public bool Partial;  // a first step whose report gv-unity writes (shots: Unity renders, the core compares)
    }

    /// <summary>Writes reports/gv/NAME.md and NAME.json and names the .json in reports/gv/.last.</summary>
    public static class Report
    {
        public static string Folder(string project) => Path.Combine(project, "reports", "gv");

        /// <summary>Prints the result, writes the report, returns the exit code (0 pass, 1 fail, 2 not run).</summary>
        public static int Finish(string name, Result r, Dictionary<string, object> config, string project, string outMd = null)
        {
            if (r.Error != null)
            {
                Gv.Print("  " + r.Error);
                Gv.Print(name.ToUpperInvariant() + " NOT RUN");
                return 2;
            }
            foreach (var line in r.Lines) Gv.Print(line);
            foreach (var f in r.Findings) Gv.Print("  " + f);
            if (r.Partial) return 0;
            Gv.Print(r.LookedAt);
            outMd = outMd ?? Path.Combine(Folder(project), name + ".md");
            Directory.CreateDirectory(Path.GetDirectoryName(outMd));
            var md = new StringBuilder();
            md.Append("# ").Append(name).Append("\n\n").Append(r.LookedAt).Append("\n\n");
            foreach (var line in r.Lines) md.Append("    ").Append(line).Append('\n');
            if (r.Findings.Count > 0) md.Append('\n');
            foreach (var f in r.Findings) md.Append($"- **{f.Level}** `{f.Check}` ({f.Fixer}): {f.Text}\n");
            File.WriteAllText(outMd, md.ToString());
            string failOn = config != null && config.TryGetValue("fail_on", out var fo) ? fo as string ?? "fail" : "fail";
            var data = new Dictionary<string, object>(r.Data)
            {
                ["count"] = r.Count,
                ["fail_on"] = failOn,
                ["findings"] = r.Findings.Select(f => (object)new Dictionary<string, object>
                {
                    ["check"] = f.Check, ["level"] = f.Level, ["fixer"] = f.Fixer, ["text"] = f.Text, ["node"] = f.Node,
                }).ToList(),
            };
            string json = Path.ChangeExtension(outMd, ".json");
            File.WriteAllText(json, Json.Write(data));
            File.WriteAllText(Path.Combine(Path.GetDirectoryName(outMd), ".last"), Path.GetFullPath(json));
            Gv.Print($"{name}: -> {outMd}");
            if (r.Count == 0)
            {
                Gv.Print(name.ToUpperInvariant() + " NOT RUN: nothing checked");
                return 2;
            }
            bool failed = r.Findings.Any(f => f.Level == Finding.Fail || (failOn == "warn" && f.Level == Finding.Warn));
            Gv.Print(name.ToUpperInvariant() + (failed ? " FAILED" : " PASSED"));
            return failed ? 1 : 0;
        }
    }
}
