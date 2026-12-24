"""Makers where the AI writes and Python checks (features 127, 109, 208, 243, 253, 290, 291, 366, 367, 368, 370, 371, 372).

Each maker has: a pattern that spots the request, a JSON schema the AI must fill (llama.cpp's grammar keeps it to that
shape), and a Python function that checks the answer and turns it into the reply (tables, pictures, files, artifacts).
"""
import ast
import csv
import html
import io
import json
import math
import re

S = lambda **props: {"type": "object", "properties": props, "required": list(props)}
STR, INT, NUM = {"type": "string"}, {"type": "integer"}, {"type": "number"}
ARR = lambda item, lo=1, hi=12: {"type": "array", "items": item, "minItems": lo, "maxItems": hi}


def _cut(t, n):
    t = " ".join(str(t).split())
    return t if len(t) <= n else t[:n].rsplit(" ", 1)[0] + "…"


# ---------------------------------------------------------------- 🆚 compare options (feature 243)
COMPARE = re.compile(r"^\s*(?:please\s+)?(?:compare\s+(.{2,60}?)\s+(?:and|vs\.?|versus|with|or)\s+(.{2,60}?)(?:\s+(?:and|vs\.?|or)\s+(.{2,60}?))?"
                     r"|(.{2,60}?)\s+(?:vs\.?|versus)\s+(.{2,60}?)|pros\s+and\s+cons\s+of\s+(.{2,60}?)\s+(?:and|vs\.?|versus|or)\s+(.{2,60}?))\s*[?.!]?\s*$", re.I)


def compare_options(q):
    m = COMPARE.match(q or "")
    if not m:
        return None
    names = [g.strip(" ,") for g in m.groups() if g]
    return names if 2 <= len(names) <= 3 else None


COMPARE_SCHEMA = S(options=ARR(S(name=STR, pros=ARR(STR, 2, 4), cons=ARR(STR, 2, 4), best_for=STR), 2, 3), verdict=STR)


def compare_reply(names, data):
    opts = data["options"]
    got = {o["name"].lower() for o in opts}
    missing = [n for n in names if not any(n.lower() in g or g in n.lower() for g in got)]
    rows = "\n".join("| **%s** | %s | %s | %s |" % (_cut(o["name"], 40), "<br>".join("✅ " + _cut(p, 120) for p in o["pros"]),
                                                   "<br>".join("⚠️ " + _cut(c, 120) for c in o["cons"]), _cut(o["best_for"], 120)) for o in opts)
    text = "🆚 **%s**\n\n| Option | Pros | Cons | Best for |\n|---|---|---|---|\n%s\n\n**In short:** %s" % (" vs ".join(names), rows, data["verdict"].strip())
    if missing:
        text += "\n\n*(It left out %s, so the table doesn't cover it.)*" % ", ".join(missing)
    return text + "\n\n*Written by a small AI: check any fact you'll rely on.*"


# ---------------------------------------------------------------- 🧮 estimates with a range (features 253, 109)
ESTIMATE = re.compile(r"^\s*(?:please\s+)?((?:estimate|roughly\s+how\s+many|about\s+how\s+many|fermi\s+estimate\s+(?:of|for)?)\b\s*:?\s*.{5,200})$", re.I)
ESTIMATE_SCHEMA = S(steps=ARR(S(what=STR, op={"enum": ["start", "times", "divided by"]}, value=NUM, unit=STR), 2, 6), answer_unit=STR)


def estimate_ok(question, data):
    """A "how many" estimate below 1, or a chain that isn't positive, is nonsense: try again."""
    try:
        total = None
        for st in data["steps"]:
            v = float(st["value"])
            if v <= 0:
                return False
            total = v if total is None else total * v if st["op"] in ("times", "start") else total / v
        return total is not None and (total >= 1 or not re.search(r"\bhow\s+many\b|\bnumber\s+of\b", question, re.I))
    except (KeyError, TypeError, ValueError, ZeroDivisionError):
        return False


def estimate_reply(question, data):
    """Python does the arithmetic of the AI's assumptions, and gives a range (estimates like this are often off by 3×)."""
    total, lines = None, []
    for i, st in enumerate(data["steps"]):
        v = float(st["value"])
        if v <= 0 or not math.isfinite(v):
            return None
        if total is None or st["op"] == "start":
            total = v if total is None else total
            lines.append("%d. %s: **%s**" % (i + 1, st["what"].strip(), (_num(v) + " " + st["unit"]).strip()))
            if i and st["op"] == "start":
                total *= v
        elif st["op"] == "times":
            total *= v
            lines.append("%d. × %s: **%s**" % (i + 1, st["what"].strip(), (_num(v) + " " + st["unit"]).strip()))
        else:
            total /= v
            lines.append("%d. ÷ %s: **%s**" % (i + 1, st["what"].strip(), (_num(v) + " " + st["unit"]).strip()))
    lo, hi = total / 3, total * 3
    return ("🧮 **Estimate: about %s %s** (likely between %s and %s)\n\nThe assumptions:\n%s\n\n*The AI chose the assumptions; Python did the "
            "arithmetic, so the sums are right, but small AIs are bad at real-world sizes and numbers: **check each assumption**. With good "
            "assumptions, an estimate like this is usually within about 3 times the real answer, so the range is 3 times either way.*") % (_num(total, 2), data["answer_unit"], _num(lo, 1), _num(hi, 1), "\n".join(lines))


def _num(x, sig=3):
    if x == 0:
        return "0"
    if abs(x) >= 1e9:
        return "%s billion" % _num(x / 1e9, sig)
    if abs(x) >= 1e6:
        return "%s million" % _num(x / 1e6, sig)
    d = max(0, sig - 1 - int(math.floor(math.log10(abs(x)))))
    r = round(x, d)
    return "{:,.{p}f}".format(r, p=d if r != int(r) else 0)


# ---------------------------------------------------------------- 🧠 mind maps and flowcharts, drawn exactly (features 291, 127)
MINDMAP = re.compile(r"^\s*(?:please\s+)?(?:make|draw|create)\s+(?:me\s+)?(?:a\s+)?mind\s*-?\s*map\s+(?:of|about|for|on)\s+(.{2,100}?)\s*[.!?]?\s*$", re.I)
FLOWCHART = re.compile(r"^\s*(?:please\s+)?(?:make|draw|create)\s+(?:me\s+)?(?:a\s+)?flow\s*-?\s*chart\s+(?:of|about|for|on|showing)\s+(.{2,120}?)\s*[.!?]?\s*$", re.I)
MINDMAP_SCHEMA = S(center=STR, branches=ARR(S(name=STR, leaves=ARR(STR, 1, 4)), 3, 6))
FLOW_SCHEMA = S(steps=ARR(S(text=STR, kind={"enum": ["start", "step", "decision", "end"]}, if_no_go_to={"type": "integer", "minimum": 0}), 3, 9))


def _plt():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    return plt


def _wrap(t, n=16):
    words, lines, cur = str(t).split(), [], ""
    for w in words:
        if len(cur) + len(w) + 1 > n and cur:
            lines.append(cur)
            cur = w
        else:
            cur = (cur + " " + w).strip()
    lines.append(cur)
    return "\n".join(lines[:4])


def mindmap_png(data):
    plt = _plt()
    COLORS = ["#0891b2", "#7c3aed", "#16a34a", "#ea580c", "#db2777", "#ca8a04"]
    fig, ax = plt.subplots(figsize=(9, 7), dpi=110)
    ax.set_xlim(-1.6, 1.6)
    ax.set_ylim(-1.3, 1.3)
    ax.axis("off")
    ax.text(0, 0, _wrap(data["center"], 14), ha="center", va="center", fontsize=13, fontweight="bold",
            bbox=dict(boxstyle="round,pad=0.6", fc="#0f172a", ec="#0f172a"), color="white", zorder=5)
    bs = data["branches"]
    for i, b in enumerate(bs):
        a = 2 * math.pi * i / len(bs) + math.pi / 2
        x, y = 0.75 * math.cos(a), 0.62 * math.sin(a)
        c = COLORS[i % len(COLORS)]
        ax.plot([0, x], [0, y], color=c, linewidth=3, zorder=1)
        ax.text(x, y, _wrap(b["name"], 14), ha="center", va="center", fontsize=10.5, fontweight="bold", color="white",
                bbox=dict(boxstyle="round,pad=0.4", fc=c, ec=c), zorder=4)
        n = len(b["leaves"])
        for j, leaf in enumerate(b["leaves"]):
            la = a + (j - (n - 1) / 2) * 0.32
            lx, ly = 1.28 * math.cos(la), 1.05 * math.sin(la)
            ax.plot([x, lx], [y, ly], color=c, linewidth=1.3, alpha=0.7, zorder=1)
            ax.text(lx, ly, _wrap(leaf, 16), ha="center", va="center", fontsize=8.5,
                    bbox=dict(boxstyle="round,pad=0.3", fc="white", ec=c), zorder=3)
    buf = io.BytesIO()
    fig.tight_layout()
    fig.savefig(buf, format="png")
    plt.close(fig)
    return buf.getvalue()


def flowchart_png(data):
    """Boxes top to bottom; a decision's "no" goes to the step it names, drawn on the right."""
    plt = _plt()
    steps = data["steps"]
    n = len(steps)
    fig, ax = plt.subplots(figsize=(7, 1.35 * n + 0.5), dpi=110)
    ax.set_xlim(-2.2, 2.6)
    ax.set_ylim(-n + 0.3, 0.8)
    ax.axis("off")
    style = {"start": ("round,pad=0.5", "#16a34a"), "end": ("round,pad=0.5", "#dc2626"), "step": ("square,pad=0.5", "#0891b2"),
             "decision": ("darrow,pad=0.4", "#ca8a04")}
    for i, st in enumerate(steps):
        bs, c = style.get(st["kind"], style["step"])
        label = _wrap(st["text"], 26) + ("?" if st["kind"] == "decision" and not st["text"].strip().endswith("?") else "")
        ax.text(0, -i, label, ha="center", va="center", fontsize=9.5, color="white", fontweight="bold",
                bbox=dict(boxstyle=bs, fc=c, ec=c), zorder=3)
        if i < n - 1 and st["kind"] != "end":
            ax.annotate("", xy=(0, -i - 0.62), xytext=(0, -i - 0.38), arrowprops=dict(arrowstyle="-|>", color="#334155", lw=1.4))
            if st["kind"] == "decision":
                ax.text(0.12, -i - 0.5, "yes", fontsize=8, color="#16a34a", fontweight="bold")
        if st["kind"] == "decision":
            t = st.get("if_no_go_to")
            if isinstance(t, int) and 0 <= t < n and t != i:
                ax.annotate("", xy=(1.25, -t), xytext=(1.25, -i), arrowprops=dict(arrowstyle="-|>", color="#dc2626", lw=1.4,
                                                                               connectionstyle="arc3,rad=-0.35"))
                ax.text(1.75, -(i + t) / 2, "no", fontsize=8, color="#dc2626", fontweight="bold")
    buf = io.BytesIO()
    fig.tight_layout()
    fig.savefig(buf, format="png")
    plt.close(fig)
    return buf.getvalue()


def fix_flow(data):
    """Python tidies the AI's flowchart: it must start with a start and end with an end; a "no" must point at a real step."""
    steps = data["steps"]
    if steps[0]["kind"] != "start":
        for s in steps:                                     # (every step moves down one, so the "no" targets move too)
            if s["kind"] == "decision" and isinstance(s.get("if_no_go_to"), int):
                s["if_no_go_to"] += 1
        steps.insert(0, {"text": "Start", "kind": "start", "if_no_go_to": 0})
    if steps[-1]["kind"] != "end":
        steps.append({"text": "End", "kind": "end", "if_no_go_to": 0})
    for i, s in enumerate(steps):                           # (inserting "Start" moved every step down one)
        if s["kind"] == "decision" and not (0 <= s.get("if_no_go_to", -1) < len(steps)) or s.get("if_no_go_to") == i:
            s["if_no_go_to"] = max(0, i - 1)
    return data


# ---------------------------------------------------------------- 🎬 YouTube helpers (features 370, 371, 372)
VIDEO_DESC = re.compile(r"\b(?:youtube\s+)?(?:description|tags)\b.{0,40}\b(?:video|youtube|short)s?\b.*?(?:about|on|for)\s+(.{3,150})$|"
                        r"\b(?:description|tags)\s+for\s+(?:my\s+)?(?:youtube\s+)?(?:video|short)\s*:?\s*(.{3,150})$", re.I)
THUMB = re.compile(r"\bthumbnail\s+(?:text|title|words?)\s+(?:ideas?\s+)?(?:for|about)\s+(?:my\s+)?(?:video\s+)?(?:about\s+|on\s+)?(.{3,150})$", re.I)
SCRIPT = re.compile(r"\b(?:write|make)\s+(?:me\s+)?(?:a\s+)?(?:youtube\s+|video\s+)?script\s+(?:for|about)\s+(?:my\s+)?(?:a\s+)?(?:youtube\s+)?(?:video\s+)?(?:about\s+|on\s+)?(.{3,150}?)"
                    r"(?:\s*,?\s*(?:about|for|that'?s|around)?\s*(\d{1,2})\s*(?:-\s*)?min(?:ute)?s?(?:\s+long)?)?\s*[.!?]?$", re.I)
VIDEO_SCHEMA = S(titles=ARR(STR, 3, 3), description=STR, tags=ARR(STR, 8, 25))
THUMB_SCHEMA = S(ideas=ARR(S(text=STR, why=STR), 5, 6))
SCRIPT_SCHEMA = S(hook=STR, sections=ARR(S(heading=STR, lines=STR), 2, 7), outro=STR)


def video_reply(topic, data):
    """YouTube's limits, checked by Python: title 100 characters, description 5,000, all tags together 500."""
    tags, seen = [], set()
    for t in data["tags"]:
        t = re.sub(r"[<>#,]", "", " ".join(t.split())).strip()[:30]
        if t and t.lower() not in seen:
            seen.add(t.lower())
            tags.append(t)
    kept, total = [], 0
    for t in tags:
        cost = len(t) + (2 if " " in t else 0) + (1 if kept else 0)   # (YouTube counts quotes around tags with spaces, and the commas)
        if total + cost <= 500:
            kept.append(t)
            total += cost
    titles = [_cut(t.strip().strip('"'), 100) for t in data["titles"]]
    desc = data["description"].strip()[:5000]
    return ("🎬 **For your video about %s**\n\n**Title ideas** (under 100 characters):\n%s\n\n**Description** (%d of 5,000 characters):\n\n%s\n\n"
            "**Tags** (%d tags, %d of YouTube's 500 characters):\n`%s`\n\n*Python checked YouTube's limits and removed repeated tags. Make sure the "
            "description only promises what's really in the video.*") % (topic, "\n".join("%d. %s *(%d)*" % (i + 1, t, len(t)) for i, t in enumerate(titles)),
                                                                          len(desc), desc, len(kept), total, ", ".join(kept))


def thumb_reply(topic, data):
    good, long_ = [], []
    for x in data["ideas"]:
        t = x["text"].strip().strip('"')
        (good if len(t.split()) <= 5 and len(t) <= 32 else long_).append((t, x["why"].strip()))
    lines = ["%d. **%s** (%d word%s): %s" % (i + 1, t.upper(), len(t.split()), "" if len(t.split()) == 1 else "s", why) for i, (t, why) in enumerate(good)]
    text = "🖼️ **Thumbnail text ideas for: %s**\n\n%s" % (topic, "\n".join(lines) if lines else "None were short enough.")
    if long_:
        text += "\n\n*Python left out %d idea%s with more than 5 words: thumbnail text has to read in a second, even on a phone.*" % (len(long_), "" if len(long_) == 1 else "s")
    return text


def script_reply(topic, minutes, data):
    """Python times the script at a speaking pace of about 150 words a minute."""
    parts = [("🎣 Hook", data["hook"])] + [(s["heading"], s["lines"]) for s in data["sections"]] + [("👋 Outro", data["outro"])]
    words = sum(len(t.split()) for _, t in parts)
    secs = words / 150 * 60
    body = "\n\n".join("**%s**\n%s" % (h.strip(), t.strip()) for h, t in parts)
    note = "*Python's timing: %d words, about %d:%02d spoken (at about 150 words a minute).*" % (words, secs // 60, secs % 60)
    if minutes:
        off = secs / 60 - minutes
        if abs(off) > max(0.75, minutes * 0.25):
            note += " That's %s than the %d minutes you asked for, so %s." % ("shorter" if off < 0 else "longer", minutes, "add a section or more detail" if off < 0 else "cut a section")
    return "🎬 **Script: %s**\n\n%s\n\n%s" % (topic, body, note)


# ---------------------------------------------------------------- 📝 quizzes and flashcards you can use (features 366, 367, 290, 208)
QUIZ = re.compile(r"\b(?:make|create|give)\s+(?:me\s+)?(?:a\s+)?(?:(\d{1,2})[- ]question\s+)?quiz\s+(?:about|on|for)\s+(.{2,120}?)(?:\s+with\s+(\d{1,2})\s+questions)?\s*[.!?]?$", re.I)
CARDS = re.compile(r"\b(?:make|create|give)\s+(?:me\s+)?(?:(\d{1,2})\s+)?flash\s*-?\s*cards?\s+(?:about|on|for)\s+(.{2,120}?)\s*[.!?]?$", re.I)
FROM_CHAT = re.compile(r"\b(?:turn|make)\s+(?:this|the|our)\s+chat\s+into\s+(notes|flash\s*-?\s*cards?)\b|\b(notes|flash\s*-?\s*cards?)\s+from\s+(?:this|the|our)\s+chat\b", re.I)
QUIZ_SCHEMA = S(title=STR, questions=ARR(S(question=STR, choices=ARR(STR, 4, 4), answer=INT, why=STR), 3, 15))
CARDS_SCHEMA = S(title=STR, cards=ARR(S(front=STR, back=STR), 4, 25))
NOTES_SCHEMA = S(title=STR, sections=ARR(S(heading=STR, points=ARR(STR, 1, 6)), 1, 8))


def check_quiz(data):
    """Each question needs 4 different choices and a real answer number. Bad ones are left out, not guessed."""
    good = []
    for x in data["questions"]:
        ch = [c.strip() for c in x["choices"]]
        if len({c.lower() for c in ch}) == 4 and 0 <= x["answer"] <= 3 and x["question"].strip():
            good.append(dict(x, choices=ch))
        elif len({c.lower() for c in ch}) == 4 and 1 <= x["answer"] <= 4:   # (counted from 1)
            good.append(dict(x, choices=ch, answer=x["answer"] - 1))
    return good


def quiz_html(title, qs):
    data = json.dumps([{"q": x["question"], "c": x["choices"], "a": x["answer"], "w": x["why"]} for x in qs])
    return """<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>%s</title><style>
body{font-family:system-ui,sans-serif;max-width:640px;margin:0 auto;padding:16px;background:#f8fafc;color:#0f172a}h1{font-size:20px}
.q{background:#fff;border:1px solid #e2e8f0;border-radius:12px;padding:12px 14px;margin:12px 0}.q b{display:block;margin-bottom:8px}
button.c{display:block;width:100%%;text-align:left;margin:5px 0;padding:9px 12px;border:1px solid #cbd5e1;border-radius:9px;background:#fff;font-size:15px;cursor:pointer}
button.c.right{background:#dcfce7;border-color:#16a34a}button.c.wrong{background:#fee2e2;border-color:#dc2626}.why{font-size:14px;color:#475569;margin-top:6px}
#score{font-weight:700;font-size:18px;margin:16px 0}</style></head><body><h1>📝 %s</h1><div id="qs"></div><div id="score"></div><script>
const Q=%s;let done=0,right=0;const box=document.getElementById('qs');
Q.forEach((x,i)=>{const d=document.createElement('div');d.className='q';const b=document.createElement('b');b.textContent=(i+1)+'. '+x.q;d.appendChild(b);
x.c.forEach((c,k)=>{const btn=document.createElement('button');btn.className='c';btn.textContent=String.fromCharCode(65+k)+') '+c;
btn.onclick=()=>{if(d.dataset.done)return;d.dataset.done=1;done++;if(k===x.a){right++;btn.classList.add('right')}else{btn.classList.add('wrong');d.querySelectorAll('button')[x.a].classList.add('right')}
const w=document.createElement('div');w.className='why';w.textContent=(k===x.a?'✅ ':'❌ ')+x.w;d.appendChild(w);
document.getElementById('score').textContent=done===Q.length?'🏁 You got '+right+' out of '+Q.length+'!':'Score so far: '+right+' / '+done;if(done===Q.length){try{parent.postMessage({piQuiz:document.title,score:right,of:Q.length},'*')}catch(e){}}};d.appendChild(btn);});box.appendChild(d);});
</script></body></html>""" % (html.escape(title), html.escape(title), data.replace("</", "<\\/"))


def quiz_reply(topic, data):
    qs = check_quiz(data)
    if len(qs) < 3:
        return None
    dropped = len(data["questions"]) - len(qs)
    text = "📝 **Quiz: %s** (%d questions). Press **▶ Open** to take it: it marks each answer and keeps score.\n\n```html\n%s\n```" % (
        data["title"].strip() or topic, len(qs), quiz_html(data["title"].strip() or topic, qs))
    if dropped:
        text += "\n\n*Python left out %d question%s that didn't have 4 different choices or a real answer.*" % (dropped, "" if dropped == 1 else "s")
    return text + "\n\n*The questions were written by a small AI, so check any answer that looks wrong.*"


def cards_html(title, cards):
    data = json.dumps([{"f": c["front"], "b": c["back"]} for c in cards])
    return """<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>%s</title><style>
body{font-family:system-ui,sans-serif;max-width:560px;margin:0 auto;padding:16px;background:#f8fafc;color:#0f172a;text-align:center}
.card{height:220px;margin:16px 0;perspective:900px;cursor:pointer}.in{position:relative;width:100%%;height:100%%;transition:transform .5s;transform-style:preserve-3d}
.card.flip .in{transform:rotateY(180deg)}.side{position:absolute;inset:0;display:flex;align-items:center;justify-content:center;padding:18px;border-radius:16px;
backface-visibility:hidden;font-size:19px;box-shadow:0 4px 18px rgba(0,0,0,.12)}.front{background:#fff}.back{background:#0891b2;color:#fff;transform:rotateY(180deg)}
button{padding:9px 16px;margin:4px;border-radius:9px;border:1px solid #cbd5e1;background:#fff;font-size:15px;cursor:pointer}</style></head><body>
<h2>🃏 %s</h2><p id="n"></p><div class="card" id="c"><div class="in"><div class="side front" id="f"></div><div class="side back" id="b"></div></div></div>
<button id="p">◀ Back</button><button id="s">🔀 Shuffle</button><button id="x">Next ▶</button><p style="color:#64748b;font-size:13px">Tap the card to flip it.</p><script>
let C=%s,i=0;const show=()=>{document.getElementById('c').classList.remove('flip');document.getElementById('f').textContent=C[i].f;document.getElementById('b').textContent=C[i].b;
document.getElementById('n').textContent='Card '+(i+1)+' of '+C.length;};document.getElementById('c').onclick=()=>document.getElementById('c').classList.toggle('flip');
document.getElementById('x').onclick=()=>{i=(i+1)%%C.length;show()};document.getElementById('p').onclick=()=>{i=(i-1+C.length)%%C.length;show()};
document.getElementById('s').onclick=()=>{C=C.map(v=>[Math.random(),v]).sort((a,b)=>a[0]-b[0]).map(v=>v[1]);i=0;show()};show();</script></body></html>""" % (
        html.escape(title), html.escape(title), data.replace("</", "<\\/"))


def cards_csv(cards):
    """Front,back: Anki and Quizlet can both import this."""
    buf = io.StringIO()
    w = csv.writer(buf)
    for c in cards:
        w.writerow([c["front"].strip(), c["back"].strip()])
    return buf.getvalue().encode("utf-8")


def clean_cards(data):
    """No repeated fronts, and no repeated answers (a small AI sometimes gives five cards the same back)."""
    seen, backs, out = set(), set(), []
    for c in data["cards"]:
        f, b = " ".join(c["front"].split()), " ".join(c["back"].split())
        if f and b and f.lower() not in seen and b.lower() not in backs and f.lower() != b.lower():
            seen.add(f.lower())
            backs.add(b.lower())
            out.append({"front": f, "back": b})
    return out


def notes_markdown(data):
    return "# %s\n\n%s" % (data["title"].strip(), "\n\n".join("## %s\n%s" % (s["heading"].strip(), "\n".join("- " + p.strip() for p in s["points"]))
                                                            for s in data["sections"]))


# ---------------------------------------------------------------- 🧑‍🏫 lesson plans whose minutes add up (feature 368)
LESSON = re.compile(r"\b(?:make|write|create|plan)\s+(?:me\s+)?(?:a\s+)?lesson\s*(?:plan)?\s+(?:about|on|for)\s+(.{2,120}?)(?:\s*,?\s*(?:for|in|that'?s)?\s*(\d{1,3})\s*min(?:ute)?s?(?:\s+long)?)?\s*[.!?]?$", re.I)
LESSON_SCHEMA = S(title=STR, objectives=ARR(STR, 2, 4), parts=ARR(S(name=STR, minutes=INT, activity=STR), 3, 8), materials=ARR(STR, 1, 8))


def lesson_reply(topic, minutes, data):
    parts = [p for p in data["parts"] if p["minutes"] > 0] or data["parts"]
    total = sum(max(1, p["minutes"]) for p in parts)
    note = ""
    if minutes and total != minutes:                         # Python makes the timings add up to the lesson's length
        scaled = [max(1, round(p["minutes"] * minutes / total)) for p in parts]
        scaled[-1] += minutes - sum(scaled)
        if scaled[-1] < 1:
            scaled[-1], scaled[0] = 1, scaled[0] - (1 - scaled[-1])
        note = "\n\n*The AI's timings added up to %d minutes, so Python scaled them to your %d.*" % (total, minutes)
        for p, m in zip(parts, scaled):
            p["minutes"] = m
        total = minutes
    t, rows = 0, []
    for p in parts:
        rows.append("| %d–%d min | **%s** | %s |" % (t, t + p["minutes"], _cut(p["name"], 40), _cut(p["activity"], 200)))
        t += p["minutes"]
    return ("🧑‍🏫 **Lesson plan: %s** (%d minutes)\n\n**By the end, students can:**\n%s\n\n| Time | Part | What happens |\n|---|---|---|\n%s\n\n"
            "**You'll need:** %s%s") % (data["title"].strip() or topic, total, "\n".join("- " + o.strip() for o in data["objectives"]), "\n".join(rows),
                                         ", ".join(m.strip() for m in data["materials"]), note)


# ---------------------------------------------------------------- 📄 worksheets with an answer key (feature 365)
WORKSHEET = re.compile(r"\b(?:make|create|give)\s+(?:me\s+)?(?:a\s+)?(?:(\d{1,2})[- ]question\s+)?worksheet\s+(?:about|on|for|with)\s+(.{2,100}?)"
                       r"(?:\s+with\s+(\d{1,2})\s+(?:questions|problems))?(?:\s+(?:with|and)\s+(?:an\s+)?answer\s+key)?\s*[.!?]?$", re.I)
WORKSHEET_SCHEMA = S(title=STR, questions=ARR(S(question=STR, answer=STR), 3, 20))
ARITH = {"addition": "+", "adding": "+", "subtraction": "-", "subtracting": "-", "multiplication": "×", "times tables": "×",
         "multiplying": "×", "division": "÷", "dividing": "÷"}


def arithmetic_sheet(topic, n, seed=None):
    """Arithmetic worksheets need no AI: Python makes the problems and the exact answers."""
    import random
    t = topic.lower()
    op = next((v for k, v in ARITH.items() if k in t), None)
    if not op:
        return None
    rnd = random.Random(seed)
    big = bool(re.search(r"\b(?:hard|big|two[- ]digit|2[- ]digit|large)\b", t))
    qs = []
    while len(qs) < n:
        a, b = (rnd.randint(10, 99), rnd.randint(10, 99)) if big else (rnd.randint(2, 12), rnd.randint(2, 12))
        if op == "+":
            q, ans = "%d + %d" % (a, b), a + b
        elif op == "-":
            a, b = max(a, b), min(a, b)
            q, ans = "%d − %d" % (a, b), a - b
        elif op == "×":
            q, ans = "%d × %d" % (a, b), a * b
        else:
            q, ans = "%d ÷ %d" % (a * b, b), a                 # (always divides exactly)
        if q not in [x["question"] for x in qs]:
            qs.append({"question": q + " = ____", "answer": str(ans)})
    return {"title": topic[:1].upper() + topic[1:] + " worksheet", "questions": qs}


def worksheet_markdown(data, with_key=True):
    out = ["# %s" % data["title"], "", "Name: ______________________   Date: ____________", ""]
    out += ["%d. %s" % (i, q["question"]) + ("" if "____" in q["question"] else "\n\n   ______________________________") for i, q in enumerate(data["questions"], 1)]
    if with_key:
        out += ["", "## Answer key", ""] + ["%d. %s" % (i, q["answer"]) for i, q in enumerate(data["questions"], 1)]
    return "\n".join(out)


def check_worksheet(data):
    qs = [q for q in data["questions"] if q["question"].strip() and q["answer"].strip()]
    seen, out = set(), []
    for q in qs:
        k = q["question"].strip().lower()
        if k not in seen:
            seen.add(k)
            out.append({"question": " ".join(q["question"].split()), "answer": " ".join(q["answer"].split())})
    if len(out) < 3:
        raise ValueError("too few questions")
    return dict(data, questions=out)


# ---------------------------------------------------------------- 📚 stories with chapters (feature 369)
STORY = re.compile(r"\b(?:write|make|create|tell)\s+(?:me\s+)?an?\s+(?:short\s+|long\s+)?story\s+(?:about|on|where|with)\s+(.{3,160}?)"
                   r"(?:\s+(?:in|with)\s+(\d)\s+chapters)?\s*[.!?]?$", re.I)
STORY_SCHEMA = S(title=STR, chapters=ARR(S(title=STR, text=STR), 2, 6))


def story_reply(topic, wanted, data):
    chs = [c for c in data["chapters"] if c["text"].strip()]
    if len(chs) < 2:
        raise ValueError("too few chapters")
    words = sum(len(c["text"].split()) for c in chs)
    toc = "\n".join("%d. %s" % (i, c["title"].strip()) for i, c in enumerate(chs, 1))
    body = "\n\n".join("## Chapter %d: %s\n\n%s" % (i, c["title"].strip(), c["text"].strip()) for i, c in enumerate(chs, 1))
    note = ("" if not wanted or wanted == len(chs) else "\n\n*(You asked for %d chapters; it wrote %d.)*" % (wanted, len(chs)))
    return "📚 **%s**: %d chapters, %s words (about %d minutes to read)\n\n**Chapters:**\n%s\n\n%s%s" % (
        data["title"].strip(), len(chs), format(words, ","), max(1, round(words / 200)), toc, body, note)


# ---------------------------------------------------------------- 🧩 logic puzzles: the AI writes the rules, Python tries every answer (feature 244)
LOGIC = re.compile(r"\blogic\s+puzzle\b|\beach\s+(?:\w+\s+){0,3}(?:a\s+)?different\b|\b(?:each|every)\s+(?:one|person|friend|kid|child)\s+(?:has|have|owns?|likes?|plays?|wears?|chose|picked)\b", re.I)
LOGIC_SCHEMA = S(people=ARR(STR, 2, 6), categories=ARR(S(name=STR, values=ARR(STR, 2, 6)), 1, 4), rules=ARR(STR, 1, 14))


def _rule_ok(tree, cats, people):
    """Only simple, safe rules: pet('Ann') == 'cat', not, and, or, !=, <, >, abs(), + and - (for positions)."""
    ok = (ast.Expression, ast.BoolOp, ast.And, ast.Or, ast.UnaryOp, ast.Not, ast.USub, ast.Compare, ast.Eq, ast.NotEq, ast.Lt, ast.Gt, ast.LtE, ast.GtE,
          ast.Call, ast.Name, ast.Constant, ast.Load, ast.BinOp, ast.Add, ast.Sub)
    for n in ast.walk(tree):
        if not isinstance(n, ok):
            return False
        if isinstance(n, ast.Name) and n.id not in cats and n.id != "abs":
            return False
        if isinstance(n, ast.Call) and (not isinstance(n.func, ast.Name) or n.keywords or len(n.args) != 1):
            return False
    return True


def solve_logic(data, limit=3_000_000):
    """Every arrangement is tried. Returns (solutions (up to 2), rules Python couldn't read, how many were tried)."""
    import itertools
    people = [p.strip() for p in data["people"] if p.strip()]
    cats = {}
    for c in data["categories"]:
        name = re.sub(r"\W", "_", c["name"].strip().lower()) or "thing"
        vals = [v.strip() for v in c["values"] if v.strip()]
        if len(vals) == len(people):
            cats[name] = vals
    if not cats or len(set(people)) != len(people):
        raise ValueError("the puzzle's people and choices don't line up")
    size = 1
    for v in cats.values():
        size *= math.factorial(len(v))
    if size > limit:
        raise ValueError("too many possibilities to try (%s)" % format(size, ","))
    rules, bad = [], []
    for r in data["rules"]:
        expr = re.sub(r"\b(\w+)\s*\(\s*['\"]?([^'\")]+?)['\"]?\s*\)", lambda m: "%s(%r)" % (re.sub(r"\W", "_", m.group(1).lower()), m.group(2).strip()), r.strip())
        for k in list(cats):                                     # ("Pet('Ann')" or "pet(Ann)" both work)
            expr = re.sub(r"\b%s\b" % re.escape(k), k, expr, flags=re.I)
        try:
            tree = ast.parse(expr, mode="eval")
        except SyntaxError:
            bad.append(r)
            continue
        if not _rule_ok(tree, cats, people):
            bad.append(r)
            continue
        rules.append((r, compile(tree, "<rule>", "eval")))
    sols, tried = [], 0
    names = list(cats)
    for combo in itertools.product(*(itertools.permutations(cats[k]) for k in names)):
        tried += 1
        table = {k: dict(zip(people, perm)) for k, perm in zip(names, combo)}
        env = {k: (lambda d: (lambda who: d.get(who, d.get(str(who).strip().title()))))(table[k]) for k in names}
        env["abs"] = abs
        try:
            if all(eval(code, {"__builtins__": {}}, env) for _, code in rules):
                sols.append(table)
                if len(sols) > 1:
                    break
        except Exception:
            continue
    return sols, bad, tried


def logic_reply(data, sols, bad, tried):
    people = [p.strip() for p in data["people"] if p.strip()]
    rules = "\n".join("- `%s`" % r for r in data["rules"])
    head = "🧩 **Logic puzzle.** The AI turned it into %d rules, and Python tried all %s possible answers.\n\n**The rules it used** (check they match the puzzle):\n%s" % (
        len(data["rules"]), format(tried, ","), rules)
    if bad:
        head += "\n\n⚠️ Python couldn't read %s, so %s: %s" % ("1 rule" if len(bad) == 1 else "%d rules" % len(bad), "it wasn't used" if len(bad) == 1 else "they weren't used",
                                                            "; ".join("`%s`" % b for b in bad))
    if not sols:
        return head + "\n\n❌ **No answer fits all the rules.** One of the rules is probably written wrong (or the puzzle has no answer)."
    if len(sols) > 1:
        return head + "\n\n🤔 **More than one answer fits**, so a clue is missing or a rule wasn't understood. Here's one of them:\n\n" + _grid(people, sols[0])
    return head + "\n\n✅ **Exactly one answer fits every rule:**\n\n" + _grid(people, sols[0])


def _grid(people, table):
    cats = list(table)
    return "| | %s |\n|---|%s\n%s" % (" | ".join(c.replace("_", " ").title() for c in cats), "---|" * len(cats),
                                     "\n".join("| **%s** | %s |" % (p, " | ".join(table[c][p] for c in cats)) for p in people))


def parse_logic(q):
    """Reads a simple logic puzzle with no AI. The names come before "each", each category comes from "a different <thing>:
    a, b and c", and each clue is one sentence with names and things in it. Returns the solver's data, or None."""
    text = " ".join(q.split())
    m = re.search(r"((?:[A-Z][a-z]+,\s*)*[A-Z][a-z]+,?\s+and\s+[A-Z][a-z]+),?\s+(?:each|all)\b", text)
    if not m:
        return None
    people = re.findall(r"[A-Z][a-z]+", m.group(1))
    cats = []
    for cm in re.finditer(r"different\s+((?:favou?rite\s+)?[a-z]+)\s*(?::|,|\(|\bfrom\b|\bout\s+of\b|\bamong\b)?\s*([^.;()?]+)", text, re.I):
        vals = [re.sub(r"^(?:an?|the|and|or)\s+", "", v.strip(), flags=re.I) for v in re.split(r",\s*(?:and\s+|or\s+)?|\s+(?:and|or)\s+", cm.group(2))]
        vals = [v.rstrip(".") for v in vals if v]
        if len(vals) == len(people):
            cats.append({"name": cm.group(1).split()[-1].lower(), "values": vals})
    if not cats:
        return None
    where = {}
    for c in cats:
        for v in c["values"]:
            where[v.lower()] = c["name"]
    body = text[m.end():]
    rules = []
    for sent in re.split(r"(?<=[.!?])\s+", body):
        if sent.strip().endswith("?") or re.search(r"\bdifferent\b", sent, re.I):
            continue
        neg = bool(re.search(r"\b(?:not|never|no|neither|nor)\b|n[’']t\b", sent, re.I))
        who = [p for p in people if re.search(r"\b%s\b" % p, sent)]
        vals = [v for v in where if re.search(r"\b%ss?\b" % re.escape(v), sent, re.I)]
        vals.sort(key=lambda v: re.search(r"\b%s" % re.escape(v), sent, re.I).start())
        if len(who) == 1 and len(vals) == 1:
            rules.append("%s('%s') %s '%s'" % (where[vals[0]], who[0], "!=" if neg else "==", next(x for c in cats for x in c["values"] if x.lower() == vals[0])))
        elif len(who) == 1 and len(vals) >= 2 and len({where[v] for v in vals}) == 1:     # "Amy doesn't own the dog or the cat"
            real = [next(x for c in cats for x in c["values"] if x.lower() == v) for v in vals]
            cat = where[vals[0]]
            if neg:
                rules += ["%s('%s') != '%s'" % (cat, who[0], v) for v in real]
            else:
                rules.append(" or ".join("%s('%s') == '%s'" % (cat, who[0], v) for v in real))
        elif not who and len(vals) == 2 and where[vals[0]] != where[vals[1]]:
            a_, b_ = [(where[v], next(x for c in cats for x in c["values"] if x.lower() == v)) for v in vals]
            for p in people:
                rules.append("(%s('%s') == '%s') %s (%s('%s') == '%s')" % (a_[0], p, a_[1], "!=" if neg else "==", b_[0], p, b_[1])
                             if not neg else "not (%s('%s') == '%s' and %s('%s') == '%s')" % (a_[0], p, a_[1], b_[0], p, b_[1]))
        elif sent.strip():
            return None                                         # (a clue it can't read: the AI tries instead)
    return {"people": people, "categories": cats, "rules": rules} if rules else None



# ---------------------------------------------------------------- ✉️ emails and letters in your tone (feature 694)
EMAIL = re.compile(r"\b(?:write|draft|compose)\s+(?:me\s+)?an?\s+(?:short\s+|quick\s+|polite\s+|formal\s+|friendly\s+)?(?:email|e-mail|letter|note)\s+(?:to|for)\s+(.{3,200}?)\s*[.!?]?$", re.I)
EMAIL_SCHEMA = S(subject=STR, greeting=STR, paragraphs=ARR(STR, 1, 4), sign_off=STR)


def email_reply(to, data, letter=False):
    paras = [" ".join(p.split()) for p in data["paragraphs"] if p.strip()]
    if not paras:
        raise ValueError("empty")
    subj = " ".join(data["subject"].split())
    notes = []
    if len(subj) > 70:
        subj = _cut(subj, 70)
        notes.append("the subject was cut to 70 characters (long ones get cut off in inboxes)")
    blanks = sorted(set(re.findall(r"\[[^\]]{2,30}\]", " ".join(paras + [data["sign_off"], data["greeting"]]))))
    if blanks:
        notes.append("fill in %s before sending" % ", ".join(blanks))
    words = sum(len(p.split()) for p in paras)
    body = "%s\n\n%s\n\n%s" % (data["greeting"].strip(), "\n\n".join(paras), data["sign_off"].strip())
    to = re.split(r"\s+(?:asking|about|to\s+(?:ask|say|tell|thank)|saying|telling|thanking|for\s+(?:a|an|the|my))\b", to, 1, flags=re.I)[0]
    return ("✉️ **%s to %s** (%d words)%s\n\n%s```text\n%s\n```%s" % (
        "Letter" if letter else "Email", to, words, "" if letter else "", "" if letter else "**Subject:** %s\n\n" % subj, body,
        ("\n\n⚠️ Python noticed: " + "; ".join(notes) + ".") if notes else ""))


# ---------------------------------------------------------------- 🗂️ notes into an essay outline (feature 696)
OUTLINE = re.compile(r"\b(?:turn|make|organi[sz]e)\s+(?:these|my|this|the)\s+notes?\s+into\s+(?:an?\s+)?(?:essay\s+)?outline\b|\bessay\s+outline\s+(?:for|from|about|on)\b", re.I)
OUTLINE_SCHEMA = S(title=STR, thesis=STR, sections=ARR(S(heading=STR, points=ARR(STR, 1, 5)), 2, 6), conclusion=STR)


def outline_markdown(data):
    out = ["# %s" % data["title"].strip(), "", "**Thesis:** %s" % data["thesis"].strip(), ""]
    for i, sec in enumerate(data["sections"], 1):
        out.append("## %s. %s" % (["I", "II", "III", "IV", "V", "VI"][i - 1], sec["heading"].strip()))
        out += ["- %s" % p.strip() for p in sec["points"] if p.strip()]
        out.append("")
    out += ["## Conclusion", data["conclusion"].strip()]
    return "\n".join(out)
