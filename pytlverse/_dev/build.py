#!/usr/bin/env python
"""Build the pytlverse guide of cpan.ai: Markdown chapters in, static HTML pages out.

    python build.py              # writes ../<slug>.html for every chapter of BOOK

Inputs (all in this folder):
  chapters/<slug>.md      front matter + Markdown. Code fences with ``{run}`` were executed by run_chunks.py;
  outputs/<slug>.json     the printed output and run time of those chunks (shown under the code);
  data/benchmarks.json    the measured numbers behind the charts;
  ../../_data/navigation.yml   the site's top bar (the same tabs as every other page of the site).

Markdown extras:
  ```python {run}             code that run_chunks.py executes; its output is shown below it
  ```python {run hidden}      executed but not shown (setup)
  :::: tabs  ...  ::::        consecutive code fences shown as tabs (e.g. Python / R)
  ::: note Title  ...  :::    a call-out box (kinds: note, objectives, tip, warning)
  <div class="pt-chart" data-chart="NAME"></div>   a chart drawn by assets/book.js from data/benchmarks.json

Needs Python 3.9+ with markdown, pygments and jinja2 (all in Anaconda). The pages are self-contained: the site's
Jekyll build copies them as they are (no front matter), and folders starting with "_" (like this one) are not
published.
"""

from __future__ import annotations

import hashlib
import html
import json
import re
import sys
from pathlib import Path

import markdown
from jinja2 import Environment, FileSystemLoader
from pygments import highlight
from pygments.formatters import HtmlFormatter
from pygments.lexers import get_lexer_by_name
from pygments.util import ClassNotFound

HERE = Path(__file__).resolve().parent
OUT = HERE.parent                      # the published folder: pytlverse/
SITE = OUT.parent                      # the site repository
SOURCE_URL = "https://github.com/cgpan/cgpan.github.io/blob/main/pytlverse/_dev/chapters/{slug}.md"
PKG_URL = "https://github.com/cgpan/pytlverse"
PKG_VERSION = "0.1.0"

# The book: parts and chapters in reading order. "num" is the chapter number shown in the sidebar and in the
# section numbers; None for unnumbered pages.
BOOK: list[dict] = [
    {"slug": "index", "title": "Welcome", "num": None},
    {"part": "Getting started"},
    {"slug": "install", "title": "Install and set up", "num": 1},
    {"slug": "data", "title": "The example data", "num": 2},
    {"part": "Tutorials"},
    {"slug": "sl3", "title": "Super learning with sl3", "num": 3},
    {"slug": "ate", "title": "Average treatment effects", "num": 4},
    {"slug": "otr", "title": "Optimal treatment rules", "num": 5},
    {"slug": "multistage", "title": "Multi-stage treatment rules", "num": 6},
    {"part": "Speed and memory"},
    {"slug": "benchmarks", "title": "Benchmarks", "num": 7},
    {"slug": "internals", "title": "Why it is fast", "num": 8},
    {"part": "Appendix"},
    {"slug": "references", "title": "References and citation", "num": None},
    {"slug": "report", "title": "Technical report", "num": None, "static": True},
]
CHAPTERS = [c for c in BOOK if "slug" in c]

FENCE_RE = re.compile(r"^(\s*)```([A-Za-z0-9_+-]*)\s*(\{[^}]*\})?\s*$")
LANG_LABEL = {"python": "Python", "r": "R", "text": "Output", "bash": "Shell", "powershell": "PowerShell",
              "bibtex": "BibTeX", "console": "Shell", "yaml": "YAML"}


# --------------------------------------------------------------------------------------------------------------
# Site navigation (the same tabs as the rest of cpan.ai)
# --------------------------------------------------------------------------------------------------------------
def read_navigation() -> list[dict]:
    """The ``main`` list of the site's _data/navigation.yml (a small subset of YAML: title / url pairs)."""
    path = SITE / "_data" / "navigation.yml"
    items: list[dict] = []
    in_main = False
    cur: dict = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.rstrip()
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if re.match(r"^\S", line):
            in_main = line.strip().startswith("main:")
            continue
        if not in_main:
            continue
        m = re.match(r'^\s*(?:-\s*)?(title|url)\s*:\s*"?([^"]*)"?\s*$', line)
        if not m:
            continue
        key, val = m.group(1), m.group(2)
        if key == "title":
            if cur:
                items.append(cur)
            cur = {"title": val}
        else:
            cur["url"] = val
    if cur:
        items.append(cur)
    if not any(i.get("url", "").rstrip("/") == "/pytlverse" for i in items):
        items.append({"title": "pytlverse", "url": "/pytlverse/"})
    for i in items:
        i["current"] = i.get("url", "").rstrip("/") == "/pytlverse"
    return items


# --------------------------------------------------------------------------------------------------------------
# Code blocks
# --------------------------------------------------------------------------------------------------------------
def chunk_hash(code: str) -> str:
    return hashlib.sha1(code.strip().encode("utf-8")).hexdigest()[:12]


def highlight_code(code: str, lang: str) -> str:
    try:
        lexer = get_lexer_by_name(lang or "text")
    except ClassNotFound:
        lexer = get_lexer_by_name("text")
    return highlight(code, lexer, HtmlFormatter(nowrap=True))


def fmt_seconds(s: float) -> str:
    if s < 1:
        return "under 1 s"
    if s < 90:
        return f"{s:.1f} s"
    return f"{s / 60:.1f} min"


def code_block(code: str, lang: str, label: str | None = None) -> str:
    lab = label or LANG_LABEL.get(lang, lang.capitalize() if lang else "Code")
    return (f'<div class="code" data-lang="{html.escape(lang or "text")}">'
            f'<div class="code-head"><span class="code-lang">{html.escape(lab)}</span>'
            f'<button class="copy" type="button" aria-label="Copy code">Copy</button></div>'
            f'<pre><code>{highlight_code(code.rstrip(), lang)}</code></pre></div>')


def output_block(text: str, seconds: float | None, show_time: bool) -> str:
    timing = (f'<span class="code-time" title="Wall time of this chunk on the benchmark machine">ran in '
              f'{fmt_seconds(seconds)}</span>' if (show_time and seconds is not None) else "")
    return (f'<div class="output"><div class="code-head"><span class="code-lang">Output</span>{timing}</div>'
            f'<pre>{html.escape(text.rstrip())}</pre></div>')


# --------------------------------------------------------------------------------------------------------------
# Markdown preprocessing: fences, tab groups and call-outs
# --------------------------------------------------------------------------------------------------------------
class Chapter:
    def __init__(self, meta: dict, path: Path):
        self.meta = meta
        self.slug = meta["slug"]
        self.path = path
        self.blocks: dict[str, str] = {}     # placeholder -> HTML
        self.run_chunks: list[dict] = []     # the {run} chunks, in order
        self.outputs = self._load_outputs()

    def _load_outputs(self) -> list[dict]:
        p = HERE / "outputs" / f"{self.slug}.json"
        if not p.exists():
            return []
        return json.loads(p.read_text(encoding="utf-8")).get("chunks", [])

    def _placeholder(self, html_text: str) -> str:
        key = f"PTBLOCK{len(self.blocks):04d}X"
        self.blocks[key] = html_text
        return key

    def render_fence(self, lang: str, attrs: str, code: str) -> str:
        flags = set((attrs or "").strip("{} ").split())
        out = ""
        if "run" in flags:
            i = len(self.run_chunks)
            self.run_chunks.append({"code": code, "hash": chunk_hash(code)})
            rec = self.outputs[i] if i < len(self.outputs) else None
            if rec is None or rec.get("hash") != chunk_hash(code):
                raise SystemExit(f"{self.slug}: chunk {i + 1} has no stored output (or its code changed); "
                                 f"run: python run_chunks.py --repo <pytlverse checkout> {self.slug}")
            if rec.get("output", "").strip() and "hidden" not in flags:
                out = output_block(rec["output"], rec.get("seconds"), "notime" not in flags)
        if "hidden" in flags:
            return ""
        label = None
        m = re.search(r'label="([^"]+)"', attrs or "")
        if m:
            label = m.group(1)
        return code_block(code, lang, label) + out

    def preprocess(self, text: str) -> str:
        lines = text.split("\n")
        out: list[str] = []
        i = 0
        tab_stack: list[list[str]] | None = None
        while i < len(lines):
            line = lines[i]
            m = FENCE_RE.match(line)
            if m:
                indent, lang, attrs = m.group(1), m.group(2), m.group(3) or ""
                body: list[str] = []
                i += 1
                while i < len(lines) and lines[i].strip() != "```":
                    body.append(lines[i][len(indent):] if lines[i].startswith(indent) else lines[i])
                    i += 1
                i += 1  # closing fence
                rendered = self.render_fence(lang, attrs, "\n".join(body))
                if tab_stack is not None:
                    tab_stack.append([lang, attrs, rendered])
                elif rendered:
                    out += ["", self._placeholder(rendered), ""]
                continue
            if line.strip() == ":::: tabs":
                tab_stack = []
                i += 1
                continue
            if line.strip() == "::::" and tab_stack is not None:
                out += ["", self._placeholder(self._tabs(tab_stack)), ""]
                tab_stack = None
                i += 1
                continue
            mc = re.match(r"^:::\s+(note|objectives|tip|warning)\s*(.*)$", line.strip())
            if mc:
                kind, title = mc.group(1), mc.group(2).strip()
                out += ["", f'<div class="callout callout-{kind}" markdown="1">', ""]
                if title:
                    out += [f'<p class="callout-title">{html.escape(title)}</p>', ""]
                i += 1
                continue
            if line.strip() == ":::":
                out += ["", "</div>", ""]
                i += 1
                continue
            out.append(line)
            i += 1
        return "\n".join(out)

    def _tabs(self, items: list[list[str]]) -> str:
        gid = f"tabs-{self.slug}-{len(self.blocks)}"
        btns, panes = [], []
        for k, (lang, attrs, rendered) in enumerate(items):
            m = re.search(r'tab="([^"]+)"', attrs or "")
            name = m.group(1) if m else LANG_LABEL.get(lang, lang)
            sel = "true" if k == 0 else "false"
            btns.append(f'<button type="button" role="tab" aria-selected="{sel}" aria-controls="{gid}-{k}" '
                        f'id="{gid}-t{k}" data-tab="{html.escape(name)}">{html.escape(name)}</button>')
            panes.append(f'<div class="tab-pane" role="tabpanel" id="{gid}-{k}" aria-labelledby="{gid}-t{k}"'
                         f'{"" if k == 0 else " hidden"}>{rendered}</div>')
        return f'<div class="tabs"><div class="tab-list" role="tablist">{"".join(btns)}</div>{"".join(panes)}</div>'

    def postprocess(self, body: str) -> str:
        for key, val in self.blocks.items():
            body = body.replace(f"<p>{key}</p>", val).replace(key, val)
        return body


# --------------------------------------------------------------------------------------------------------------
# Pages
# --------------------------------------------------------------------------------------------------------------
def split_front_matter(text: str) -> tuple[dict, str]:
    meta: dict = {}
    if text.startswith("---"):
        end = text.index("\n---", 3)
        for line in text[3:end].strip().splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                meta[k.strip()] = v.strip().strip('"')
        text = text[end + 4:]
    return meta, text


def number_sections(body: str, toc: list[dict], num: int | None) -> tuple[str, list[dict]]:
    """Prefix h2 / h3 with bookdown-style numbers (4.1, 4.1.2) in chapters that have a number."""
    flat: list[dict] = []
    c2 = 0
    for t2 in toc:
        for h2 in (t2.get("children") or []) if t2["level"] == 1 else [t2]:
            if h2["level"] != 2:
                continue
            c2 += 1
            n2 = f"{num}.{c2}" if num else ""
            flat.append({"id": h2["id"], "name": h2["name"], "level": 2, "num": n2})
            c3 = 0
            for h3 in h2.get("children") or []:
                if h3["level"] != 3:
                    continue
                c3 += 1
                n3 = f"{n2}.{c3}" if num else ""
                flat.append({"id": h3["id"], "name": h3["name"], "level": 3, "num": n3})
    if num:
        for h in flat:
            body = re.sub(rf'(<h{h["level"]} id="{re.escape(h["id"])}">)',
                          rf'\1<span class="secnum">{h["num"]}</span> ', body, count=1)
    return body, flat


def strip_tags(s: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", s))


def build() -> None:
    env = Environment(loader=FileSystemLoader(str(HERE / "templates")), autoescape=False,
                      trim_blocks=True, lstrip_blocks=True)
    page_tpl = env.get_template("page.html")
    nav = read_navigation()
    bench = json.loads((HERE / "data" / "benchmarks.json").read_text(encoding="utf-8"))
    css_v = hashlib.sha1((OUT / "assets" / "book.css").read_bytes()
                         + (OUT / "assets" / "book.js").read_bytes()).hexdigest()[:8]

    sidebar = []
    for item in BOOK:
        if "part" in item:
            sidebar.append({"part": item["part"]})
        else:
            sidebar.append({"slug": item["slug"], "title": item["title"], "num": item["num"],
                            "href": f"{item['slug']}.html" if item["slug"] != "index" else "./"})

    built = 0
    for k, ch in enumerate(CHAPTERS):
        if ch.get("static"):
            continue
        src = HERE / "chapters" / f"{ch['slug']}.md"
        meta, text = split_front_matter(src.read_text(encoding="utf-8"))
        meta = {**ch, **meta}
        chap = Chapter(meta, src)
        md = markdown.Markdown(extensions=["tables", "attr_list", "md_in_html", "footnotes", "sane_lists", "toc"],
                               extension_configs={"toc": {"permalink": "#", "permalink_class": "anchor",
                                                          "permalink_title": "Link to this section",
                                                          "toc_depth": "2-3"}})
        body = md.convert(chap.preprocess(text))
        body = chap.postprocess(body)
        n_out = len(chap.outputs)
        if n_out and n_out != len(chap.run_chunks):
            print(f"warning: {ch['slug']}: {n_out} stored outputs for {len(chap.run_chunks)} chunks", file=sys.stderr)
        body, toc = number_sections(body, md.toc_tokens, ch.get("num"))
        for t in toc:
            t["text"] = strip_tags(t["name"])
        prev_ch = next((c for c in reversed(CHAPTERS[:k]) if not c.get("hidden")), None)
        next_ch = CHAPTERS[k + 1] if k + 1 < len(CHAPTERS) else None
        charts = sorted(set(re.findall(r'data-chart="([^"]+)"', body)))
        page_data = {c: bench["charts"][c] for c in charts}
        title = meta.get("page_title") or meta["title"]
        html_out = page_tpl.render(
            slug=ch["slug"], num=ch.get("num"), title=title, heading=meta.get("heading", meta["title"]),
            description=meta.get("description", ""), lede=meta.get("lede", ""), body=body, toc=toc,
            sidebar=sidebar, nav=nav, css_v=css_v, is_home=ch["slug"] == "index",
            source_url=SOURCE_URL.format(slug=ch["slug"]), pkg_url=PKG_URL, pkg_version=PKG_VERSION,
            prev=({"href": (f"{prev_ch['slug']}.html" if prev_ch["slug"] != "index" else "./"),
                   "title": prev_ch["title"], "num": prev_ch.get("num")} if prev_ch else None),
            next=({"href": f"{next_ch['slug']}.html", "title": next_ch["title"], "num": next_ch.get("num")}
                  if next_ch else None),
            page_data=(json.dumps(page_data, separators=(",", ":")).replace("<", "\\u003c")
                       if page_data else ""),
            updated=bench.get("updated", ""),
        )
        (OUT / f"{ch['slug']}.html").write_text(html_out, encoding="utf-8", newline="\n")
        built += 1
        print(f"  {ch['slug']}.html  ({len(chap.run_chunks)} run chunks, {len(toc)} sections, charts: "
              f"{', '.join(charts) or '-'})")
    print(f"built {built} pages into {OUT}")
    build_report()


# --------------------------------------------------------------------------------------------------------------
# The technical report (appendix): report/report_source.html with the site's theme setting and links back
# --------------------------------------------------------------------------------------------------------------
REPORT_THEME_INIT = ('<script>(function(){try{var t=localStorage.getItem("theme");'
                     'if(t==="light"||t==="dark")document.documentElement.setAttribute("data-theme",t);}'
                     'catch(e){}})();</script>')

REPORT_TOGGLE_OLD = """(function () {
  const btn = document.getElementById('theme');
  const modes = ['auto', 'light', 'dark'];
  btn.addEventListener('click', function () {
    const root = document.documentElement;
    const cur = root.getAttribute('data-theme') || 'auto';
    const next = modes[(modes.indexOf(cur) + 1) % modes.length];
    if (next === 'auto') root.removeAttribute('data-theme'); else root.setAttribute('data-theme', next);
    btn.textContent = 'Theme: ' + next.charAt(0).toUpperCase() + next.slice(1);
  });
})();"""

# the site's two-state toggle: same localStorage key ("theme") and button text as cpan.ai and the guide
REPORT_TOGGLE_NEW = """(function () {
  const btn = document.getElementById('theme');
  const root = document.documentElement;
  const mq = window.matchMedia('(prefers-color-scheme: dark)');
  const current = function () { return root.getAttribute('data-theme') || (mq.matches ? 'dark' : 'light'); };
  const label = function () {
    const dark = current() === 'dark';
    btn.textContent = dark ? 'Light' : 'Dark';
    btn.setAttribute('aria-pressed', String(dark));
  };
  label();
  btn.addEventListener('click', function () {
    const next = current() === 'dark' ? 'light' : 'dark';
    root.setAttribute('data-theme', next);
    try { localStorage.setItem('theme', next); } catch (e) {}
    label();
  });
  mq.addEventListener('change', function () {
    let s = null;
    try { s = localStorage.getItem('theme'); } catch (e) {}
    if (s !== 'light' && s !== 'dark') label();
  });
})();"""


def build_report() -> None:
    src = (HERE / "report" / "report_source.html").read_text(encoding="utf-8")
    edits = [
        ('<meta name="viewport" content="width=device-width, initial-scale=1">',
         '<meta name="viewport" content="width=device-width, initial-scale=1">\n' + REPORT_THEME_INIT),
        ('<div class="eyebrow">Technical report &middot; pytlverse 0.1.0</div>',
         '<div class="eyebrow"><a href="./">pytlverse guide</a> &middot; <a href="/">cpan.ai</a> &middot; '
         'Technical report &middot; pytlverse 0.1.0</div>'),
        ('aria-label="Switch colour theme">Theme: Auto</button>',
         'aria-label="Switch between light and dark theme">Dark</button>'),
        (REPORT_TOGGLE_OLD, REPORT_TOGGLE_NEW),
    ]
    for old, new in edits:
        if src.count(old) != 1:
            raise SystemExit(f"report: expected one occurrence of {old[:60]!r}, found {src.count(old)}")
        src = src.replace(old, new)
    # the guide writes numeric ranges with a hyphen (19-20 s) and uses straight quotes; every &ndash; in the
    # report is a numeric range
    src = src.replace("&ndash;", "-").replace("&ldquo;", '"').replace("&rdquo;", '"')
    (OUT / "report.html").write_text(src, encoding="utf-8", newline="\n")
    print("  report.html  (technical report, theme synced with the site)")


if __name__ == "__main__":
    build()
