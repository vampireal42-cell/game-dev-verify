using System.Collections.Generic;
using System.Globalization;
using System.Text;

namespace GameDevVerify
{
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
