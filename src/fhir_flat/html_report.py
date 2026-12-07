"""Self-contained HTML report: inline SVG charts, tabs, light and dark, no external assets."""

from __future__ import annotations

import json
from html import escape
from typing import Any

from fhir_flat import __version__
from fhir_flat._style import CSS as BASE_CSS
from fhir_flat.analysis import Analysis
from fhir_flat.model import Issue, display_path
from fhir_flat.reports import NOTE
from fhir_flat.rules import RULES
from fhir_flat.util import num

EXTRA_CSS = """
.jl{font-family:Consolas,"Cascadia Mono",ui-monospace,monospace;font-size:12.5px;padding:0 6px;
border-radius:6px;white-space:pre;overflow-x:auto}
.jl .no{color:var(--muted);display:inline-block;width:2.6em;user-select:none}
#vfindings td{overflow-wrap:break-word}
.jl.bad{background:var(--bad);color:#fff;font-weight:600}
.jl.warn{background:var(--warn);color:#2b1d16;font-weight:600}
.jl.bad .no,.jl.warn .no{color:inherit;opacity:.7}
.vtabs{display:flex;flex-wrap:wrap;gap:6px;margin-bottom:12px}
.vtabs button{border:1px solid var(--edge);background:var(--pill);color:var(--ink);
border-radius:999px;padding:4px 12px;font:inherit;font-size:12px;cursor:pointer}
.vtabs button.on{background:var(--pill-on);color:var(--pill-on-ink)}
.vpanel h3{font-size:14px;margin:14px 0 4px}
.track{fill:var(--track)}
details{margin:6px 0}summary{cursor:pointer;font-size:13px}
.chart{overflow-x:auto}.chart svg{min-width:640px;display:block}
.jl .tag{font-size:11px;margin-left:10px;padding:0 6px;border-radius:999px;
border:1px solid currentColor;font-weight:600}
"""

JS = """
(function(){
var p=new URLSearchParams(location.search),t=p.get('theme');
if(t==='dark'||t==='light'){document.documentElement.setAttribute('data-theme',t);}
var tabs=['overview','views','completeness','drift','issues','viewer'];
function show(id){if(tabs.indexOf(id)<0)id='overview';
tabs.forEach(function(x){var s=document.getElementById(x);if(s)s.hidden=(x!==id);
var a=document.querySelector('nav a[href="#'+x+'"]');if(a)a.classList.toggle('on',x===id);});}
window.addEventListener('hashchange',function(){show(location.hash.slice(1));});
show(location.hash.slice(1)||p.get('tab')||'');window.scrollTo(0,0);
setTimeout(function(){window.scrollTo(0,0);},0);
document.getElementById('theme').addEventListener('click',function(){
var r=document.documentElement,d=r.getAttribute('data-theme');
var dark=d?d==='dark':matchMedia('(prefers-color-scheme: dark)').matches;
r.setAttribute('data-theme',dark?'light':'dark');});
document.querySelectorAll('#rfilter button').forEach(function(b){
b.addEventListener('click',function(){var r=b.getAttribute('data-k');
document.querySelectorAll('#rfilter button').forEach(function(x){x.classList.toggle('on',x===b);});
document.querySelectorAll('#issuetable tbody tr').forEach(function(tr){
tr.hidden=!(r==='all'||tr.getAttribute('data-rule')===r);});});});
document.querySelectorAll('#vfilter button').forEach(function(b){
b.addEventListener('click',function(){var v=b.getAttribute('data-v');
document.querySelectorAll('#vfilter button').forEach(function(x){x.classList.toggle('on',x===b);});
document.querySelectorAll('.vpanel').forEach(function(pn){
pn.hidden=pn.getAttribute('data-v')!==v;});});});
})();
"""

VIEWER_RULES = ("FF010", "FF006", "FF011")
CONTEXT = 7


def _e(v: object) -> str:
    return escape(str(v), quote=True)


def _tile(k: str, v: str, hi: bool = False) -> str:
    return (f'<div class="tile{" hi" if hi else ""}"><div class="k">{_e(k)}</div>'
            f'<div class="v">{_e(v)}</div></div>')


def _table(headers: list[str], rows: list[list[Any]], left: int = 1,
           ids: list[str] | None = None, table_id: str = "", raw: bool = False) -> str:
    head = "".join(f'<th scope="col" class="{"" if i < left else "n"}">{_e(h)}</th>'
                   for i, h in enumerate(headers))
    body = []
    for k, r in enumerate(rows):
        cells = "".join(f'<td class="{"" if i < left else "n"}">{c if raw else _e(c)}</td>'
                        for i, c in enumerate(r))
        attr = f' data-rule="{_e(ids[k])}"' if ids else ""
        body.append(f"<tr{attr}>{cells}</tr>")
    tid = f' id="{table_id}"' if table_id else ""
    return (f'<div class="scroll"><table{tid}><thead><tr>{head}</tr></thead>'
            f'<tbody>{"".join(body)}</tbody></table></div>')


def hbar(items: list[tuple[str, int, int]], aria: str, left: int = 112) -> str:
    """Horizontal bars from zero. Each item is (label, value, color index)."""
    if not items or max(v for _, v, _ in items) == 0:
        return '<p class="note">Nothing to show.</p>'
    w, right, row = 560, 44, 24
    h = 8 + row * len(items)
    top = max(v for _, v, _ in items)
    p = [f'<svg viewBox="0 0 {w} {h}" width="100%" role="img" aria-label="{_e(aria)}" '
         'xmlns="http://www.w3.org/2000/svg">']
    for i, (label, v, c) in enumerate(items):
        y = 4 + row * i
        bw = (w - left - right) * v / top
        p.append(f'<text class="muted" x="{left - 8}" y="{y + 15}" text-anchor="end">'
                 f'{_e(label)}</text><rect class="bar b{c}" x="{left}" y="{y + 3}" '
                 f'width="{max(bw, 1.5):.1f}" height="{row - 8}" rx="4"><title>{_e(label)}: {v}'
                 f'</title></rect><text x="{left + bw + 6:.1f}" y="{y + 15}">{v}</text>')
    return '<div class="chart">' + "".join(p) + "</svg></div>"


def fillbars(cols: list[dict[str, Any]], aria: str, rows: int) -> str:
    """Fill rate per column, 0 to 100 percent on a shared track."""
    w, left, right, row = 560, 132, 52, 22
    h = 8 + row * len(cols)
    span = w - left - right
    p = [f'<svg viewBox="0 0 {w} {h}" width="100%" role="img" aria-label="{_e(aria)}" '
         'xmlns="http://www.w3.org/2000/svg">']
    for i, c in enumerate(cols):
        y = 4 + row * i
        cls = "b2" if c["rate"] >= 0.95 else "b3" if c["rate"] >= 0.5 else "b4"
        p.append(f'<text class="muted" x="{left - 8}" y="{y + 14}" text-anchor="end">'
                 f'{_e(c["name"])}</text><rect class="track" x="{left}" y="{y + 3}" '
                 f'width="{span}" height="{row - 8}" rx="4"/><rect class="bar {cls}" '
                 f'x="{left}" y="{y + 3}" width="{max(span * c["rate"], 1.5):.1f}" '
                 f'height="{row - 8}" rx="4"><title>{_e(c["name"])}: {c["filled"]} of '
                 f'{rows}'
                 f'</title></rect><text x="{left + span + 6}" y="{y + 14}">'
                 f'{c["rate"]:.0%}</text>')
    return '<div class="chart">' + "".join(p) + "</svg></div>"


def json_lines(value: Any, marks: dict[tuple[Any, ...], str],
               ghosts: dict[tuple[Any, ...], list[tuple[str, str]]]) -> list[tuple[str, str]]:
    """Pretty JSON as (css class, text) lines; marked elements carry their class."""
    out: list[tuple[str, str]] = []

    def walk(v: Any, ptr: tuple[Any, ...], key: str | None, depth: int, tail: str) -> None:
        pad = "  " * depth
        k = f"{json.dumps(key)}: " if key is not None else ""
        cls = marks.get(ptr, "")
        g = ghosts.get(ptr, [])
        if isinstance(v, dict) and (v or g):
            out.append((cls, f"{pad}{k}{{"))
            n = len(v) + len(g)
            for i, (kk, vv) in enumerate(v.items()):
                walk(vv, ptr + (kk,), kk, depth + 1, "," if i < n - 1 else "")
            for j, (name, gc) in enumerate(g):
                out.append((gc, f'{pad}  "{name}": <missing>{"," if len(v) + j < n - 1 else ""}'))
            out.append(("", f"{pad}}}{tail}"))
        elif isinstance(v, list) and v:
            out.append((cls, f"{pad}{k}["))
            for i, vv in enumerate(v):
                walk(vv, ptr + (i,), None, depth + 1, "," if i < len(v) - 1 else "")
            out.append(("", f"{pad}]{tail}"))
        else:
            out.append((cls, f"{pad}{k}{json.dumps(v, ensure_ascii=False)}{tail}"))

    walk(value, (), None, 0, "")
    return out


def viewer_key(an: Analysis) -> tuple[str, str] | None:
    for rule in VIEWER_RULES:
        for i in an.issues:
            if i.rule == rule and i.key in an.item_by_key:
                return i.key
    return next((i.key for i in an.issues if i.key in an.item_by_key), None)


def viewer_html(an: Analysis) -> str:
    key = viewer_key(an)
    if not key:
        return '<p class="note">No flagged resource in this input.</p>'
    it = an.item_by_key[key]
    issues: list[Issue] = an.by_key[key]
    marks: dict[tuple[Any, ...], str] = {}
    ghosts: dict[tuple[Any, ...], list[tuple[str, str]]] = {}
    for i in issues:
        cls = "bad" if i.severity == "error" else "warn"
        if i.missing:
            ghosts.setdefault(i.ptr[:-1], []).append((str(i.ptr[-1]), cls))
        else:
            marks[i.ptr] = cls
    jl = json_lines(it.resource, marks, ghosts)
    keep = {n for n, (c, _) in enumerate(jl) if c}
    keep = {k for n in keep for k in range(max(n - CONTEXT, 0), n + CONTEXT + 1)} | {0}
    lines, last = "", -1
    for n, (c, t) in enumerate(jl):
        if n not in keep:
            continue
        if n != last + 1:
            lines += '<div class="jl"><span class="no"></span>...</div>'
        tag = f'<span class="tag">{"error" if c == "bad" else "warning"}</span>' if c else ""
        lines += f'<div class="jl {c}"><span class="no">{n + 1}</span>{_e(t)}{tag}</div>'
        last = n
    if last != len(jl) - 1:
        lines += '<div class="jl"><span class="no"></span>...</div>'
    # <wbr> after each dot lets a long element path break between names in the narrow panel.
    rows = [[_e(i.rule), _e(i.severity),
             _e(display_path(i.rtype, i.ptr)).replace(".", ".<wbr>") if i.ptr else "-",
             _e(i.text)] for i in issues]
    found = _table(["Rule", "Severity", "Element", "Text"], rows, 4, table_id="vfindings",
                   raw=True)
    where = f"{key[0]} {key[1]}".strip()
    return (f'<p class="note">{_e(it.rtype)} {_e(it.eid or "(no id)")} in {_e(where)}. '
            "Highlighted lines are the elements a rule flagged, tagged error or warning; a line "
            "marked missing shows where an element should be.</p>"
            '<div class="split"><div class="panel" style="margin:0">'
            f'{lines}</div><div class="panel" style="margin:0"><h2>Findings</h2>'
            f"{found}</div></div>")


def _view_panel(an: Analysis, c: dict[str, Any], first: bool) -> str:
    rows = [[x["name"], f'{x["filled"]}/{c["rows"]}', f'{x["rate"]:.0%}', x["distinct"],
             ", ".join(f"{v} ({n})" for v, n in x["top"])] for x in c["columns"]]
    codes = [[x["system"], x["code"], x["display"], x["count"]] for x in c["codes"]]
    cb = _table(["System", "Code", "Display", "Count"], codes, 3) if codes else \
        '<p class="note">No coded elements in this view.</p>'
    return (f'<div class="vpanel" data-v="{_e(c["view"])}"{"" if first else " hidden"}>'
            f'<h3>{_e(c["view"])}: {c["rows"]} {_e(c["resource"])} rows</h3>'
            f'{fillbars(c["columns"], "Fill rate per column in " + c["view"], c["rows"])}'
            f'<div class="legend"><span><span class="sw b2"></span>95% or more</span>'
            f'<span><span class="sw b3"></span>50% to 95%</span>'
            f'<span><span class="sw b4"></span>under 50%</span></div>'
            f'{_table(["Column", "Filled", "Rate", "Distinct", "Top values"], rows, 1)}'
            f'<h3>Top codes by system</h3>{cb}</div>')


def to_html(an: Analysis) -> str:
    t = an.totals
    tiles = "".join([
        _tile("Files", str(t["files"])), _tile("Bundles", str(t["bundles"])),
        _tile("Resources", num(t["resources"])), _tile("Rows flattened", num(t["flattened"])),
        _tile("Findings", str(t["issues"]), True),
        _tile("Error findings", str(t["errors"]), True),
        _tile("Warning findings", str(t["warnings"])),
        _tile("Resources with findings", str(t["flagged"]), True),
        _tile("Clean resources", str(t["clean"])),
        *([_tile("Not checked", str(t["unchecked"]))] if t["unchecked"] else [])])
    type_chart = hbar([(k, v, 1) for k, v in sorted(an.type_counts.items())],
                      "Resources by type")
    rule_chart = hbar([(f"{r} {RULES[r].severity}", an.rule_counts[r],
                        4 if RULES[r].severity == "error" else 3) for r in RULES],
                      "Findings by rule, labelled error or warning", 112) + (
        '<div class="legend"><span><span class="sw b4"></span>error</span>'
        '<span><span class="sw b3"></span>warning</span></div>')
    rule_rows = [[r.id, r.severity, r.title, an.rule_counts[r.id]] for r in RULES.values()]
    view_chart = hbar([(k, len(v[1]), 0) for k, v in an.tables.items()], "Rows per view")
    view_rows = [[k, an.views[k].resource, len(an.views[k].columns), len(v[1]),
                  ", ".join(an.views[k].required) or "-"] for k, v in an.tables.items()]
    maps = "".join(
        f"<details><summary>{_e(v.name)}: column mapping</summary>"
        + _table(["Column", "Path", "Resolves to"],
                 [[c.name, c.path, c.ref or ""] for c in v.columns], 3) + "</details>"
        for v in an.views.values())
    vbuttons = "".join(f'<button class="{"on" if i == 0 else ""}" data-v="{_e(c["view"])}">'
                       f'{_e(c["view"])}</button>' for i, c in enumerate(an.completeness))
    panels = "".join(_view_panel(an, c, i == 0) for i, c in enumerate(an.completeness))
    drift_rows = [[d.path, d.view, d.count, f"{d.file} {d.where}".strip()] for d in an.drift]
    drift_chart = hbar([(d.path, d.count, 3) for d in an.drift], "Drift paths by count", 170)
    filt = '<button class="on" data-k="all">all</button>' + "".join(
        f'<button data-k="{r}">{r}</button>' for r in RULES if an.rule_counts[r])
    issue_rows = [[i.file, i.where or "-", i.rtype or "-", i.rid or "-", i.rule, i.path or "-",
                   i.text] for i in an.issues]
    nav = "".join(f'<a href="#{k}">{v}</a>' for k, v in (
        ("overview", "Overview"), ("views", "Views"), ("completeness", "Completeness"),
        ("drift", "Drift"), ("issues", "Issues"), ("viewer", "Resource viewer")))
    head = ('<header><div><h1>fhir-flat report</h1><div class="sub">Synthetic FHIR R4-style '
            f'data, fhir-flat {__version__}</div></div><nav>{nav}'
            '<button id="theme" type="button">Theme</button></nav></header>')
    sections = f"""
<section id="overview"><div class="panel"><h2>Overview</h2><div class="tiles">{tiles}</div>
<p class="note">Findings are errors plus warnings. A resource with findings has at least one
finding or carries a drift path; clean resources are checked and have none.</p></div>
<div class="panel"><h2>Resources by type</h2>{type_chart}</div>
<div class="panel"><h2>Findings by rule</h2>{rule_chart}</div></section>
<section id="views" hidden><div class="panel"><h2>Views</h2>{view_chart}
{_table(["View", "Resource", "Columns", "Rows", "Required paths"], view_rows, 2)}</div>
<div class="panel"><h2>Column mappings</h2>{maps}</div></section>
<section id="completeness" hidden><div class="panel"><h2>Completeness</h2>
<p class="note">Fill rate is the share of rows where the column has a value. A reference column
counts as filled only when it resolves.</p><div class="vtabs" id="vfilter">{vbuttons}</div>
{panels}</div></section>
<section id="drift" hidden><div class="panel"><h2>Schema drift</h2>
<p class="note">Top-level elements present in the data that the view neither maps nor ignores,
reported once per path.</p>{drift_chart}
{_table(["Path", "View", "Resources", "First seen"], drift_rows, 2) if drift_rows else
 '<p class="note">No drift found.</p>'}</div></section>
<section id="issues" hidden><div class="panel"><h2>Rules</h2>
{_table(["Rule", "Severity", "Title", "Count"], rule_rows, 3)}</div>
<div class="panel"><h2>Every finding</h2><div class="filters" id="rfilter">{filt}</div>
{_table(["File", "Where", "Type", "Id", "Rule", "Path", "Text"], issue_rows, 7,
        [i.rule for i in an.issues], "issuetable")}</div></section>
<section id="viewer" hidden><div class="panel"><h2>Resource viewer</h2>{viewer_html(an)}
</div></section>"""
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width,initial-scale=1">'
            f"<title>fhir-flat report</title><style>{BASE_CSS}{EXTRA_CSS}</style></head><body>"
            f'<div class="wrap">{head}{sections}<footer>{_e(NOTE)}</footer></div>'
            f"<script>{JS}</script></body></html>\n")
