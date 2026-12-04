#!/usr/bin/env python3
"""Render an HTML preview from a taxed result JSON.

Features: original workbook order, aligned multi-candidate prices (①②③),
tax split + totals, confidence/source columns, in-page search, print-to-PDF CSS.
Only the Python standard library is required.
"""
import argparse
import html
import json

CIRCLED = "①②③④⑤⑥⑦⑧⑨⑩"
GRADE_CONF = {"A": 0.95, "B": 0.80, "C": 0.60, "D": 0.30}

CSS = """
:root{--ink:#1b2733;--sub:#5c6b7a;--line:#dbe2ea;--blue:#1a4f8a;--bg:#f4f7fa;--card:#fff;--soft:#eef4fb}
*{box-sizing:border-box}
body{font-family:"Microsoft YaHei","PingFang SC",system-ui,sans-serif;color:var(--ink);background:var(--bg);margin:0;padding:26px 22px 48px}
.wrap{max-width:2100px;margin:0 auto}
h1{font-size:23px;margin:0 0 6px;color:var(--blue)}
.chip{display:inline-block;padding:1px 8px;border-radius:10px;background:var(--soft);color:var(--blue);font-size:11px;margin-right:6px}
.cards{display:flex;gap:11px;flex-wrap:wrap;margin:16px 0 18px}
.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:13px 18px;min-width:112px;box-shadow:0 1px 3px rgba(20,40,70,.05)}
.card .n{font-size:24px;font-weight:700;color:var(--blue);line-height:1.2}
.card .l{font-size:12px;color:var(--sub);margin-top:4px}
.note{background:var(--soft);border-left:4px solid #4a86c5;border-radius:4px;padding:12px 16px;font-size:13px;line-height:1.85;margin:14px 0 16px}
.note b{color:var(--blue)}
.law{background:#eaf5ee;border-left:4px solid #2e8b57;border-radius:4px;padding:12px 16px;font-size:12.5px;line-height:1.9;margin:14px 0}
.law a{color:#1a5fa8;text-decoration:none}
.toolbar{display:flex;align-items:center;gap:10px;margin:0 0 10px;flex-wrap:wrap}
.toolbar input{width:320px;padding:8px 12px;border:1px solid var(--line);border-radius:7px;font-size:13px;outline:none;background:#fff}
.toolbar input:focus{border-color:#4a86c5;box-shadow:0 0 0 3px rgba(74,134,197,.13)}
.toolbar .hint{font-size:12px;color:var(--sub)}
.scroll{overflow:auto;background:var(--card);border:1px solid var(--line);border-radius:10px;max-height:78vh}
table{border-collapse:separate;border-spacing:0;width:100%;font-size:12px;background:var(--card)}
th{background:#eaf1f8;color:#20456e;text-align:left;padding:10px 9px;border-bottom:2px solid #c8d8e8;white-space:nowrap;position:sticky;top:0;z-index:2}
td{padding:9px;border-bottom:1px solid #edf1f5;vertical-align:top;line-height:1.6}
tr:hover td{background:#f8fbfe}
tr.sheet-start td{border-top:2px solid #bcd0e4}
.id,.qtycell{white-space:nowrap;color:var(--sub)}
.loc{font-family:Consolas,monospace;color:#3b6ea3;white-space:nowrap;font-size:11px}
.name{min-width:165px}
.name b{font-size:13px}
.param{color:var(--sub);font-size:11px;margin-top:3px;max-width:210px}
/* 统一候选块：每个报价占相同高度，跨列严格对齐 */
.cand{height:44px;padding:5px 0 4px;border-bottom:1px dashed #e9eef3;display:flex;flex-direction:column;justify-content:center;overflow:hidden}
.cand:last-child{border-bottom:0}
.cmain{white-space:nowrap;overflow:hidden;text-overflow:ellipsis;font-variant-numeric:tabular-nums}
.csub{font-size:10px;color:var(--sub);white-space:nowrap;overflow:hidden;text-overflow:ellipsis;line-height:13px;height:13px}
.mk{display:inline-block;min-width:17px;font-weight:700;color:#8b9bad;font-size:11px}
/* 估算价：依据全文展示，不截断、不定高 */
.est{height:auto;padding:7px 0;white-space:normal;word-break:break-all;font-size:11px;line-height:1.6;border-bottom:1px dashed #e9eef3}
.est:last-child{border-bottom:0}
.est .k{color:var(--blue);font-weight:700}
.est .q{display:block;margin-top:2px;padding:2px 6px;background:#fffaf0;border-left:3px solid #e3c27a;border-radius:3px;color:#7a4a12}
.est .m{color:var(--sub)}
.src.wide{max-width:320px;min-width:200px}
.note-cell.wide{max-width:440px;min-width:280px}
.num{white-space:nowrap;font-weight:700;min-width:100px}
.num.total{background:#fbfdff;min-width:112px}
.excl{color:#1a6b3c}
.incl{color:#1a4f8a}
.raw{min-width:170px;max-width:250px;color:#7a4a12;font-size:11px}
.manufacturer{min-width:135px;max-width:200px}
.status,.typecell{white-space:nowrap}
.typecell{font-size:11px;color:#5b4a86}
.typecell .r{display:inline-block;margin-top:3px;padding:1px 6px;border-radius:8px;background:#eef0f2;color:#4a5764;font-weight:700}
.sv{display:inline-block;padding:3px 8px;border-radius:10px;font-size:10.5px;font-weight:700}
.sv.v{background:#e8f2fe;color:#1d5a9c}
.sv.p{background:#fff3d6;color:#8a5a00}
.sv.u{background:#eef0f2;color:#5a6672}
.sv.t{background:#eef4fb;color:#4a6fa5}
.sv.e{background:#f3edf8;color:#6b4894}
.mtag{display:inline-block;padding:0 4px;border-radius:3px;font-size:10px;font-weight:700;background:#e3eefa;color:#1d5a9c;white-space:nowrap}
.mtag.cat{background:#f3edf8;color:#6b4894}
.ev{font-size:10px;white-space:nowrap}
.ev.ok{color:#1e7d3a}
.ev.wa{color:#9a6400}
.etype{display:inline-block;padding:2px 6px;border-radius:4px;font-size:10.5px;white-space:nowrap}
.etype.b-public{background:#e8f2fe;color:#1d5a9c}
.etype.b-est{background:#f3edf8;color:#6b4894}
.conf{display:inline-block;padding:2px 7px;border-radius:10px;font-size:11px;font-weight:700}
.conf.hi{background:#e6f4ea;color:#1e7d3a}
.conf.mid{background:#fff3d6;color:#9a6400}
.conf.low{background:#eef0f2;color:#66717c}
.src{min-width:145px;max-width:220px}
.src a{color:#1a5fa8;text-decoration:none}
.src a:hover{text-decoration:underline}
.note-cell{min-width:180px;max-width:280px;color:#4a5764;font-size:11px}
.disclaimer{margin-top:22px;padding:14px 18px;background:#fff8e6;border:1px solid #f0dfae;border-radius:8px;font-size:12px;line-height:1.95;color:#6b5620}
/* 打印 / 另存为 PDF：横向 A4、表头重复、内容不截断、保留配色 */
@page{size:A4 landscape;margin:10mm}
@media print{
:root{--bg:#fff}
*{ -webkit-print-color-adjust:exact!important; print-color-adjust:exact!important }
body{background:#fff;padding:0;font-size:10px}
.wrap{max-width:none}
.toolbar{display:none!important}
.scroll{overflow:visible!important;max-height:none!important;border:0;border-radius:0}
table{font-size:8.5px}
th{position:static!important;white-space:normal!important;padding:6px 5px!important}
td{padding:5px!important}
.num,.num.total,.raw,.manufacturer,.src,.note-cell,.name,.param{min-width:0!important;max-width:none!important}
.cand{height:auto!important;min-height:26px!important;overflow:visible!important}
tr{break-inside:avoid;page-break-inside:avoid}
thead{display:table-header-group}
.card{box-shadow:none}
.law,.note,.disclaimer{break-inside:avoid;page-break-inside:avoid}
a{color:#1a5fa8!important;text-decoration:none}
}
"""

JS = """
function filterRows(){
  var q=document.getElementById('q').value.trim().toLowerCase();
  var rows=document.querySelectorAll('#qlist tbody tr[data-row]');
  var n=0;
  rows.forEach(function(tr){
    var ok = !q || tr.getAttribute('data-search').indexOf(q)>=0;
    tr.style.display = ok ? '' : 'none';
    if(ok) n++;
  });
  document.getElementById('shown').textContent = n;
}
"""


def esc(v):
    return html.escape("" if v is None else str(v), quote=True)


def money(v):
    if v is None:
        return "—"
    try:
        return f"{float(v):,.2f}"
    except (TypeError, ValueError):
        return esc(v)


def qty_num(item):
    try:
        return float(str(item.get("qty") or "").replace(",", ""))
    except (TypeError, ValueError):
        return None


def total(price, qty):
    if price is None or qty is None:
        return None
    try:
        return round(float(price) * qty, 2)
    except (TypeError, ValueError):
        return None


def rng(a, b):
    if a is None and b is None:
        return "—"
    if a == b:
        return money(a)
    return f"{money(a)}–{money(b)}"


def cand(main_html, mark_n=None, sub="", title=None, sub_html=None):
    mk = (f'<span class="mk">{CIRCLED[mark_n - 1] if 1 <= mark_n <= len(CIRCLED) else "[" + str(mark_n) + "]"}</span>'
          if mark_n else "")
    title_txt = main_html if title is None else title
    sub_html = sub_html if sub_html is not None else (f'<div class="csub" title="{esc(sub)}">{esc(sub)}</div>' if sub else "")
    return (f'<div class="cand"><div class="cmain" title="{esc(title_txt)}">{mk}{main_html}</div>'
            f'{sub_html}</div>')


FULL, SNIPPET = "原文已核", "摘要线索"


def is_full(c):
    """True only when the candidate carries a verbatim quote from a page/attachment that was actually read."""
    return c.get("evidence_level") == FULL and bool(str(c.get("evidence_quote") or "").strip())


def match_tag(c):
    ml = str(c.get("match_level") or "未标注")
    return f'<span class="{"mtag cat" if ml == "同类" else "mtag"}">{esc(ml)}</span>'


def evidence_sub(c):
    """(html label, plain location, plain quote) describing how this candidate was verified."""
    loc = short(c.get("evidence_location"), 34)
    if is_full(c):
        return '<span class="ev ok">✓ 原文已核</span>', loc, str(c.get("evidence_quote") or "")
    return '<span class="ev wa">⚠ 仅搜索摘要</span>', loc, ""


def estimate_parts(ex):
    """(basis type, cited references) of an estimate; references fall back to the legacy joined-string form."""
    refs = [r for r in (ex.get("basis_refs") or []) if isinstance(r, dict)]
    if not refs:
        titles = [t for t in str(ex.get("source_title") or "").split("；") if t.strip()]
        urls = [u for u in str(ex.get("source_url") or "").split("；") if u.strip()]
        quote = str(ex.get("evidence_quote") or "").strip()
        refs = [{}]
        if titles or urls or quote:
            refs = [{"source_title": titles[i] if i < len(titles) else "",
                     "source_url": urls[i] if i < len(urls) else "",
                     "evidence_quote": quote if i == 0 else "",
                     "evidence_location": str(ex.get("evidence_location") or "") if i == 0 else "",
                     "evidence_level": ex.get("evidence_level"), "_legacy": True}
                    for i in range(max(len(titles), len(urls), 1))]
    return str(ex.get("basis_type") or "估算"), refs


def est_ref_mark(n):
    return f'<span class="mk">{CIRCLED[n - 1] if 1 <= n <= len(CIRCLED) else "[" + str(n) + "]"}</span>'


def estimate_source_html(ex):
    """来源列：每条依据一行，带编号、完整标题、可点击链接。"""
    _, refs = estimate_parts(ex)
    out = []
    for n, r in enumerate(refs, 1):
        links = source_links(r.get("source_url"))
        price = r.get("price")
        price_txt = f' · 依据价 {esc(price)}' if price not in (None, "") else ""
        out.append(f'<div class="est">{est_ref_mark(n)}{esc(r.get("source_title"))}{price_txt}'
                   f'<div class="m">{links}</div></div>')
    return "".join(out)


def estimate_basis_html(ex):
    """说明列：依据类型、推算过程、依据说明、每条依据的原文摘录。全部全文展示。"""
    etype, refs = estimate_parts(ex)
    cls_etype = ("b-public" if ("公开价" in etype or "中标" in etype or "同规格" in etype) else "b-est")
    lines = [f'<div class="est"><span class="etype {cls_etype}">{esc(etype)}</span> '
             f'<span class="m">示例，非实际报价</span></div>']
    calc = str(ex.get("basis_calc") or "").strip()
    if calc:
        lines.append(f'<div class="est"><span class="k">推算过程：</span>{esc(calc)}</div>')
    if str(ex.get("basis") or "").strip():
        lines.append(f'<div class="est"><span class="k">依据说明：</span>{esc(ex.get("basis"))}</div>')
    for n, r in enumerate(refs, 1):
        quote = str(r.get("evidence_quote") or "").strip()
        if not quote:
            continue
        loc = str(r.get("evidence_location") or "").strip()
        level = r.get("evidence_level")
        ev = '<span class="ev ok">✓ 原文已核</span>' if level == FULL else (
            '<span class="ev wa">⚠ 仅搜索摘要</span>' if level == SNIPPET else "")
        head = (f'{est_ref_mark(n)}<span class="k">原文摘录</span>'
                f'{" · " + esc(r.get("source_title")) if r.get("source_title") else ""}'
                f'{" · " if loc else ""}{esc(loc)}{"　" if ev else ""}{ev}')
        lines.append(f'<div class="est">{head}<span class="q">{esc(quote)}</span></div>')
    return "".join(lines), len(lines)


def search_log_text(item, limit=4):
    log = item.get("search_log") or []
    qs = [str(q.get("query") if isinstance(q, dict) else q or "").strip() for q in log]
    qs = [q for q in qs if q]
    if not qs:
        return ""
    more = f" 等 {len(qs)} 组检索" if len(qs) > limit else ""
    return short("已检索：" + "；".join(qs[:limit]) + more, 120)


def best_confidence(item):
    if item["status"] == "example":
        return (item.get("example") or {}).get("confidence")
    cands = item.get("candidates") or []
    vals = [c.get("confidence") for c in cands if c.get("confidence") is not None]
    if vals:
        return max(vals)
    grades = [GRADE_CONF.get(c.get("source_grade")) for c in cands]
    grades = [g for g in grades if g is not None]
    return max(grades) if grades else None


def cand_confidence(c):
    """Per-candidate confidence: explicit value wins, else source-grade default."""
    v = c.get("confidence")
    if v is None:
        v = GRADE_CONF.get(c.get("source_grade"))
    try:
        label = f"置信度 {float(v):.2f}（{c.get('source_grade') or '?'} 级来源）"
    except (TypeError, ValueError):
        label = "置信度 —"
    return badge(v), label


def badge(v):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return "—"
    cls = "hi" if f >= 0.8 else ("mid" if f >= 0.5 else "low")
    return f'<span class="conf {cls}">{f:.2f}</span>'


def short(v, limit=90):
    s = " ".join(str(v or "").split())
    return esc(s[:limit] + ("…" if len(s) > limit else ""))


def source_links(text):
    if not text:
        return "—"
    out = []
    for p in str(text).split("；"):
        p = p.strip()
        if p.startswith(("http://", "https://")):
            out.append(f'<a href="{esc(p)}" target="_blank" rel="noopener">来源链接</a>')
        elif p:
            out.append(esc(p))
    return "<br>".join(out) or "—"


def rate_label(items):
    rates = sorted({round(float(i.get("tax_rate") or 0) * 100)
                    for i in items if i.get("tax_rate") is not None})
    if not rates:
        return "—"
    return " / ".join(f"{r:g}%" for r in rates)


def build_rows(items):
    rows = []
    prev_sheet = None
    for item in items:
        sheet = item["locator"].split("!")[0]
        start = sheet != prev_sheet
        prev_sheet = sheet
        cls = ' class="sheet-start"' if start else ""
        qty = qty_num(item)
        head = (
            f'<td class="id">{esc(item["id"])}</td>'
            f'<td class="loc">{esc(item["locator"].split(":")[0])}</td>'
            f'<td class="name"><b>{esc(item["name"])}</b>'
            f'<div class="param">{short(item.get("param"), 68)}</div></td>'
            f'<td class="qtycell">{esc(item["qty"])} {esc(item["unit"])}</td>'
        )
        rate_txt = f'{float(item.get("tax_rate", 0)) * 100:g}%'
        type_cell = (f'<td class="typecell">{esc(item.get("item_type"))}'
                     f'<div class="r">{rate_txt}</div></td>')
        ex_i = item.get("example") or {}
        search = " ".join(
            [str(item.get(k) or "") for k in ("id", "locator", "name", "param", "qty", "unit", "item_type", "item_note")]
            + [str(ex_i.get(k) or "") for k in ("basis_type", "basis", "basis_calc")]).lower()

        if item["status"] == "verified":
            ex_l, in_l, tex_l, tin_l, raw_l, src_l, note_l = [], [], [], [], [], [], []
            manufacturer_l = []
            cands = item.get("candidates") or []
            for idx, c in enumerate(cands, 1):
                pe, pi = c.get("price_excl"), c.get("price_incl")
                ex_l.append(cand(money(pe), idx))
                in_l.append(cand(money(pi), idx))
                tex_l.append(cand(money(total(pe, qty)), idx))
                tin_l.append(cand(money(total(pi, qty)), idx))
                raw_l.append(cand(short(c.get("raw_price_text"), 60), idx,
                                  short(c.get("conversion_note"), 46)))
                manufacturer = " ".join(str(c.get("manufacturer") or "").split())
                manufacturer_l.append(cand(esc(manufacturer or "—"), idx, title=manufacturer))
                if manufacturer:
                    search += " " + manufacturer.lower()
                src_l.append(cand(source_links(c.get("source_url")), idx,
                                  f'{short(c.get("source_title"), 24)} · {esc(c.get("source_grade"))}级 · {esc(c.get("captured_at"))}'))
                note = "；".join(p for p in [str(c.get("note") or ""), str(c.get("price_type") or "")] if p)
                ev_label, loc, quote = evidence_sub(c)
                note_l.append(cand(f'{match_tag(c)} {short(note, 56) or "—"}', idx,
                                   sub_html=f'<div class="csub">{ev_label}{" · " + esc(loc) if loc else ""}</div>',
                                   title=("原文摘录：" + quote) if quote else "仅有搜索摘要，未核对原文"))
            full = any(is_full(c) for c in cands)
            price_cells = (
                f'<td class="num excl">{"".join(ex_l) or "—"}</td>'
                f'<td class="num incl">{"".join(in_l) or "—"}</td>'
                f'<td class="num total excl">{"".join(tex_l) or "—"}</td>'
                f'<td class="num total incl">{"".join(tin_l) or "—"}</td>'
                f'<td class="raw">{"".join(raw_l) or "—"}</td>'
            )
            manufacturer_cell = f'<td class="manufacturer">{"".join(manufacturer_l) or "—"}</td>'
            status_cell = (f'<td class="status"><span class="sv {"v" if full else "p"}">'
                           f'{"公开价核实" if full else "线索待核实"}</span></td>')
            conf_l = []
            for idx, c in enumerate(item.get("candidates") or [], 1):
                b, t = cand_confidence(c)
                conf_l.append(cand(b, idx, title=t))
            conf_cell = f'<td>{"".join(conf_l) or badge(best_confidence(item))}</td>'
            comparison_note = str(item.get("comparison_note") or "").strip()
            if comparison_note:
                note_l.append(f'<div class="est">横向比价：{esc(comparison_note)}</div>')
            tail = (
                f'<td class="src">{"".join(src_l) or "—"}</td>'
                f'<td class="note-cell">{"".join(note_l) or "—"}</td>'
            )
        else:
            ex = item.get("example") or {}
            manufacturer = " ".join(str(item.get("manufacturer") or "").split())
            manufacturer_cell = f'<td class="manufacturer">{cand(esc(manufacturer or "—"), title=manufacturer)}</td>'
            if manufacturer:
                search += " " + manufacturer.lower()
            if item["status"] == "example":  # estimate: price derived from cited public prices, basis shown in full
                basis_html, n_basis = estimate_basis_html(ex)
                lo, hi = ex.get("price_low_excl"), ex.get("price_high_excl")
                ilo, ihi = ex.get("price_low_incl"), ex.get("price_high_incl")
                price_cells = (
                    f'<td class="num excl">{cand(rng(lo, hi))}</td>'
                    f'<td class="num incl">{cand(rng(ilo, ihi))}</td>'
                    f'<td class="num total excl">{cand(rng(total(lo, qty), total(hi, qty)))}</td>'
                    f'<td class="num total incl">{cand(rng(total(ilo, qty), total(ihi, qty)))}</td>'
                    f'<td class="raw">{cand(short(ex.get("price_text"), 60), sub=short(ex.get("tax_assumption"), 46))}</td>'
                )
                status_cell = '<td class="status"><span class="sv e">估算价</span></td>'
                conf_cell = f'<td>{badge(ex.get("confidence"))}</td>'
                tail = (
                    f'<td class="src wide">{estimate_source_html(ex) or "—"}</td>'
                    f'<td class="note-cell wide">{basis_html or "—"}</td>'
                )
            elif item["status"] == "pending":  # not searched yet (batched runs): must not look like "not found"
                blank = '<td class="num">—</td>'
                price_cells = (
                    f'{blank}{blank}<td class="num total excl">—</td><td class="num total incl">—</td><td class="raw">—</td>'
                )
                status_cell = '<td class="status"><span class="sv t">待询价</span></td>'
                conf_cell = '<td>—</td>'
                why = str(item.get("item_note") or "").strip() or "尚未询价（分批执行，待确认口径后继续）"
                tail = (f'<td class="src">—</td>'
                        f'<td class="note-cell">{cand(short(why, 120))}</td>')
            else:  # unmatched: no public price at all, not even one usable as an estimate basis
                blank = '<td class="num">—</td>'
                price_cells = (
                    f'{blank}{blank}<td class="num total excl">—</td><td class="num total incl">—</td><td class="raw">—</td>'
                )
                status_cell = '<td class="status"><span class="sv u">未查到</span></td>'
                conf_cell = '<td>—</td>'
                why = str(item.get("item_note") or "").strip() or "三轮检索（含公告附件）并扩大同类范围后，未找到任何可引用的公开价格，无法给出有依据的估算，建议人工询价"
                tail = (f'<td class="src">—</td>'
                        f'<td class="note-cell">{cand(short(why, 120), sub=search_log_text(item))}</td>')
        rows.append(f'<tr data-row="1" data-search="{esc(search)}"{cls}>'
                    f'{head}{price_cells}{manufacturer_cell}{status_cell}{type_cell}{conf_cell}{tail}</tr>')
    return rows


def main():
    ap = argparse.ArgumentParser(description="Render HTML preview from a taxed result JSON.")
    ap.add_argument("--input", required=True, help="taxed result JSON (from apply_tax.py)")
    ap.add_argument("--out", required=True, help="output .html path")
    ap.add_argument("--title", default="询价结果", help="project title")
    ap.add_argument("--tip", default="", help="optional project-specific note shown at the bottom")
    args = ap.parse_args()

    with open(args.input, encoding="utf-8") as f:
        data = json.load(f)
    items = data["items"]
    tax_summary = data["tax_summary"]
    verified = [i for i in items if i["status"] == "verified"]
    examples = [i for i in items if i["status"] == "example"]
    unmatched = [i for i in items if i["status"] == "unmatched"]
    pending_quote = [i for i in items if i["status"] == "pending"]
    # "公开价核实" is earned: at least one candidate must carry a verbatim quote from a page that was read.
    full_verified = [i for i in verified
                     if any(is_full(c) for c in (i.get("candidates") or []))]
    pending = [i for i in verified if i not in full_verified]
    n_candidates = sum(len(i.get("candidates") or []) for i in verified)
    rows = build_rows(items)

    cats = "　".join(f'<span class="chip">{esc(k)} <b>{v}</b> 条</span>'
                    for k, v in tax_summary["by_category"].items())
    cat_text = "、".join(f"{k} {v} 条" for k, v in tax_summary["by_category"].items())
    laws = "".join(f'<a href="{esc(u)}" target="_blank" rel="noopener">[{n}] {esc(t)}</a>　'
                   for n, t, u in [
                       ("1", "增值税法解读（国家税务总局）", tax_summary["sources"][0]),
                       ("2", "增值税法实施近3个月（国家税务总局）", tax_summary["sources"][1]),
                       ("3", "价税分离公式（税务税费知识库）", tax_summary["sources"][2]),
                       ("4", "政府采购要求报含税价（中国政府采购网）", tax_summary["sources"][3]),
                   ])
    tip_html = (f'<br><b>重点提示：</b>{esc(args.tip)}' if args.tip else "")
    rate = rate_label(items)

    doc = f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(args.title)} — 含税/不含税分列与总价</title>
<style>{CSS}</style></head><body><div class="wrap">
<h1>{esc(args.title)} — 含税 / 不含税分列清单</h1>
<div class="cards">
<div class="card"><div class="n">{len(items)}</div><div class="l">设备条目</div></div>
<div class="card"><div class="n">{n_candidates}</div><div class="l">公开价格候选</div></div>
<div class="card"><div class="n">{len(full_verified)}</div><div class="l">公开价核实</div></div>
<div class="card"><div class="n">{len(pending)}</div><div class="l">线索待核实</div></div>
<div class="card"><div class="n">{len(examples)}</div><div class="l">估算价（附依据）</div></div>
<div class="card"><div class="n">{len(unmatched)}</div><div class="l">未查到</div></div>
<div class="card"><div class="n">{len(pending_quote)}</div><div class="l">待询价</div></div>
<div class="card"><div class="n">{esc(rate)}</div><div class="l">本项目适用税率</div></div>
</div>
<div class="law"><b>税率依据：</b>《中华人民共和国增值税法》自 <b>2026-01-01</b> 施行，维持 <b>13% / 9% / 6%</b> 三档税率，简易计税征收率 3%。本项目条目分类：{esc(cat_text)}；按主要业务适用对应税率（第十三条），随货附带服务按主业计税。<br>
<b>换算公式</b>（实施条例第十六条）：不含税 = 含税 ÷ (1 + 税率)。<b>总价 = 对应单价 × 数量</b>，含税/不含税分别计算；区间估算价按上下限分别乘数量得到区间总价。<br>
<b>来源：</b>{laws}</div>
<div class="note"><b>含税口径假设：</b>公开渠道价格（政府采购中标/合同价、电商标价）通常按<b>价税合计</b>报出，故视为含税价反算不含税价；"来源标价"为网页原样抄录的报价文字，用来核对出处与配置。若来源或合同明确为不含税价，请以原文为准重新换算。<br>
<b>分类统计：</b>{cats}<br>
<b>公开价格候选：</b>同一设备从公开渠道检索到的每一条价格记录，均来自真实页面并附来源链接；同一设备可能有多条（不同品牌/型号/来源），全部列出供比对，不自动取平均或最低价。<br>
<b>公开价核实：</b>该设备至少有一条候选已打开来源页或公告附件，价格可在原文中逐字核对；"说明"列标注匹配等级与核验等级，鼠标悬停可见原文摘录。正式报价前仍建议人工复核。<br>
<b>匹配等级：</b>每条候选标注与本条设备的关系——<b>完全匹配</b>（品牌、型号逐字一致）、<b>同系列</b>（同品牌同系列，后缀或配置不同，差异见说明）、<b>参数匹配</b>（原表无型号，按关键参数逐项对应）、<b>同类</b>（仅品类相同，只作参考，置信度不超过 0.30）。拿不准时取低一级。<br>
<b>核验等级：</b><span class="ev ok">✓ 原文已核</span>（已打开来源页或公告附件，价格逐字核对）；<span class="ev wa">⚠ 仅搜索摘要</span>（只看到搜索结果摘要、未核对原文，置信度不超过 0.20）。一条设备的全部候选都只是摘要时，状态显示"线索待核实"。<br>
<b>估算价：</b>未找到精确匹配时<b>必须给出</b>的估算区间，但估算不是凭空来的——每条都落在真实公开价格上：「说明 / 依据」列全文写明<b>依据类型、推算过程、依据说明、每条依据的原文摘录</b>，「来源」列给出依据链接与依据价；估算区间须落在依据价格的 0.5–2 倍内（由门禁脚本逐条核对）。标注"示例，非实际报价"，置信度不超过 0.30（成本构成估算不超过 0.20），仅供内部估算。<br>
<b>未查到：</b>三轮检索（含公告附件）并扩大同类范围后，连可作为估算依据的公开价格都没有找到；价格留空并记录已检索范围，建议人工询价。<br>
<b>待询价：</b>尚未检索的条目（条目较多时分批执行），检索后状态会更新；它不等于"未查到"。<br>
<b>置信度说明：</b>综合来源可靠性与时效，0–1 越高越可信。等级基准 A=0.95、B=0.80、C=0.60、D=0.30，再乘时效系数（30 天内 1.0、31–90 天 0.9、91–180 天 0.75、超过 180 天 0.5）：<span class="conf hi">≥0.80 高</span>（厂商官网等 A 级来源、时效 30 天内的 B 级中标记录）、<span class="conf mid">0.50–0.79 中</span>（第三方平台 C 级、时效较长的 B 级记录）、<span class="conf low">&lt;0.50 低</span>（论坛等 D 级来源；估算价 ≤0.30、其中成本构成估算 ≤0.20，已标"示例，非实际报价"；「同类」候选 ≤0.30，「仅搜索摘要」候选 ≤0.20）。同一设备多条报价时，<b>①②③…</b> 为候选编号，各价格列按编号横向对应，<b>置信度逐条标注</b>（每条候选各自的来源等级，不共用一个值）。<br>
<b>候选顺序：</b>①②③ 先按<b>核验等级</b>（已打开原文核对的排在「仅搜索摘要」之前），同层级内先保留同项目明细，再按<b>设备匹配度</b>排列，再按<b>来源等级 A/B/C/D</b>（政采/官网优先于电商）与<b>置信度</b>降序；<b>非按价格排序</b>，也不自动取最低价。<b>匹配度与置信度是两个独立维度</b>：① 表示「证据已核实且最贴合本设备」，<b>不等于置信度数值最高</b>——A 级官网的同系列价可达 0.95，可能高于参数逐项对应但来自 B 级政采公告的 0.80；「仅搜索摘要」候选强制 ≤0.20、「同类」候选 ≤0.30。采用前请核对来源页的型号、配置与计价口径（单价／整套总价）。</div>
<div class="toolbar"><input id="q" type="search" placeholder="搜索设备名称 / 参数 / 厂家 / 定位" oninput="filterRows()">
<span class="hint">当前显示 <b id="shown">{len(items)}</b> / {len(items)} 条（搜索仅用于定位，不改变原表顺序）</span></div>
<div class="scroll"><table id="qlist"><thead><tr>
<th>序号</th><th>原表定位</th><th>设备名称 / 关键参数</th><th>数量</th>
<th>不含税单价</th><th>含税单价</th><th>不含税总价</th><th>含税总价</th><th>来源标价</th>
<th>设备厂家</th>
<th>状态</th><th>物品类型 / 税率</th><th>置信度</th><th>来源</th><th>说明 / 依据</th>
</tr></thead><tbody>{''.join(rows)}</tbody></table></div>
<div class="disclaimer"><b>使用边界：</b>价格按国家法定税率由公开价反算，总价由单价乘数量得出，仅供内部估算与方案比较，<b>不构成对外报价或商务承诺</b>。正式报价须以合同约定税率、发票类型及供应商报价为准，并经商务/财务复核。<br>
<b>说明：</b>小规模纳税人适用 3% 征收率，本项目按条目对应税率测算；同一设备多条候选时存在多组总价，汇总前需先确定采用的报价。{tip_html}</div>
</div><script>{JS}</script></body></html>"""
    with open(args.out, "w", encoding="utf-8") as f:
        f.write(doc)
    print(json.dumps({"out": args.out, "rows": len(rows), "verified": len(verified),
                      "full_verified": len(full_verified), "pending": len(pending),
                      "examples": len(examples), "unmatched": len(unmatched),
                      "pending_quote": len(pending_quote)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
