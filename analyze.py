"""Data analysis with real Python (features 592-598): questions about a spreadsheet you uploaded, answered by pandas.

    out = answer(question, filename, data)   # -> {"answer", "code", "chart" (PNG bytes or None), "file" ((name, bytes) or None)}

The AI model never does the sums: Python writes a short pandas program from the question, runs it on your file, and the
answer comes from what it printed. The program is shown under the answer ("Show the code it ran"), exactly as it ran.
Handles: an overview, the biggest/smallest ("which month sold the most?"), totals, averages, medians, counts, a chart,
how two columns move together (correlation), and cleaning (duplicates, blank rows, number formats) with a download.
"""
import contextlib
import io
import re

WANT = re.compile(r"\b(?:which|what|who|how\s+many|how\s+much|total|sum|average|mean|median|most|least|highest|lowest|biggest|smallest|"
                  r"largest|top|bottom|max(?:imum)?|min(?:imum)?|chart|graph|plot|bar|line|pie|trend|correlat\w*|summar\w+|overview|"
                  r"describe|analy[sz]\w*|clean|duplicates?|count|rows?|columns?|statistics|stats)\b", re.I)
TABLES = (".csv", ".tsv", ".xlsx")


def wanted(question, files):
    """Is this a question about an attached spreadsheet?"""
    return any(f["name"].lower().endswith(TABLES) for f in files) and bool(WANT.search(question or ""))


def load(name, data):
    import pandas as pd
    n = name.lower()
    if n.endswith(".xlsx"):
        df = pd.read_excel(io.BytesIO(data))
    else:
        text = data.decode("utf-8-sig", "replace")
        df = pd.read_csv(io.StringIO(text), sep="\t" if n.endswith(".tsv") else None, engine="python")
    df.columns = [str(c).strip() for c in df.columns]
    for c in df.columns:                                 # "$1,200", "45%" -> numbers, when most of the column is numbers
        if not pd.api.types.is_numeric_dtype(df[c]):      # (text columns: "object" in pandas 2, "str" in pandas 3)
            cleaned = pd.to_numeric(df[c].astype(str).str.replace(r"[$£€,%\s]", "", regex=True), errors="coerce")
            if cleaned.notna().sum() >= max(1, 0.8 * df[c].notna().sum()):
                df[c] = cleaned
    return df


SAME = {"sold": "sale", "sell": "sale", "selling": "sale", "sales": "sale", "revenue": "sale", "earned": "income", "earn": "income",
        "spent": "cost", "spend": "cost", "spending": "cost", "price": "cost", "visits": "visitor", "people": "visitor",
        "temperature": "temp", "hot": "temp", "warm": "temp", "cold": "temp"}


def _words(s):
    out = set()
    for w in re.findall(r"[a-z0-9]+", str(s).lower()):
        if len(w) > 1:
            w = SAME.get(w, w)
            out.add(w[:-1] if w.endswith("s") and len(w) > 3 else w)
    return out


def _columns(df, question):
    """The columns the question names, best match first."""
    q = _words(question)
    scored = []
    for c in df.columns:
        cw = _words(c)
        hit = len(cw & q) / max(1, len(cw))
        if str(c).lower() in question.lower():
            hit += 1
        if hit:
            scored.append((-hit, list(df.columns).index(c), c))
    return [c for _, _, c in sorted(scored)]


def _pick(df, question):
    """(label column, number column) for the question."""
    import pandas as pd
    nums = [c for c in df.columns if pd.api.types.is_numeric_dtype(df[c])]
    texts = [c for c in df.columns if c not in nums]
    named = _columns(df, question)
    y = next((c for c in named if c in nums), nums[0] if nums else None)
    x = next((c for c in named if c in texts), texts[0] if texts else None)
    return x, y, nums, texts


def _run(code, df):
    """Runs the program (written here, not by the AI model) and returns what it printed and the chart, if any."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import pandas as pd
    out, env = io.StringIO(), {"pd": pd, "df": df.copy(), "plt": plt}
    with contextlib.redirect_stdout(out):
        exec(compile(code, "analysis", "exec"), env)
    chart = None
    env["_plotted"] = None
    if plt.get_fignums():                               # 📊 the numbers actually drawn: bar heights, line points, pie slices
        fig = plt.gcf()
        vals = []
        for ax in fig.axes:
            from matplotlib.patches import Rectangle, Wedge
            vals += [p.get_height() for p in ax.patches if isinstance(p, Rectangle)]
            vals += [float(v) for ln in ax.lines for v in ln.get_ydata()]
            wedges = [p for p in ax.patches if isinstance(p, Wedge)]
            if wedges:
                vals += [(w.theta2 - w.theta1) / 360 for w in wedges]
                env["_pie"] = True
        env["_plotted"] = vals
        buf = io.BytesIO()
        plt.gcf().savefig(buf, format="png", dpi=110, bbox_inches="tight")
        plt.close("all")
        chart = buf.getvalue()
    return out.getvalue().strip(), chart, env


def answer(question, name, data):
    df = load(name, data)
    q = (question or "").lower()
    x, y, nums, texts = _pick(df, q)
    if df.empty:
        return {"answer": "That spreadsheet has no rows of data.", "code": "", "chart": None, "file": None}
    code, kind = None, None
    if re.search(r"\b(?:clean|duplicates?|tidy)\b", q):
        kind = "clean"
        code = ("before = len(df)\ndf = df.drop_duplicates()\ndf = df.dropna(how='all')\n"
                "print(f'Removed {before - len(df)} duplicate or empty rows; {len(df)} rows left.')\n")
    elif re.search(r"\b(?:chart|graph|plot|bar|line|pie|visuali[sz]e)\b", q) and y:
        kind = "chart"
        style = "pie" if "pie" in q else "line" if re.search(r"\b(?:line|trend|over time)\b", q) else "bar"
        if x:
            code = ("data = df.groupby(%r, sort=False)[%r].sum()\n" % (x, y) +
                    ("data.plot.pie(autopct='%%1.0f%%%%', ylabel='', title=%r)\n" % ("%s by %s" % (y, x)) if style == "pie" else
                     "ax = data.plot.%s(title=%r, ylabel=%r, color='#3b82f6'%s)\n" % (style, "%s by %s" % (y, x), y, ", marker='o'" if style == "line" else "") +
                     "ax.grid(axis='y', alpha=0.3)\n") + "plt.tight_layout()\nprint(data.to_string())\n")
        else:
            code = "ax = df[%r].plot.%s(title=%r)\nplt.tight_layout()\nprint(df[%r].describe().to_string())\n" % (y, style if style != "pie" else "bar", y, y)
    elif re.search(r"\bcorrelat\w*|\brelationship\b|\bgo together\b", q) and len(nums) >= 2:
        kind = "corr"
        named = [c for c in _columns(df, q) if c in nums] + [c for c in nums if c not in _columns(df, q)]
        a, b = named[0], named[1]
        code = ("r = df[%r].corr(df[%r])\nprint(f'Correlation between %s and %s: {r:.2f}')\n" % (a, b, a, b) +
                "words = 'strong' if abs(r) >= 0.7 else 'medium' if abs(r) >= 0.4 else 'weak' if abs(r) >= 0.2 else 'almost no'\n"
                "way = 'they go up together' if r > 0 else 'when one goes up, the other goes down'\n"
                "print(f'That is a {words} link' + (f': {way}.' if abs(r) >= 0.2 else '.') + ' (A link does not prove one causes the other.)')\n")
    elif re.search(r"\b(?:most|highest|biggest|largest|max(?:imum)?|top|best|least|lowest|smallest|fewest|min(?:imum)?|worst)\b", q) and y:
        kind = "extreme"
        low = bool(re.search(r"\b(?:least|lowest|smallest|fewest|min(?:imum)?|worst)\b", q))
        if x:
            code = ("totals = df.groupby(%r, sort=False)[%r].sum()\nwho = totals.%s()\n" % (x, y, "idxmin" if low else "idxmax") +
                    "print(f'{who}: {totals[who]:,g} (%s %s)')\n" % ("the lowest" if low else "the highest", y) +
                    "print('Next:', ', '.join(f'{k} ({v:,g})' for k, v in totals.sort_values(ascending=%s).iloc[1:4].items()))\n" % low)
        else:
            code = "print(f'%s %s: {df[%r].%s():,g}')\n" % ("Lowest" if low else "Highest", y, y, "min" if low else "max")
    elif re.search(r"\b(?:average|mean)\b", q) and y:
        kind, code = "mean", "print(f'Average %s: {df[%r].mean():,.2f} (from {df[%r].count()} values)')\n" % (y, y, y)
    elif re.search(r"\bmedian\b", q) and y:
        kind, code = "median", "print(f'Median %s: {df[%r].median():,g}')\n" % (y, y)
    elif re.search(r"\b(?:total|sum|altogether|how\s+much)\b", q) and y:
        kind, code = "sum", "print(f'Total %s: {df[%r].sum():,g} (from {df[%r].count()} rows)')\n" % (y, y, y)
    elif re.search(r"\bhow\s+many\b|\bcount\b", q):
        kind = "count"
        val = next((v for c in texts for v in df[c].dropna().astype(str).unique() if len(v) > 2 and v.lower() in q), None)
        col = next((c for c in texts if val is not None and val in df[c].astype(str).values), None)
        code = ("print(f'Rows where %s is %s: {(df[%r].astype(str) == %r).sum()}')\n" % (col, val, col, val) if col else
                "print(f'{len(df)} rows and {len(df.columns)} columns')\n")
    if code is None:                                     # an overview
        kind = "overview"
        code = ("print(f'{len(df)} rows, {len(df.columns)} columns: ' + ', '.join(df.columns))\n"
                "nums = df.select_dtypes('number')\n"
                "if len(nums.columns):\n    print(nums.describe().round(2).to_string())\n")
    printed, chart, env = _run(code, df)
    check = None
    if kind == "chart" and chart is not None and env.get("_plotted") is not None:   # 📊 feature 72: the chart must match the table
        want = list(df.groupby(x, sort=False)[y].sum()) if x else list(df[y].dropna())  # (worked out again, separately from the drawing)
        if env.get("_pie"):
            tot = sum(want) or 1
            want = [v / tot for v in want]
        got = env["_plotted"]
        same = len(got) == len(want) and all(abs(float(a) - float(b)) <= 1e-6 * max(1, abs(float(b))) for a, b in zip(sorted(got), sorted(want)))
        check = {"ok": same, "points": len(got), "want": len(want)}
    dups = int(df.duplicated().sum())
    if dups and kind != "clean":
        printed += "\n(Note: the file has %d duplicate row%s, which %s counted. Say \"clean up duplicates\" to remove them.)" % (
            dups, "s" if dups > 1 else "", "were" if dups > 1 else "was")
    out = {"answer": printed, "code": "import pandas as pd\ndf = pd.read_%s(%r)\n" % ("excel" if name.lower().endswith(".xlsx") else "csv", name) + code,
           "chart": chart, "file": None, "kind": kind, "rows": len(df), "columns": list(df.columns), "chart_check": check}
    if kind == "clean":
        buf = io.StringIO()
        env["df"].to_csv(buf, index=False)
        out["file"] = (re.sub(r"\.\w+$", "", name) + "-clean.csv", buf.getvalue().encode())
    return out
