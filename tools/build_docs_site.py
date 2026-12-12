#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Quantag IT Solutions GmbH
"""Build the QNative documentation site: docs/site/**/*.md -> docs/html/**/*.html (static, no server needed).

    python3 tools/build_docs_site.py            # writes docs/html
    python3 tools/build_docs_site.py --check    # also fails on a broken link or anchor

Needs the Python package `markdown` (pip install markdown). Links between pages are written as .md in the
sources, so they work on GitHub too; the build rewrites them to .html. docs/images is copied to docs/html/images.
Each page gets the navigation sidebar, an "On this page" list, previous/next links and the site search
(assets/search-index.js, built here). Light and dark follow the system setting."""
import html
import json
import os
import re
import shutil
import sys

import markdown

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "docs", "site")
OUT = os.path.join(ROOT, "docs", "html")
IMAGES = os.path.join(ROOT, "docs", "images")
JSDIR = os.path.join(ROOT, "bindings", "js")            # libqarm.wasm and its JavaScript, for the playground
EXCELWEB = os.path.join(ROOT, "bindings", "excel-web")   # the Excel add-in for the web, served from excel-web/
EXCELWEB_FILES = ("manifest.xml", "taskpane.html", "functions.js", "functions.json", "worker.js", "adapter.js",
                  "icon-16.png", "icon-32.png", "icon-64.png", "icon-80.png", "icon-300.png",
                  "support.html", "privacy.html", "terms.html", "index.html",
                  "shot-portfolio.png", "shot-molecule.png", "shot-dynamics.png")
PGWEB = os.path.join(ROOT, "bindings", "postgres-web")   # the page "Quantum in SQL", served from postgres/
PGWEB_FILES = ("index.html", "icon-32.png", "icon-64.png")
REPO = "https://github.com/quantag/cpu-qpu"

# (section, [pages]); a page is its path below docs/site without .md
NAV = [
    ("Start", ["index", "getting-started", "concepts", "playground"]),
    ("Quantum CPU", ["quantum-cpu/running-binaries", "quantum-cpu/machine", "quantum-cpu/grover-shor",
                     "quantum-cpu/qcpucc", "quantum-cpu/export-and-search", "quantum-cpu/qcpu-run",
                     "quantum-cpu/dll"]),
    ("QISA", ["qarm/overview", "qarm/oracles", "qarm/circuits", "qarm/dynamic-circuits", "qarm/vqe",
               "qarm/evolution", "qarm/async", "qarm/auto", "qarm/patch", "qarm/x86-64", "qarm/v1"]),
    ("Functions", ["functions/overview", "functions/language", "functions/qrand", "functions/qcounts",
                   "functions/qenergy", "functions/qvqe", "functions/qevolve", "functions/qaoa", "functions/qnative"]),
    ("Runtimes", ["runtimes/overview", "runtimes/qarm-run", "runtimes/qarm-exec", "runtimes/qemu",
                  "runtimes/libqarm", "runtimes/excel", "runtimes/postgres", "runtimes/webassembly", "runtimes/android", "runtimes/ios", "runtimes/backends", "runtimes/transpiler", "runtimes/writing-a-runtime"]),
    ("Reference", ["reference/isa", "reference/c-api", "reference/cli", "reference/configuration",
                   "reference/examples", "reference/testing", "reference/benchmarks", "reference/status",
                   "reference/releases", "reference/prior-work", "reference/glossary"]),
]
ORDER = [p for _, pages in NAV for p in pages]


def slugify(value, separator="-"):
    """GitHub's heading anchors: lower case, punctuation removed, spaces to '-'."""
    value = html.unescape(re.sub(r"<[^>]+>", "", value)).strip().lower()
    value = re.sub(r"[^\w\- ]", "", value, flags=re.UNICODE)
    return re.sub(r" ", separator, value)


def title_of(text, page):
    m = re.search(r"^# (.+)$", text, re.M)
    t = m.group(1) if m else page
    return re.sub(r"`", "", t).strip()


def short_title(title, page=""):
    """The sidebar's label: the title up to a colon, unless that leaves a bare code name."""
    if page == "index":
        return "Home"
    return title.split(": ")[0] if ": " in title and len(title.split(": ")[0]) > 3 else title


def rel(from_page, to_path):
    """A relative URL from page from_page (e.g. 'qarm/vqe') to to_path (relative to the site root)."""
    depth = from_page.count("/")
    return "../" * depth + to_path


def convert(text):
    md = markdown.Markdown(extensions=["tables", "fenced_code", "sane_lists", "toc"],
                           extension_configs={"toc": {"slugify": slugify, "toc_depth": "2-3"}})
    body = md.convert(text)
    return body, md.toc_tokens


def fix_links(body, page):
    def repl(m):
        attr, url = m.group(1), m.group(2)
        if re.match(r"^[a-z]+:", url) or url.startswith("#"):
            return m.group(0)
        src = os.path.normpath(os.path.join(SRC, os.path.dirname(page), url))
        if src.startswith(IMAGES + os.sep):           # docs/images is copied to docs/html/images
            return f'{attr}="{rel(page, "images/" + os.path.relpath(src, IMAGES))}"'
        url = re.sub(r"\.md(#|$)", r".html\1", url)
        return f'{attr}="{url}"'
    body = re.sub(r'(href|src)="([^"]*)"', repl, body)
    body = body.replace("<table>", '<div class="table"><table>').replace("</table>", "</table></div>")
    body = body.replace("\\|", "|")
    body = re.sub(r'<a href="(https?://[^"]+)"', r'<a href="\1" target="_blank" rel="noopener"', body)
    return body


def toc_html(tokens):
    items = []
    for t in tokens:                                   # the H1 is the title; list its H2s and their H3s
        for h2 in (t["children"] if t["level"] == 1 else [t]):
            sub = "".join(f'<li class="h3"><a href="#{h3["id"]}">{h3["name"]}</a></li>' for h3 in h2["children"])
            items.append(f'<li><a href="#{h2["id"]}">{h2["name"]}</a></li>{sub}')
    if not items:
        return ""
    return '<nav class="toc" aria-label="On this page"><div class="toc-title">On this page</div><ul>' + \
        "".join(items) + "</ul></nav>"


def nav_html(page, titles):
    out = []
    for section, pages in NAV:
        links = []
        for p in pages:
            cls = ' class="active" aria-current="page"' if p == page else ""
            links.append(f'<li><a href="{rel(page, p + ".html")}"{cls}>{html.escape(short_title(titles[p], p))}</a></li>')
        out.append(f'<div class="nav-section"><div class="nav-title">{section}</div><ul>{"".join(links)}</ul></div>')
    return "".join(out)


def search_records(page, title, body):
    """One record per page and per H2 section: its title, URL and plain text, for the client-side search."""
    recs = []
    body = re.sub(r"<h1[^>]*>.*?</h1>", "", body, flags=re.S)
    parts = re.split(r'(<h2 id="[^"]+">.*?</h2>)', body)
    current, anchor, buf = title, "", []

    def flush():
        text = html.unescape(re.sub(r"<[^>]+>", " ", " ".join(buf)))
        text = re.sub(r"\s+", " ", text).strip()
        if text or not anchor:
            recs.append({"t": current if not anchor else f"{title}: {current}",
                         "u": page + ".html" + ("#" + anchor if anchor else ""), "x": text[:1500]})

    for part in parts:
        m = re.match(r'<h2 id="([^"]+)">(.*?)</h2>', part)
        if m:
            flush()
            anchor, current, buf = m.group(1), html.unescape(re.sub(r"<[^>]+>", "", m.group(2))), []
        else:
            buf.append(part)
    flush()
    return recs


TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title} · QNative documentation</title>
<meta name="description" content="{description}">
<link rel="stylesheet" href="{root}assets/style.css">
</head>
<body>
<header class="top">
  <button class="menu" aria-label="Menu" aria-expanded="false">&#9776;</button>
  <a class="brand" href="{root}index.html">QNative <span>docs</span></a>
  <div class="search"><input type="search" placeholder="Search the docs" aria-label="Search" autocomplete="off">
    <div class="results" hidden></div></div>
  <a class="gh" href="{repo}" target="_blank" rel="noopener">GitHub</a>
</header>
<div class="layout">
  <aside class="sidebar">{nav}</aside>
  <main>
    <article>{body}</article>
    <nav class="pager">{prev}{next}</nav>
    <footer>Copyright 2026 Quantag IT Solutions GmbH · Apache License 2.0 ·
      <a href="{repo}/blob/main/docs/site/{page}.md" target="_blank" rel="noopener">Source of this page</a></footer>
  </main>
  {toc}
</div>
<script>window.QDOCS_ROOT = "{root}";</script>
<script src="{root}assets/search-index.js"></script>
<script src="{root}assets/site.js"></script>
</body>
</html>
"""

CSS = r"""
:root{--bg:#ffffff;--fg:#1f2328;--muted:#59636e;--line:#d1d9e0;--soft:#f6f8fa;--accent:#0b63ce;--accent-soft:#e7f0fb;
--code:#f3f4f6;--side:#fafbfc;--mono:ui-monospace,SFMono-Regular,Menlo,Consolas,"Liberation Mono",monospace}
@media (prefers-color-scheme:dark){:root{--bg:#0f1115;--fg:#e6e8eb;--muted:#9aa4af;--line:#2b313a;--soft:#161a20;
--accent:#5aa2ff;--accent-soft:#13243b;--code:#1a1f26;--side:#12151a}}
*{box-sizing:border-box}
html{scroll-padding-top:72px}
body{margin:0;background:var(--bg);color:var(--fg);font:16px/1.6 -apple-system,BlinkMacSystemFont,"Segoe UI",Helvetica,Arial,sans-serif}
a{color:var(--accent);text-decoration:none}a:hover{text-decoration:underline}
.top{position:sticky;top:0;z-index:20;display:flex;align-items:center;gap:16px;height:56px;padding:0 20px;
background:var(--bg);border-bottom:1px solid var(--line)}
.brand{font-weight:700;color:var(--fg);font-size:18px;white-space:nowrap}.brand span{color:var(--muted);font-weight:500}
.menu{display:none;background:none;border:1px solid var(--line);color:var(--fg);border-radius:6px;font-size:18px;
padding:2px 10px;cursor:pointer}
.search{position:relative;flex:1;max-width:460px;margin-left:auto}
.search input{width:100%;padding:7px 12px;border:1px solid var(--line);border-radius:8px;background:var(--soft);
color:var(--fg);font-size:14px}
.results{position:absolute;top:40px;left:0;right:0;max-height:70vh;overflow:auto;background:var(--bg);
border:1px solid var(--line);border-radius:8px;box-shadow:0 8px 24px rgba(0,0,0,.15)}
.results a{display:block;padding:8px 12px;border-bottom:1px solid var(--line);color:var(--fg)}
.results a:hover,.results a.sel{background:var(--accent-soft);text-decoration:none}
.results .rt{font-weight:600;font-size:14px}.results .rx{font-size:12.5px;color:var(--muted)}
.results .none{padding:10px 12px;color:var(--muted);font-size:14px}
.results mark{background:none;color:var(--accent);font-weight:600}
.gh{color:var(--muted);font-size:14px}
.layout{display:grid;grid-template-columns:260px minmax(0,1fr) 230px;max-width:1440px;margin:0 auto}
.sidebar{position:sticky;top:56px;height:calc(100vh - 56px);overflow:auto;padding:20px 12px 40px 20px;
border-right:1px solid var(--line);background:var(--side)}
.nav-section{margin-bottom:18px}
.nav-title{font-size:12px;font-weight:700;text-transform:uppercase;letter-spacing:.06em;color:var(--muted);margin:0 0 6px 8px}
.sidebar ul{list-style:none;margin:0;padding:0}
.sidebar a{display:block;padding:4px 8px;border-radius:6px;color:var(--fg);font-size:14px;line-height:1.4}
.sidebar a:hover{background:var(--soft);text-decoration:none}
.sidebar a.active{background:var(--accent-soft);color:var(--accent);font-weight:600}
main{min-width:0;padding:28px 48px 40px}
article{max-width:900px}
article h1{font-size:2rem;line-height:1.25;margin:0 0 20px}
article h2{font-size:1.45rem;margin:40px 0 12px;padding-bottom:6px;border-bottom:1px solid var(--line)}
article h3{font-size:1.15rem;margin:28px 0 10px}
article h4{font-size:1rem;margin:22px 0 8px}
article p,article ul,article ol{margin:0 0 14px}
article li{margin:3px 0}
code{font-family:var(--mono);font-size:.875em;background:var(--code);padding:.12em .36em;border-radius:5px}
pre{background:var(--code);border:1px solid var(--line);border-radius:8px;padding:14px 16px;overflow:auto;
line-height:1.45;margin:0 0 16px}
pre code{background:none;padding:0;font-size:13.5px}
.table{overflow-x:auto;margin:0 0 18px}
table{border-collapse:collapse;font-size:14.5px;min-width:50%}
th,td{border:1px solid var(--line);padding:6px 10px;text-align:left;vertical-align:top}
th{background:var(--soft);font-weight:600}
tr:nth-child(even) td{background:color-mix(in srgb,var(--soft) 55%,transparent)}
img{max-width:100%;height:auto;background:#fff;border-radius:6px}
blockquote{margin:0 0 14px;padding:4px 16px;border-left:4px solid var(--accent);color:var(--muted)}
h2 .anchor,h3 .anchor{visibility:hidden;margin-left:6px;color:var(--muted)}
h2:hover .anchor,h3:hover .anchor{visibility:visible}
.toc{position:sticky;top:56px;height:calc(100vh - 56px);overflow:auto;padding:28px 16px 40px 8px;font-size:13px}
.toc-title{font-weight:700;color:var(--muted);text-transform:uppercase;font-size:12px;letter-spacing:.06em;margin-bottom:8px}
.toc ul{list-style:none;margin:0;padding:0}.toc li{margin:0}
.toc a{display:block;padding:3px 0 3px 10px;border-left:2px solid var(--line);color:var(--muted);line-height:1.35}
.toc li.h3 a{padding-left:22px}
.toc a.on{color:var(--accent);border-left-color:var(--accent)}
.pager{display:flex;justify-content:space-between;gap:16px;max-width:900px;margin:48px 0 0}
.pager a{flex:1;border:1px solid var(--line);border-radius:8px;padding:12px 16px;color:var(--fg)}
.pager a:hover{border-color:var(--accent);text-decoration:none}
.pager .lbl{display:block;font-size:12px;color:var(--muted)}.pager .next{text-align:right}
.hero{margin:0 0 22px}.lead{font-size:1.18rem;line-height:1.6;color:var(--fg);margin:0 0 18px}
.cta{display:flex;flex-wrap:wrap;align-items:center;gap:10px}
.btn{display:inline-block;padding:8px 18px;border-radius:8px;background:var(--accent);color:#fff;font-weight:600}
.btn:hover{text-decoration:none;filter:brightness(1.08)}.btn.alt{background:var(--soft);color:var(--fg);border:1px solid var(--line)}
.ver{color:var(--muted);font-size:13.5px;margin-left:6px}
article img[src$="platform.svg"]{display:block;margin:8px 0 10px;width:100%;background:none}
.cards{display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:12px;margin:0 0 18px}
.card{display:block;border:1px solid var(--line);border-radius:10px;padding:14px 16px;color:var(--fg);background:var(--bg)}
.card:hover{border-color:var(--accent);text-decoration:none;box-shadow:0 2px 10px rgba(0,0,0,.06)}
.card b{display:block;margin-bottom:4px;color:var(--accent)}.card span{font-size:14px;color:var(--muted);line-height:1.5}
.pg-status{padding:10px 14px;border:1px solid var(--line);border-radius:8px;background:var(--soft);font-size:14px;margin:0 0 8px}
.pg-row{display:flex;flex-wrap:wrap;gap:12px;align-items:center;margin:10px 0}
.pg-row label{font-size:14px;color:var(--muted);display:flex;gap:6px;align-items:center}
.pg input,.pg select{background:var(--bg);color:var(--fg);border:1px solid var(--line);border-radius:6px;padding:4px 6px;font-size:14px}
.pg input[type=number]{width:80px}
.pg textarea{width:100%;font-family:var(--mono);font-size:13.5px;background:var(--code);color:var(--fg);border:1px solid var(--line);border-radius:8px;padding:10px}
.pg button.btn{border:0;cursor:pointer;font-size:15px}.pg button.btn:disabled{opacity:.5;cursor:default}
.pg-note{color:var(--muted);font-size:13.5px}
.pg-hist{margin:6px 0 10px}.pg-bar{display:grid;grid-template-columns:auto 1fr auto;gap:10px;align-items:center;margin:3px 0}
.pg-bar code{min-width:3ch}.pg-fill{display:block;height:16px;border-radius:4px;background:var(--accent);min-width:2px}
.pg-n{font-size:13px;color:var(--muted);white-space:nowrap}
.pg-log{font-size:12.5px;max-height:180px}
.pg-plot{width:100%;max-width:640px;height:auto;border:1px solid var(--line);border-radius:8px;background:var(--bg)}
.pg-line{fill:none;stroke:var(--accent);stroke-width:2}.pg-ref{stroke:var(--muted);stroke-dasharray:4 4}.pg-ax{font-size:11px;fill:var(--muted)}
footer{max-width:900px;margin-top:32px;padding-top:16px;border-top:1px solid var(--line);color:var(--muted);font-size:13px}
@media (max-width:1180px){.layout{grid-template-columns:250px minmax(0,1fr)}.toc{display:none}}
@media (max-width:820px){.layout{display:block}.menu{display:block}
.sidebar{position:fixed;top:56px;left:0;width:280px;z-index:15;transform:translateX(-100%);transition:transform .2s;
box-shadow:4px 0 16px rgba(0,0,0,.15)}
body.nav-open .sidebar{transform:none}main{padding:20px 18px 32px}.gh{display:none}
article h1{font-size:1.6rem}}
"""

JS = r"""
(function () {
  var root = window.QDOCS_ROOT || "";
  var btn = document.querySelector(".menu");
  btn.addEventListener("click", function () {
    var open = document.body.classList.toggle("nav-open");
    btn.setAttribute("aria-expanded", open ? "true" : "false");
  });
  document.querySelectorAll("article h2[id], article h3[id]").forEach(function (h) {
    var a = document.createElement("a");
    a.href = "#" + h.id; a.className = "anchor"; a.textContent = "#"; a.setAttribute("aria-label", "Link to this section");
    h.appendChild(a);
  });
  // the section in view, in "On this page"
  var links = Array.prototype.slice.call(document.querySelectorAll(".toc a"));
  if (links.length && "IntersectionObserver" in window) {
    var byId = {};
    links.forEach(function (l) { byId[decodeURIComponent(l.getAttribute("href").slice(1))] = l; });
    var obs = new IntersectionObserver(function (entries) {
      entries.forEach(function (e) {
        if (e.isIntersecting && byId[e.target.id]) {
          links.forEach(function (l) { l.classList.remove("on"); });
          byId[e.target.id].classList.add("on");
        }
      });
    }, {rootMargin: "-60px 0px -70% 0px"});
    document.querySelectorAll("article h2[id], article h3[id]").forEach(function (h) { obs.observe(h); });
  }
  // search
  var input = document.querySelector(".search input"), box = document.querySelector(".results");
  var index = window.QDOCS_INDEX || [], sel = -1;
  function esc(s) { return s.replace(/[&<>"]/g, function (c) { return {"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]; }); }
  function mark(s, words) {
    var out = esc(s);
    words.forEach(function (w) {
      if (w.length < 2) return;
      out = out.replace(new RegExp("(" + w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + ")", "ig"), "<mark>$1</mark>");
    });
    return out;
  }
  function run() {
    var q = input.value.trim().toLowerCase();
    if (!q) { box.hidden = true; return; }
    var words = q.split(/\s+/), hits = [];
    index.forEach(function (r) {
      var t = r.t.toLowerCase(), x = r.x.toLowerCase(), score = 0, ok = true;
      words.forEach(function (w) {
        var ti = t.indexOf(w), xi = x.indexOf(w);
        if (ti < 0 && xi < 0) ok = false;
        score += (ti >= 0 ? 10 : 0) + (xi >= 0 ? 1 + Math.min(3, x.split(w).length - 1) : 0);
      });
      if (ok) hits.push([score, r]);
    });
    hits.sort(function (a, b) { return b[0] - a[0]; });
    sel = -1;
    if (!hits.length) { box.innerHTML = '<div class="none">No results</div>'; box.hidden = false; return; }
    box.innerHTML = hits.slice(0, 12).map(function (h) {
      var r = h[1], x = r.x, i = x.toLowerCase().indexOf(words[0]);
      var start = Math.max(0, i - 50);
      if (start > 0) { var sp = x.indexOf(" ", start); start = sp >= 0 && sp < i ? sp + 1 : start; }
      var snip = (start > 0 ? "… " : "") + x.slice(start, start + 160);
      return '<a href="' + root + r.u + '"><div class="rt">' + mark(r.t, words) + '</div><div class="rx">' +
        mark(snip, words) + '</div></a>';
    }).join("");
    box.hidden = false;
  }
  input.addEventListener("input", run);
  input.addEventListener("focus", run);
  input.addEventListener("keydown", function (e) {
    var items = box.querySelectorAll("a");
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      if (!items.length) return;
      sel = (sel + (e.key === "ArrowDown" ? 1 : -1) + items.length) % items.length;
      items.forEach(function (a, i) { a.classList.toggle("sel", i === sel); });
    } else if (e.key === "Enter" && items.length) {
      window.location.href = items[sel >= 0 ? sel : 0].href;
    } else if (e.key === "Escape") { box.hidden = true; input.blur(); }
  });
  document.addEventListener("click", function (e) { if (!e.target.closest(".search")) box.hidden = true; });
  document.addEventListener("keydown", function (e) {
    if (e.key === "/" && document.activeElement !== input) { e.preventDefault(); input.focus(); }
  });
})();
"""


def check(pages_html):
    """Every relative link must reach a page or a file, and every #anchor an id on that page."""
    ids = {}
    for path, body in pages_html.items():
        ids[path] = set(re.findall(r'id="([^"]+)"', body))
    errors = []
    for path, body in pages_html.items():
        base = os.path.dirname(path)
        for url in re.findall(r'href="([^"]+)"', body) + re.findall(r'src="([^"]+)"', body):
            if re.match(r"^[a-z]+:", url):
                continue
            target, _, anchor = url.partition("#")
            tpath = os.path.normpath(os.path.join(base, target)) if target else path
            if tpath not in ids and not os.path.exists(os.path.join(OUT, tpath)):
                errors.append(f"{path}: {url}: no such file")
            elif anchor and tpath in ids and anchor not in ids[tpath]:
                errors.append(f"{path}: {url}: no anchor #{anchor}")
    return errors


def main():
    texts, titles = {}, {}
    for p in ORDER:
        with open(os.path.join(SRC, p + ".md"), encoding="utf-8") as f:
            texts[p] = f.read()
        titles[p] = title_of(texts[p], p)
    extra = sorted(os.path.relpath(os.path.join(d, f), SRC)[:-3] for d, _, fs in os.walk(SRC) for f in fs
                   if f.endswith(".md"))
    missing = [p for p in extra if p not in ORDER]
    if missing:
        sys.exit(f"pages not in NAV: {', '.join(missing)}")

    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    os.makedirs(os.path.join(OUT, "assets"))
    if os.path.isdir(IMAGES):
        shutil.copytree(IMAGES, os.path.join(OUT, "images"))
    qa = os.path.join(OUT, "assets", "qarm")
    os.makedirs(qa)
    for f in ("libqarm.js", "wasi.js", "libqarm.wasm"):
        shutil.copy(os.path.join(JSDIR, f), qa)
    shutil.copy(os.path.join(SRC, "assets", "playground.js"), qa)
    xw = os.path.join(OUT, "excel-web")          # QNative for Excel on the web: its files and libqarm's, together
    os.makedirs(xw)
    for f in EXCELWEB_FILES:
        shutil.copy(os.path.join(EXCELWEB, f), xw)
    for f in ("libqarm.js", "wasi.js", "libqarm.wasm"):
        shutil.copy(os.path.join(JSDIR, f), xw)
    pw = os.path.join(OUT, "postgres")           # Quantum in SQL: the page for PostgreSQL users
    os.makedirs(pw)
    for f in PGWEB_FILES:
        shutil.copy(os.path.join(PGWEB, f), pw)
    with open(os.path.join(OUT, "quantum-in-excel.html"), "w", encoding="utf-8", newline="\n") as f:   # its old address
        f.write('<!DOCTYPE html><meta charset="utf-8"><title>Quantum in Excel</title>'
                '<meta http-equiv="refresh" content="0; url=excel-web/"><a href="excel-web/">Quantum in Excel</a>\n')

    records, rendered = [], {}
    for i, p in enumerate(ORDER):
        body, tokens = convert(texts[p])
        body = fix_links(body, p)
        prev = next_ = ""
        if i > 0:
            q = ORDER[i - 1]
            prev = f'<a class="prev" href="{rel(p, q + ".html")}"><span class="lbl">Previous</span>{html.escape(titles[q])}</a>'
        if i + 1 < len(ORDER):
            q = ORDER[i + 1]
            next_ = f'<a class="next" href="{rel(p, q + ".html")}"><span class="lbl">Next</span>{html.escape(titles[q])}</a>'
        first = re.search(r"<p>(.*?)</p>", body, re.S)
        desc = html.unescape(re.sub(r"<[^>]+>", "", first.group(1))) if first else titles[p]
        desc = re.sub(r"\s+", " ", desc).strip()[:200]
        page_html = TEMPLATE.format(title=html.escape(titles[p]), description=html.escape(desc, quote=True),
                                    root=rel(p, ""), nav=nav_html(p, titles), body=body, prev=prev or "<span></span>",
                                    next=next_, toc=toc_html(tokens), page=p, repo=REPO)
        path = p + ".html"
        os.makedirs(os.path.dirname(os.path.join(OUT, path)), exist_ok=True)
        with open(os.path.join(OUT, path), "w", encoding="utf-8", newline="\n") as f:
            f.write(page_html)
        rendered[path] = page_html
        records += search_records(p, titles[p], body)

    with open(os.path.join(OUT, "assets", "style.css"), "w", encoding="utf-8", newline="\n") as f:
        f.write(CSS.lstrip())
    with open(os.path.join(OUT, "assets", "site.js"), "w", encoding="utf-8", newline="\n") as f:
        f.write(JS.lstrip())
    with open(os.path.join(OUT, "assets", "search-index.js"), "w", encoding="utf-8", newline="\n") as f:
        f.write("window.QDOCS_INDEX = " + json.dumps(records, ensure_ascii=False, separators=(",", ":")) + ";\n")
    with open(os.path.join(OUT, ".nojekyll"), "w") as f:
        f.write("")
    print(f"docs/html: {len(ORDER)} pages, {len(records)} search records")

    if "--check" in sys.argv:
        errors = check(rendered)
        for e in errors:
            print("broken:", e, file=sys.stderr)
        if errors:
            sys.exit(1)
        print("links and anchors: all resolve")


if __name__ == "__main__":
    main()
