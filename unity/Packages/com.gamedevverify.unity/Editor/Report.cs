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

    /// <summary>A small JSON reader and writer (the configs and reports need dictionaries, which JsonUtility can't do).</summary>
    public static class Json
    {
        public static string Write(object v)
        {
            var sb = new StringBuilder();
            Write(sb, v, 0);
            return sb.Append('\n').ToString();
        }

        static void Write(StringBuilder sb, object v, int indent)
        {
            switch (v)
            {
                case null: sb.Append("null"); break;
                case string s: sb.Append(Quote(s)); break;
                case bool b: sb.Append(b ? "true" : "false"); break;
                case int or long or short: sb.Append(System.Convert.ToInt64(v).ToString(CultureInfo.InvariantCulture)); break;
                case float or double or decimal:
                    double d = System.Convert.ToDouble(v);
                    sb.Append(double.IsNaN(d) || double.IsInfinity(d) ? "null" : d.ToString("0.######", CultureInfo.InvariantCulture));
                    break;
                case IDictionary<string, object> map:
                    sb.Append('{');
                    bool first = true;
                    foreach (var kv in map)
                    {
                        if (!first) sb.Append(',');
                        first = false;
                        sb.Append('\n').Append(' ', indent + 1).Append(Quote(kv.Key)).Append(": ");
                        Write(sb, kv.Value, indent + 1);
                    }
                    if (!first) sb.Append('\n').Append(' ', indent);
                    sb.Append('}');
                    break;
                case System.Collections.IEnumerable list:
                    sb.Append('[');
                    bool firstItem = true;
                    foreach (var item in list)
                    {
                        if (!firstItem) sb.Append(", ");
                        firstItem = false;
                        Write(sb, item, indent + 1);
                    }
                    sb.Append(']');
                    break;
                default: sb.Append(Quote(v.ToString())); break;
            }
        }

        static string Quote(string s)
        {
            var sb = new StringBuilder("\"");
            foreach (char c in s)
            {
                switch (c)
                {
                    case '"': sb.Append("\\\""); break;
                    case '\\': sb.Append("\\\\"); break;
                    case '\n': sb.Append("\\n"); break;
                    case '\r': sb.Append("\\r"); break;
                    case '\t': sb.Append("\\t"); break;
                    default:
                        if (c < 32) sb.Append("\\u").Append(((int)c).ToString("x4")); else sb.Append(c);
                        break;
                }
            }
            return sb.Append('"').ToString();
        }

        /// <summary>Parses JSON into Dictionary&lt;string, object&gt;, List&lt;object&gt;, string, double, bool or null.</summary>
        public static object Read(string text)
        {
            int i = 0;
            var v = Value(text, ref i);
            Skip(text, ref i);
            if (i != text.Length) throw new System.FormatException($"unexpected text at {i}");
            return v;
        }

        static void Skip(string t, ref int i) { while (i < t.Length && char.IsWhiteSpace(t[i])) i++; }

        static object Value(string t, ref int i)
        {
            Skip(t, ref i);
            if (i >= t.Length) throw new System.FormatException("unexpected end");
            char c = t[i];
            if (c == '{')
            {
                var map = new Dictionary<string, object>();
                i++;
                Skip(t, ref i);
                if (t[i] == '}') { i++; return map; }
                while (true)
                {
                    Skip(t, ref i);
                    string key = Str(t, ref i);
                    Skip(t, ref i);
                    if (t[i++] != ':') throw new System.FormatException($"':' expected at {i}");
                    map[key] = Value(t, ref i);
                    Skip(t, ref i);
                    if (t[i] == ',') { i++; continue; }
                    if (t[i] == '}') { i++; return map; }
                    throw new System.FormatException($"',' or '}}' expected at {i}");
                }
            }
            if (c == '[')
            {
                var list = new List<object>();
                i++;
                Skip(t, ref i);
                if (t[i] == ']') { i++; return list; }
                while (true)
                {
                    list.Add(Value(t, ref i));
                    Skip(t, ref i);
                    if (t[i] == ',') { i++; continue; }
                    if (t[i] == ']') { i++; return list; }
                    throw new System.FormatException($"',' or ']' expected at {i}");
                }
            }
            if (c == '"') return Str(t, ref i);
            if (t.Substring(i).StartsWith("true")) { i += 4; return true; }
            if (t.Substring(i).StartsWith("false")) { i += 5; return false; }
            if (t.Substring(i).StartsWith("null")) { i += 4; return null; }
            int start = i;
            while (i < t.Length && "+-0123456789.eE".IndexOf(t[i]) >= 0) i++;
            if (start == i) throw new System.FormatException($"unexpected '{c}' at {i}");
            return double.Parse(t.Substring(start, i - start), CultureInfo.InvariantCulture);
        }

        static string Str(string t, ref int i)
        {
            if (t[i] != '"') throw new System.FormatException($"string expected at {i}");
            i++;
            var sb = new StringBuilder();
            while (t[i] != '"')
            {
                char c = t[i++];
                if (c != '\\') { sb.Append(c); continue; }
                char e = t[i++];
                switch (e)
                {
                    case 'n': sb.Append('\n'); break;
                    case 't': sb.Append('\t'); break;
                    case 'r': sb.Append('\r'); break;
                    case 'b': sb.Append('\b'); break;
                    case 'f': sb.Append('\f'); break;
                    case 'u': sb.Append((char)System.Convert.ToInt32(t.Substring(i, 4), 16)); i += 4; break;
                    default: sb.Append(e); break;
                }
            }
            i++;
            return sb.ToString();
        }
    }
}
