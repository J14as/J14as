#!/usr/bin/env python3
"""Render the GitHub profile README as a stack of animated SVG cards.

    python build_cards.py             animated cards -> cards/, plus README.md
    STATIC=1 python build_cards.py    final frame, no animation -> cards-static/
                                      (open cards-static/preview.html and screenshot it)
    DEMO=1 python build_cards.py      use made-up contribution data (no JSON needed)

Inputs (refreshed daily by .github/workflows/cards.yml):
    data/contributions.json   {"days": [{"date": "2026-01-31", "count": 4}, ...]}
    data/repos.json           [{"name", "description", "language", "stars", "forks", "url"}]
Optional: assets/portrait.jpg|png|webp  ->  shown as a tilting 3D card in the hero.

Needs: pip install fonttools
Everything is self-contained SVG: inline <style> with CSS keyframes, SMIL <animate>,
and Fira Code subset with pyftsubset and embedded as base64 WOFF. That is all an
<img> tag allows.
"""
import base64
import datetime as dt
import html
import json
import math
import os
import random
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
STATIC = os.environ.get("STATIC") == "1"
DEMO = os.environ.get("DEMO") == "1"
OUT = ROOT / ("cards-static" if STATIC else "cards")

# --------------------------------------------------------------------------- config
USERNAME = "J14as"
NAME = "Jayesh Borkar"
TITLE = "Ruby on Rails Developer | AI Engineer"
ABOUT = "Rails developer building scalable apps and AI products."
PORTRAIT = "assets/portrait.jpg"  # optional; .png / .webp also work (put the file there)

# (label, shown text, url)
LINKS = [
    ("LinkedIn", "Jayesh Borkar", "https://www.linkedin.com/in/jayesh-borkar-08657a21b/"),
    ("Email", "jayeshborkar5868@gmail.com", "mailto:jayeshborkar5868@gmail.com"),
    ("RubyGems", "pretty_irb  1K+ downloads", "https://rubygems.org/gems/pretty_irb"),
]

# One card each. `repo` must match the repository name; stars/forks come from data/repos.json.
FEATURED = [
    {"repo": "pretty_irb", "title": "pretty_irb", "lang": "Ruby",
     "about": "Open-source RubyGem with 1K+ downloads that adds syntax highlighting and "
              "cleaner pretty-printed output to the IRB console."},
    {"repo": "krishnai", "title": "KrishnAI", "lang": "Python",
     "about": "AI student guidance platform on Flask, Groq and LLaMA 3.1: a Krishna-inspired "
              "chatbot, daily Gita shlokas, reflection journal and dashboard."},
    {"repo": "digital-visiting-card", "title": "Digital Visiting Card SaaS", "lang": "Ruby",
     "about": "Multi-tenant Rails 8.1 SaaS for digital visiting cards: live preview, dynamic QR "
              "codes linked to vCard profiles and print-ready PDF export."},
]

# Headline numbers from the resume (shown on the ivory strip).
STATS = [("100K+", "records processed\ndaily via Sidekiq"), ("12%→<1%", "failed CRM lead\nsyncs"),
         ("62%→88%", "RSpec coverage on\nLabcorp platform"), ("~40%", "fewer P1 incidents\nquarter over quarter")]

# Palette sampled from the resume PDF: charcoal header, ruby red, ivory stat strip.
P = dict(bg="#0d1117", surface="#17171c", border="#33292e", text="#f7f2ea", muted="#a9a3a3",
         brand="#c8102e", bright="#e3294a", deep="#6e0919", ivory="#f7f2ea", ink="#17171c",
         ruby="#c8102e", empty="#28242b")
FONT_STACK = "'Fira Code SubsetFC','Fira Code',ui-monospace,Menlo,Consolas,monospace"
FONT_URL = ("https://raw.githubusercontent.com/google/fonts/main/ofl/firacode/"
            "FiraCode%5Bwght%5D.ttf")
LANG_COLORS = {"Ruby": "#CC342D", "JavaScript": "#f1e05a", "TypeScript": "#3178c6",
               "Python": "#3572A5", "HTML": "#e34c26", "CSS": "#563d7c", "Shell": "#89e051"}


# --------------------------------------------------------------------------- helpers
def esc(s):
    return html.escape(str(s), quote=True)


def cw(s, size):
    """Width of a string in Fira Code (monospace, 0.6 em per glyph)."""
    return len(str(s)) * size * 0.6


def mix(a, b, t):
    pa = [int(a[i:i + 2], 16) for i in (1, 3, 5)]
    pb = [int(b[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * t):02x}" for x, y in zip(pa, pb))


def wrap(text, n, lines):
    out, cur = [], ""
    for w in text.split():
        if cur and len(cur) + 1 + len(w) > n:
            out.append(cur)
            cur = w
        else:
            cur = f"{cur} {w}".strip()
    out.append(cur)
    if len(out) > lines:
        out = out[:lines]
        out[-1] = out[-1][: n - 3].rstrip() + "..."
    return out


def fmt_date(d):
    return f"{d:%b} {d.day}, {d.year}"


def star_points(cx, cy, r):
    pts = []
    for i in range(10):
        a = -math.pi / 2 + i * math.pi / 5
        rr = r if i % 2 == 0 else r * 0.42
        pts.append(f"{cx + rr * math.cos(a):.1f},{cy + rr * math.sin(a):.1f}")
    return " ".join(pts)


# --------------------------------------------------------------------------- fonts
def font_path():
    p = ROOT / "fonts" / "FiraCode[wght].ttf"
    if not p.exists():
        p.parent.mkdir(exist_ok=True)
        print("downloading Fira Code ...")
        urllib.request.urlretrieve(FONT_URL, p)
    return p


def subset_woff_b64(chars):
    with tempfile.NamedTemporaryFile(suffix=".woff", delete=False) as tmp:
        out = tmp.name
    try:
        subprocess.run(
            [sys.executable, "-m", "fontTools.subset", str(font_path()),
             f"--text={chars}", "--flavor=woff", "--layout-features=kern",
             "--no-hinting", f"--output-file={out}"],
            check=True, stdout=subprocess.DEVNULL)
        return base64.b64encode(Path(out).read_bytes()).decode()
    finally:
        os.unlink(out)


# --------------------------------------------------------------------------- svg card
ANIM_CSS = """
.a{animation-duration:.7s;animation-fill-mode:both;animation-timing-function:cubic-bezier(.2,.7,.2,1)}
.rise{animation-name:rise}
.fade{animation-name:fade}
.grow{animation-name:grow;transform-box:fill-box;transform-origin:50% 100%}
.growx{animation-name:growx;transform-box:fill-box;transform-origin:0 50%}
.pop{animation-name:pop;transform-box:fill-box;transform-origin:50% 50%}
.draw{animation-name:draw;animation-duration:1.2s;stroke-dasharray:415}
.float{animation:float 4s ease-in-out infinite alternate}
.shadow{animation:shadow 4s ease-in-out infinite alternate;transform-box:fill-box;transform-origin:50% 50%}
.skew{animation:skew 3s cubic-bezier(.37,0,.63,1) infinite alternate;transform-box:fill-box;transform-origin:50% 50%}
.narrow{animation:narrow 1.5s cubic-bezier(.37,0,.63,1) infinite alternate;transform-box:fill-box;transform-origin:50% 50%}
.par{animation:par 3s cubic-bezier(.37,0,.63,1) infinite alternate}
.par2{animation:par2 3s cubic-bezier(.37,0,.63,1) infinite alternate}
@keyframes float{from{transform:translateY(-4px)}to{transform:translateY(4px)}}
@keyframes shadow{from{transform:scaleX(1.08);opacity:.4}to{transform:scaleX(.9);opacity:.25}}
@keyframes skew{from{transform:skewY(-3.5deg)}to{transform:skewY(3.5deg)}}
@keyframes narrow{from{transform:scaleX(.93)}to{transform:scaleX(1)}}
@keyframes par{from{transform:translateX(-8px)}to{transform:translateX(8px)}}
@keyframes par2{from{transform:translateX(7px)}to{transform:translateX(-7px)}}
@keyframes rise{from{opacity:0;transform:translateY(10px)}}
@keyframes fade{from{opacity:0}}
@keyframes grow{from{transform:scaleY(0)}}
@keyframes growx{from{transform:scaleX(0)}}
@keyframes pop{from{opacity:0;transform:scale(.6)}}
@keyframes draw{from{stroke-dashoffset:415}}
@media (prefers-reduced-motion:reduce){
.a,.float,.shadow,.skew,.narrow,.par,.par2{animation:none!important}
.smil{display:none}
}
"""


class Card:
    def __init__(self, name, w, h, base, label, surface=None):
        self.surface = surface or P["surface"]
        self.name, self.w, self.h, self.base, self.label = name, w, h, base, label
        self.body, self.defs = [], []
        self.chars = set(" 0123456789")

    def a(self, kind, d=0.0):
        if STATIC or not kind:
            return ""
        return f' class="a {kind}" style="animation-delay:{self.base + d:.2f}s"'

    def el(self, tag, attrs, kind=None, d=0.0, inner=""):
        end = f">{inner}</{tag}>" if inner else "/>"
        self.body.append(f"<{tag} {attrs}{self.a(kind, d)}{end}")

    def text(self, x, y, txt, size=14, bold=False, fill=None, anchor="start",
             kind="rise", d=0.0, ls=None):
        self.chars.update(str(txt))
        extra = f' letter-spacing="{ls}"' if ls else ""
        self.el("text", f'x="{x:.1f}" y="{y}" font-size="{size}" '
                f'font-weight="{700 if bold else 400}" fill="{fill or P["text"]}" '
                f'text-anchor="{anchor}"{extra}', kind, d, esc(txt))

    def smil(self, markup):
        """Raw markup that contains SMIL; dropped in STATIC mode."""
        if not STATIC:
            self.body.append(markup)

    def render(self):
        chars = "".join(sorted(self.chars))
        css = (f"@font-face{{font-family:'Fira Code SubsetFC';font-weight:300 700;"
               f"src:url(data:font/woff;base64,{subset_woff_b64(chars)}) format('woff')}}"
               f"text{{font-family:{FONT_STACK};font-variant-ligatures:none}}")
        if not STATIC:
            css += ANIM_CSS
        w, h = self.w, self.h
        return (
            f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
            f'viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-label="{esc(self.label)}">'
            f"<title>{esc(self.label)}</title><style>{css}</style>"
            f'<defs><clipPath id="clip"><rect width="{w}" height="{h}" rx="18"/></clipPath>'
            f'{"".join(self.defs)}</defs>'
            f'<rect x=".5" y=".5" width="{w - 1}" height="{h - 1}" rx="18" fill="{self.surface}" '
            f'stroke="{P["border"]}"/>'
            f'<g clip-path="url(#clip)">{"".join(self.body)}</g></svg>')


# --------------------------------------------------------------------------- data
def load_days():
    if DEMO:
        rnd, today = random.Random(7), dt.date.today()
        days = {}
        for i in range(371):
            d = today - dt.timedelta(days=i)
            busy = rnd.random() < (0.35 if d.weekday() >= 5 else 0.78)
            days[d] = int(rnd.expovariate(1 / 4)) + 1 if busy else 0
        return days
    path = ROOT / "data" / "contributions.json"
    if not path.exists():
        sys.exit("data/contributions.json missing: run the workflow once, or use DEMO=1 to preview.")
    raw = json.loads(path.read_text())["days"]
    return {dt.date.fromisoformat(r["date"]): int(r["count"]) for r in raw}


def load_repos():
    path = ROOT / "data" / "repos.json"
    if not path.exists():
        return {}
    return {r["name"].lower(): r for r in json.loads(path.read_text())}


def compute_stats(days):
    last = max(days)
    days = {d: c for d, c in days.items() if d > last - dt.timedelta(days=365)}
    d = last if days.get(last, 0) > 0 else last - dt.timedelta(days=1)  # today may not count yet
    streak = 0
    while days.get(d, 0) > 0:
        streak += 1
        d -= dt.timedelta(days=1)
    busiest = max(days.items(), key=lambda kv: (kv[1], kv[0]))
    return dict(last=last, days=days, streak=streak, active=sum(1 for c in days.values() if c),
                span=len(days), total=sum(days.values()), busiest_day=busiest[0],
                busiest=busiest[1])


# --------------------------------------------------------------------------- cards
def gem(cx, cy, w):
    """Faceted ruby, same shape as the one in the resume header."""
    A, B, C, D = (-.5, -.2), (-.28, -.5), (.28, -.5), (.5, -.2)
    G1, G2, E = (-.17, -.2), (.17, -.2), (0, .5)
    facets = [([A, B, G1], "#b3122d"), ([B, C, G2, G1], P["bright"]), ([C, D, G2], "#a50f28"),
              ([A, G1, E], "#8e0b22"), ([G1, G2, E], P["brand"]), ([G2, D, E], P["deep"])]
    return "".join('<polygon points="' + " ".join(f"{cx + x * w:.1f},{cy + y * w:.1f}" for x, y in pts)
                   + f'" fill="{col}"/>' for pts, col in facets)


def hero(base):
    c = Card("hero", 800, 240, base, f"{NAME}, {TITLE}. {ABOUT}")
    c.defs.append(
        f'<radialGradient id="glow" cx="86%" cy="45%" r="55%"><stop offset="0" stop-color="{P["brand"]}" '
        f'stop-opacity=".35"/><stop offset="1" stop-color="{P["brand"]}" stop-opacity="0"/></radialGradient>'
        f'<pattern id="dots" width="22" height="22" patternUnits="userSpaceOnUse">'
        f'<circle cx="2" cy="2" r="1.2" fill="{P["border"]}"/></pattern>')
    c.el("rect", 'width="800" height="240" fill="url(#dots)" opacity=".7"', "fade", 0)
    c.el("rect", 'width="800" height="240" fill="url(#glow)"', "fade", 0.1)
    c.el("rect", f'x="0" y="236" width="800" height="4" fill="{P["brand"]}"', "growx", 0)  # resume's red rule

    x = 48
    c.text(x, 84, "$ whoami", 15, fill=P["brand"], d=0.2)
    c.text(x, 134, NAME, 46, True, d=0.45)
    c.text(x, 164, TITLE, 16, fill=P["muted"], d=0.7)
    c.text(x, 202, ABOUT, 14, fill=P["bright"], d=0.95)
    cur_x = x + cw(ABOUT, 14) + 5
    if STATIC:
        c.body.append(f'<rect x="{cur_x:.1f}" y="190" width="8" height="15" fill="{P["bright"]}"/>')
    else:
        c.smil(f'<rect class="smil" x="{cur_x:.1f}" y="190" width="8" height="15" '
               f'fill="{P["bright"]}" opacity="0"><animate attributeName="opacity" '
               f'values="1;0;1" keyTimes="0;.5;1" dur="1.1s" begin="{base + 1.6:.2f}s" '
               f'repeatCount="indefinite"/></rect>')

    pf = ROOT / PORTRAIT
    if pf.exists():
        portrait_3d(c, pf, 690, 118)
    else:
        c.el("g", "", "pop", 0.4, gem(690, 120, 110))
    return c


def portrait_3d(c, pf, cx, cy, pw=128, ph=164):
    """Fake 3D turntable using only 2D SVG: the photo skews and narrows like a card swinging
    on its vertical axis, back plates and a gem drift the other way for parallax, a glare
    sweeps across, and the whole stack floats over a breathing shadow. CSS 3D transforms
    are not reliable on SVG elements inside <img>, so this is the portable version."""
    mime = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png",
            ".webp": "image/webp"}[pf.suffix.lower()]
    b64 = base64.b64encode(pf.read_bytes()).decode()
    x0, y0 = cx - pw / 2, cy - ph / 2
    loop = lambda cls, d=1.2: "" if STATIC else f' class="{cls}" style="animation-delay:{c.base + d:.2f}s"'
    c.defs.append(
        f'<clipPath id="pc"><rect x="{x0}" y="{y0}" width="{pw}" height="{ph}" rx="14"/></clipPath>'
        f'<linearGradient id="shade" x1="0" y1="0" x2="0" y2="1"><stop offset=".55" stop-color="#000" '
        f'stop-opacity="0"/><stop offset="1" stop-color="#000" stop-opacity=".4"/></linearGradient>'
        f'<linearGradient id="glare" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#fff" '
        f'stop-opacity="0"/><stop offset=".5" stop-color="#fff" stop-opacity=".38"/>'
        f'<stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>')
    glare = "" if STATIC else (
        f'<rect class="smil" x="{x0 - 60}" y="{y0 - 20}" width="36" height="{ph + 40}" fill="url(#glare)" '
        f'transform="skewX(-14)"><animate attributeName="x" values="{x0 - 70};{x0 - 70};{x0 + pw + 40}" '
        f'keyTimes="0;.55;1" dur="5s" begin="{c.base + 1.6:.2f}s" repeatCount="indefinite"/></rect>')
    inner = (
        f'<ellipse cx="{cx}" cy="{y0 + ph + 24}" rx="50" ry="6" fill="#000" opacity=".35"{loop("shadow")}/>'
        f'<g{loop("float")}>'
        f'<g{loop("par")}><rect x="{x0 + 13}" y="{y0 + 13}" width="{pw}" height="{ph}" rx="14" fill="{P["deep"]}"/>'
        f'<rect x="{x0 - 11}" y="{y0 - 9}" width="{pw}" height="{ph}" rx="14" fill="none" '
        f'stroke="{P["ivory"]}" stroke-opacity=".35" stroke-width="1.5"/></g>'
        f'<g{loop("skew")}><g{loop("narrow")}>'
        f'<image x="{x0}" y="{y0}" width="{pw}" height="{ph}" preserveAspectRatio="xMidYMid slice" '
        f'clip-path="url(#pc)" href="data:{mime};base64,{b64}"/>'
        f'<rect x="{x0}" y="{y0}" width="{pw}" height="{ph}" rx="14" fill="url(#shade)"/>'
        f'<g clip-path="url(#pc)">{glare}</g>'
        f'<rect x="{x0}" y="{y0}" width="{pw}" height="{ph}" rx="14" fill="none" stroke="{P["ivory"]}" '
        f'stroke-width="2"/></g></g>'
        f'<g{loop("par2")}>{gem(x0 + pw + 4, y0 + 6, 38)}</g></g>')
    c.el("g", "", "rise", 0.35, inner)


def tile(i, label, shown, base):
    c = Card(f"tile-{label.lower()}", 260, 100, base, f"{label}: {shown}")
    c.el("rect", f'x="0" y="0" width="260" height="100" fill="url(#tg)"', "fade", 0)
    c.defs.append(f'<linearGradient id="tg" x1="0" y1="0" x2="1" y2="1">'
                  f'<stop offset="0" stop-color="{P["brand"]}" stop-opacity=".22"/>'
                  f'<stop offset="1" stop-color="{P["brand"]}" stop-opacity="0"/></linearGradient>')
    c.el("rect", f'x="0" y="0" width="5" height="100" fill="{P["brand"]}"', "grow", 0.05)
    c.text(26, 46, label, 20, True, P["bright"], d=0.1)
    c.text(26, 72, shown, 12, fill=P["muted"], d=0.2)
    c.el("path", f'd="M222 30 L238 14 M226 14 H238 V26" fill="none" stroke="{P["brand"]}" '
         f'stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"', "pop", 0.25)
    return c


def stats_card(base):
    label = "Highlights: " + "; ".join(f"{v} {l.replace(chr(10), ' ')}" for v, l in STATS)
    c = Card("stats", 800, 104, base, label, surface=P["ivory"])
    colw = 800 / len(STATS)
    for i, (val, lab) in enumerate(STATS):
        mx = colw * i + colw / 2
        d = i * 0.12
        if i:
            c.el("line", f'x1="{colw * i:.1f}" x2="{colw * i:.1f}" y1="22" y2="82" stroke="#d9cfc0"', "fade", d)
        c.text(mx, 52, val, 28, True, P["brand"], "middle", "pop", d)
        for j, line in enumerate(lab.split("\n")):
            c.text(mx, 72 + j * 14, line, 11, fill="#6a6366", anchor="middle", d=d + 0.15)
    return c


def chart(st, base):
    last = st["last"]
    label = (f"Contributions per month. Current streak {st['streak']} days, {st['active']} active "
             f"days, busiest day {st['busiest']} contributions on {fmt_date(st['busiest_day'])}.")
    c = Card("chart", 800, 320, base, label)
    months = []
    for k in range(11, -1, -1):
        y, m = last.year, last.month - k
        while m <= 0:
            m, y = m + 12, y - 1
        months.append((y, m))
    totals = {ym: 0 for ym in months}
    for d, n in st["days"].items():
        if (d.year, d.month) in totals:
            totals[(d.year, d.month)] += n
    peak = max(totals.values()) or 1
    base_y, hmax, x0, step, bw = 270, 140, 48, 41, 26

    c.text(32, 44, "contributions / month", 18, True, P["bright"], d=0)
    c.text(32, 66, f"{st['total']} in the last 12 months", 12, fill=P["muted"], d=0.1)
    for k in range(1, 4):
        gy = base_y - hmax * k / 3
        c.el("line", f'x1="{x0 - 8}" x2="{x0 + 12 * step - 8}" y1="{gy:.1f}" y2="{gy:.1f}" '
             f'stroke="{P["border"]}" stroke-dasharray="3 5"', "fade", 0.1)
    for i, ym in enumerate(months):
        v = totals[ym]
        h = max(2, v / peak * hmax)
        bx = x0 + i * step
        col = P["bright"] if v == peak else (P["brand"] if v else P["border"])
        c.el("rect", f'x="{bx}" y="{base_y - h:.1f}" width="{bw}" height="{h:.1f}" rx="4" fill="{col}"',
             "grow", 0.3 + i * 0.06)
        c.text(bx + bw / 2, base_y - h - 7, v, 10, fill=P["text"] if v == peak else P["muted"],
               anchor="middle", d=0.6 + i * 0.06)
        c.text(bx + bw / 2, base_y + 20, f"{dt.date(ym[0], ym[1], 1):%b}", 10, fill=P["muted"],
               anchor="middle", d=0.3 + i * 0.06)

    c.el("line", f'x1="566" x2="566" y1="92" y2="296" stroke="{P["border"]}"', "fade", 0.2)
    sx = 590
    streak_txt = f"{st['streak']} day" + ("" if st["streak"] == 1 else "s")
    blocks = [("CURRENT STREAK", streak_txt, None), ("ACTIVE DAYS", str(st["active"]),
              f"of {st['span']}"), ("BUSIEST DAY", str(st["busiest"]), f"on {fmt_date(st['busiest_day'])}")]
    for i, (lab, val, sub) in enumerate(blocks):
        y = 106 + i * 74
        d = 0.5 + i * 0.25
        c.text(sx, y, lab, 11, fill=P["muted"], d=d, ls=1)
        c.text(sx, y + 36, val, 30, True, P["bright"], d=d + 0.1)
        if sub:
            c.text(sx + cw(val, 30) + 8, y + 36, sub, 12, fill=P["muted"], d=d + 0.2)
    if st["streak"] > 0:  # live dot with a SMIL pulse
        px, py = sx + cw("CURRENT STREAK", 11) + 14 + 12, 102  # +14 = letter-spacing
        c.el("circle", f'cx="{px:.1f}" cy="{py}" r="4" fill="{P["bright"]}"', "pop", 0.6)
        b = c.base + 1.4
        c.smil(f'<circle class="smil" cx="{px:.1f}" cy="{py}" r="4" fill="none" stroke="{P["bright"]}" '
               f'stroke-width="2" opacity="0"><animate attributeName="r" values="4;12" dur="1.8s" '
               f'begin="{b:.2f}s" repeatCount="indefinite"/><animate attributeName="opacity" '
               f'values=".8;0" dur="1.8s" begin="{b:.2f}s" repeatCount="indefinite"/></circle>')
    return c


def repo_card(cfg, meta, base):
    m = meta.get(cfg["repo"].lower())
    stars, forks = (m["stars"], m["forks"]) if m else (None, None)
    lang = (m or {}).get("language") or cfg.get("lang")
    about = cfg.get("about") or (m or {}).get("description") or ""
    url = (m or {}).get("url") or f"https://github.com/{USERNAME}/{cfg['repo']}"
    c = Card(f"repo-{cfg['repo']}", 800, 136, base, f"{cfg['title']}: {about}")
    c.url = url
    c.el("rect", f'x="22" y="26" width="4" height="84" rx="2" fill="{P["brand"]}"', "grow", 0)
    c.text(44, 40, cfg["title"], 19, True, P["bright"], d=0.05)
    c.text(44, 57, f"{USERNAME}/{cfg['repo']}", 11, fill=P["muted"], d=0.15)
    for j, line in enumerate(wrap(about, 86, 2)):
        c.text(44, 82 + j * 18, line, 13, fill=P["text"], d=0.25 + j * 0.1)
    if lang:
        c.el("circle", f'cx="49" cy="116" r="5" fill="{LANG_COLORS.get(lang, P["muted"])}"', "pop", 0.45)
        c.text(60, 120, lang, 12, fill=P["muted"], d=0.5)
    if stars is not None:
        x = 768
        for kind, val in (("star", stars), ("fork", forks)):
            s = str(val)
            c.text(x, 120, s, 12, fill=P["muted"], anchor="end", d=0.55)
            x -= cw(s, 12) + 6
            if kind == "star":
                c.el("polygon", f'points="{star_points(x - 6, 115.5, 7)}" fill="{P["muted"]}"', "pop", 0.55)
            else:
                ix, iy = x - 12, 106
                c.el("path", f'd="M{ix + 2} {iy + 3.8}V{iy + 5.5}Q{ix + 2} {iy + 7.5} {ix + 6} {iy + 7.5}'
                     f'Q{ix + 10} {iy + 7.5} {ix + 10} {iy + 5.5}V{iy + 3.8}M{ix + 6} {iy + 7.5}V{iy + 10.2}" '
                     f'fill="none" stroke="{P["muted"]}" stroke-width="1.4"', "pop", 0.55)
                for cxx, cyy in ((2, 2), (10, 2), (6, 12)):
                    c.el("circle", f'cx="{ix + cxx}" cy="{iy + cyy}" r="1.9" fill="{P["surface"]}" '
                         f'stroke="{P["muted"]}" stroke-width="1.4"', "pop", 0.55)
            x -= 24
    return c


def graph(st, base):
    last = st["last"]
    c = Card("graph", 800, 216, base, f"Contribution graph: {st['total']} contributions in the last year.")
    start = last - dt.timedelta(days=(last.weekday() + 1) % 7) - dt.timedelta(weeks=52)
    nz = sorted(n for n in st["days"].values() if n)
    q = [nz[len(nz) * k // 4] for k in (1, 2, 3)] if nz else [1, 2, 3]
    shades = [P["empty"], mix(P["empty"], P["brand"], .4), mix(P["empty"], P["brand"], .75),
              P["brand"], P["bright"]]

    def level(n):
        return 0 if n == 0 else 1 if n <= q[0] else 2 if n <= q[1] else 3 if n <= q[2] else 4

    cell, step, gx, gy = 10.5, 13.5, 48, 76
    c.text(32, 40, "contribution graph", 18, True, P["bright"], d=0)
    c.text(768, 40, f"{st['total']} contributions in the last year", 12, fill=P["muted"],
           anchor="end", d=0.1)
    for r, name in ((1, "Mon"), (3, "Wed"), (5, "Fri")):
        c.text(gx - 7, gy + r * step + cell - 1.5, name, 9, fill=P["muted"], anchor="end", d=0.1)
    last_label = -9
    for i in range(53):
        wk = start + dt.timedelta(weeks=i)
        if wk > last:
            break
        if (i == 0 or wk.month != (wk - dt.timedelta(weeks=1)).month) and i - last_label >= 3:
            c.text(gx + i * step, gy - 9, f"{wk:%b}", 10, fill=P["muted"], d=0.05 + i * 0.02)
            last_label = i
        cells = []
        for r in range(7):
            d = wk + dt.timedelta(days=r)
            if d > last:
                break
            cells.append(f'<rect x="{gx + i * step:.1f}" y="{gy + r * step:.1f}" width="{cell}" '
                         f'height="{cell}" rx="2.5" fill="{shades[level(st["days"].get(d, 0))]}"/>')
        c.el("g", "", "fade", 0.15 + i * 0.025, "".join(cells)) if not STATIC else c.body.append(
            f'<g>{"".join(cells)}</g>')
    ly, lx = 190, 763
    c.text(lx, ly + 9, "More", 10, fill=P["muted"], anchor="end", d=1.6)
    sq0 = lx - cw("More", 10) - 6 - 5 * 13.5
    for k in range(5):
        c.el("rect", f'x="{sq0 + k * 13.5:.1f}" y="{ly}" width="{cell}" height="{cell}" rx="2.5" '
             f'fill="{shades[k]}"', "fade", 1.6)
    c.text(sq0 - 4, ly + 9, "Less", 10, fill=P["muted"], anchor="end", d=1.6)
    return c


# --------------------------------------------------------------------------- readme
def layout(prefix, cards):
    hero_c, tiles, stats_c, chart_c, repos, graph_c = cards
    link = lambda href, img: f'<a href="{esc(href)}">{img}</a>'
    im = lambda c, extra="": (f'<img src="{prefix}{c.name}.svg" alt="{esc(c.label)}" '
                              f'width="100%"{extra}>')
    parts = ['<div align="center">', im(hero_c), "<br>"]
    for c, (_, _, url) in zip(tiles, LINKS):
        parts.append(link(url, f'<img src="{prefix}{c.name}.svg" alt="{esc(c.label)}" width="32.5%">'))
    parts += ["<br>", im(stats_c), "<br>", im(chart_c), "<br>"]
    parts += [link(c.url, im(c)) + "<br>" for c in repos]
    parts += [im(graph_c), "</div>"]
    return "\n".join(parts) + "\n"


def main():
    st = compute_stats(load_days())
    meta = load_repos()
    hero_c = hero(0.0)
    tiles = [tile(i, lab, shown, 1.0 + i * 0.12) for i, (lab, shown, _) in enumerate(LINKS)]
    stats_c = stats_card(1.5)
    chart_c = chart(st, 2.0)
    repos = [repo_card(cfg, meta, 3.0 + i * 0.3) for i, cfg in enumerate(FEATURED)]
    graph_c = graph(st, 3.3 + 0.3 * len(repos))
    flat = [hero_c, *tiles, stats_c, chart_c, *repos, graph_c]

    OUT.mkdir(parents=True, exist_ok=True)
    for c in flat:
        svg = c.render()
        (OUT / f"{c.name}.svg").write_text(svg, encoding="utf-8")
        print(f"{c.name + '.svg':34s}{len(svg) / 1024:6.1f} KB")

    cards = (hero_c, tiles, stats_c, chart_c, repos, graph_c)
    if STATIC:
        (OUT / "preview.html").write_text(
            '<!doctype html><meta charset="utf-8"><body style="background:#0d1117;margin:0">'
            '<div style="max-width:888px;margin:0 auto;padding:24px 0;font:16px/1.5 sans-serif">'
            + layout("", cards) + "</div>", encoding="utf-8")
        print(f"\nstatic frames in {OUT.name}/ : open preview.html and screenshot it")
    else:
        (ROOT / "README.md").write_text(
            "<!-- generated by build_cards.py: edit the config at the top of that file -->\n"
            + layout("cards/", cards), encoding="utf-8")
        print("\nREADME.md written")


if __name__ == "__main__":
    main()
