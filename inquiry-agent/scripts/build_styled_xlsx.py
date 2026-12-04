#!/usr/bin/env python3
"""按 HTML 预览的内容列生成带样式的 xlsx 询价清单。

依赖：openpyxl（可选增强；无 openpyxl 时降级为普通表格，HTML 预览照常交付）。
用法：
  python scripts/build_styled_xlsx.py --input <taxed.json> --out <清单.xlsx> [--title "项目名"]
输出：
  Sheet1「询价清单」：15 列，一个设备一行，多候选以 ①②③ 编号在单元格内堆叠对齐。
  Sheet2「说明」：税率依据、换算公式、含税口径假设、分类统计、置信度说明、来源链接、使用边界。
"""
import argparse
import json
from datetime import date

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

CIRCLED = "①②③④⑤⑥⑦⑧⑨⑩"
GRADE_CONF = {"A": 0.95, "B": 0.80, "C": 0.60, "D": 0.30}
SOURCE_LABELS = [
    "增值税法解读（国家税务总局）",
    "增值税法实施近3个月（国家税务总局）",
    "价税分离公式（税务税费知识库）",
    "政府采购要求报含税价（中国政府采购网）",
]

HEADERS = [
    "序号", "原表定位", "设备名称 / 关键参数", "数量",
    "不含税单价", "含税单价", "不含税总价", "含税总价", "来源标价", "设备厂家",
    "状态", "物品类型 / 税率", "置信度", "来源", "说明 / 依据",
]
WIDTHS = [6, 17, 36, 9, 14, 14, 16, 16, 42, 28, 13, 16, 9, 42, 48]

HEAD_FILL = PatternFill("solid", fgColor="20456E")
HEAD_FONT = Font(name="微软雅黑", size=10, bold=True, color="FFFFFF")
BORDER = Border(*[Side(style="thin", color="D9E2EC")] * 4)
GREEN = Font(name="微软雅黑", size=10, color="1A6B3C", bold=True)
BLUE = Font(name="微软雅黑", size=10, color="1A4F8A", bold=True)
BODY = Font(name="微软雅黑", size=10, color="1B2733")
V_FILL = PatternFill("solid", fgColor="E8F2FE")
P_FILL = PatternFill("solid", fgColor="FFF3D6")
E_FILL = PatternFill("solid", fgColor="F3EDF8")
U_FILL = PatternFill("solid", fgColor="EEF0F2")
P_FILL_QUOTE = PatternFill("solid", fgColor="EEF4FB")
TOTAL_FILL = PatternFill("solid", fgColor="F7FAFD")
CONF_HI = PatternFill("solid", fgColor="E6F4EA")
CONF_MID = PatternFill("solid", fgColor="FFF3D6")
CONF_LOW = PatternFill("solid", fgColor="EEF0F2")

FULL, SNIPPET = "原文已核", "摘要线索"
STATUS_STYLE = {  # status key -> (label, fill, font colour)
    "verified": ("公开价核实", V_FILL, "1D5A9C"),
    "quote_pending": ("线索待核实", P_FILL, "8A5A00"),
    "example": ("估算价", E_FILL, "6B4894"),
    "unmatched": ("未查到", U_FILL, "5A6672"),
    "pending": ("待询价", P_FILL_QUOTE, "4A6FA5"),
}
LINES_PER_CAND = 3  # 说明列每个候选最多三行：说明 / 核验等级·位置 / 原文摘录


def is_full(c):
    """True only when the candidate carries a verbatim quote from a page/attachment that was actually read."""
    return c.get("evidence_level") == FULL and bool(str(c.get("evidence_quote") or "").strip())


def search_log_text(item, limit=4):
    log = item.get("search_log") or []
    qs = [str(q.get("query") if isinstance(q, dict) else q or "").strip() for q in log]
    qs = [q for q in qs if q]
    if not qs:
        return ""
    more = f" 等 {len(qs)} 组检索" if len(qs) > limit else ""
    return short("已检索：" + "；".join(qs[:limit]) + more, 120)


def mark(n):
    return CIRCLED[n - 1] if 1 <= n <= len(CIRCLED) else f"[{n}]"


def money(v):
    if v is None:
        return "—"
    try:
        return f"{float(v):,.2f}"
    except (TypeError, ValueError):
        return str(v)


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
    return money(a) if a == b else f"{money(a)}–{money(b)}"


def short(v, limit=90):
    s = " ".join(str(v or "").split())
    return s[:limit] + ("…" if len(s) > limit else "")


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


def build_row(item):
    qty = qty_num(item)
    name = f"{item['name']}\n{short(item.get('param'), 68)}"
    rate = f"{float(item.get('tax_rate') or 0) * 100:g}%"
    type_cell = f"{item.get('item_type') or '—'}\n{rate}"
    conf = best_confidence(item)
    conf_txt = f"{conf:.2f}" if isinstance(conf, (int, float)) else "—"
    manufacturer = " ".join(str(item.get("manufacturer") or "").split()) or "—"

    if item["status"] == "verified":
        cands = item.get("candidates") or []
        ex_l, in_l, tex_l, tin_l, raw_l, src_l, note_l, conf_l = [], [], [], [], [], [], [], []
        manufacturer_l = []
        first_url = ""
        for idx, c in enumerate(cands, 1):
            pe, pi = c.get("price_excl"), c.get("price_incl")
            ex_l.append(f"{mark(idx)} {money(pe)}")
            in_l.append(f"{mark(idx)} {money(pi)}")
            tex_l.append(f"{mark(idx)} {money(total(pe, qty))}")
            tin_l.append(f"{mark(idx)} {money(total(pi, qty))}")
            raw_l.append(f"{mark(idx)} {short(c.get('raw_price_text'), 60)}\n"
                         f"   {short(c.get('conversion_note'), 46)}")
            candidate_manufacturer = " ".join(str(c.get("manufacturer") or "").split()) or "—"
            manufacturer_l.append(f"{mark(idx)} {candidate_manufacturer}")
            url = str(c.get("source_url") or "")
            if url and not first_url:
                first_url = url
            src_l.append(f"{mark(idx)} {short(c.get('source_title'), 24)} · "
                         f"{c.get('source_grade')}级 · {c.get('captured_at')}\n   {url}")
            note = "；".join(dict.fromkeys(p for p in [str(c.get("note") or ""),
                                                      str(c.get("match_note") or ""),
                                                      str(c.get("price_type") or "")] if p))
            ml = str(c.get("match_level") or "未标注")
            ev = "✓ 原文已核" if is_full(c) else "⚠ 仅搜索摘要"
            loc = short(c.get("evidence_location"), 40)
            quote = short(c.get("evidence_quote"), 120)
            note_lines = [f"{mark(idx)} [{ml}] {short(note, 62) or '—'}",
                          f"   {ev}" + (f" · {loc}" if loc else "")]
            if quote:
                note_lines.append(f"   原文：{quote}")
            note_l.append("\n".join(note_lines))
            cv = c.get("confidence")
            if cv is None:
                cv = GRADE_CONF.get(c.get("source_grade"))
            conf_l.append(f"{mark(idx)} {cv:.2f}" if isinstance(cv, (int, float)) else f"{mark(idx)} —")
        key = "verified" if any(is_full(c) for c in cands) else "quote_pending"
        comparison_note = str(item.get("comparison_note") or "").strip()
        if comparison_note:
            note_l.append(f"横向比价：{comparison_note}")
        return {
            "values": [item["id"], item["locator"].split(":")[0], name,
                       f"{item['qty']} {item['unit']}",
                       "\n".join(ex_l) or "—", "\n".join(in_l) or "—",
                       "\n".join(tex_l) or "—", "\n".join(tin_l) or "—",
                       "\n".join(raw_l) or "—", "\n".join(manufacturer_l) or "—", STATUS_STYLE[key][0], type_cell,
                       "\n".join(conf_l) or conf_txt,
                       "\n".join(src_l) or "—", "\n".join(note_l) or "—"],
            "status": key, "conf": conf, "n": len(cands), "url": first_url,
            "lines": len(cands) * LINES_PER_CAND + (1 + len(comparison_note) // 22 if comparison_note else 0),
        }

    if item["status"] == "example":
        ex = item.get("example") or {}
        lo, hi = ex.get("price_low_excl"), ex.get("price_high_excl")
        ilo, ihi = ex.get("price_low_incl"), ex.get("price_high_incl")
        etype = ex.get("basis_type") or "估算"
        url = str(ex.get("source_url") or "").split("；")[0].strip()
        # 依据全文展示：来源列每条依据一行，说明列 = 类型 / 推算过程 / 依据说明 / 各依据原文摘录
        refs = [r for r in (ex.get("basis_refs") or []) if isinstance(r, dict)]
        src_lines, basis_lines = [], [etype, f"推算过程：{ex.get('basis_calc') or '—'}",
                                      f"依据说明：{ex.get('basis') or '—'}"]
        for n, r in enumerate(refs, 1):
            price = r.get("price")
            src_lines.append(f"{mark(n)} {r.get('source_title') or ''}"
                             + (f" · 依据价 {price}" if price not in (None, "") else "")
                             + f"\n   {str(r.get('source_url') or '').split('；')[0].strip()}")
            if str(r.get("evidence_quote") or "").strip():
                loc = str(r.get("evidence_location") or "").strip()
                ev = "✓ 原文已核" if r.get("evidence_level") == FULL else (
                    "⚠ 仅搜索摘要" if r.get("evidence_level") == SNIPPET else "")
                basis_lines.append(f"{mark(n)} 原文摘录" + (f"（{loc}）" if loc else "")
                                   + (f" {ev}" if ev else "") + f"：{r.get('evidence_quote')}")
        if not src_lines:  # older result files: joined-string form
            src_lines = [f"{ex.get('source_title') or ''}\n   {url}"]
            if str(ex.get("evidence_quote") or "").strip():
                basis_lines.append(f"原文摘录：{ex.get('evidence_quote')}")
        return {
            "values": [item["id"], item["locator"].split(":")[0], name,
                       f"{item['qty']} {item['unit']}",
                       rng(lo, hi), rng(ilo, ihi),
                       rng(total(lo, qty), total(hi, qty)),
                       rng(total(ilo, qty), total(ihi, qty)),
                       f"{ex.get('price_text') or ''}\n   {ex.get('tax_assumption') or ''}",
                       manufacturer, STATUS_STYLE["example"][0], type_cell, conf_txt,
                       "\n".join(src_lines) or "—",
                       "\n".join(basis_lines)],
            "status": "example", "conf": conf, "n": 1, "url": url,
            "lines": max(len(src_lines) * 2 + sum(len(str(s)) // 20 for s in src_lines),
                         sum(1 + len(str(s)) // 22 for s in basis_lines)),
        }

    # unmatched: no public price at all, not even one usable as an estimate basis
    if item["status"] == "pending":  # not searched yet (batched runs)
        why = str(item.get("item_note") or "").strip() or "尚未询价（分批执行，待确认口径后继续）"
        return {
            "values": [item["id"], item["locator"].split(":")[0], name,
                       f"{item['qty']} {item['unit']}",
                       "—", "—", "—", "—", "—", manufacturer,
                       STATUS_STYLE["pending"][0], type_cell, "—", "—",
                       short(why, 160)],
            "status": "pending", "conf": None, "n": 1, "url": "",
        }
    why = str(item.get("item_note") or "").strip() or "三轮检索（含公告附件）并扩大同类范围后，未找到任何可引用的公开价格，无法给出有依据的估算，建议人工询价"
    why_lines = [why]
    log = search_log_text(item)
    if log:
        why_lines.append(log)
    return {
        "values": [item["id"], item["locator"].split(":")[0], name,
                   f"{item['qty']} {item['unit']}",
                   "—", "—", "—", "—", "—", manufacturer,
                   STATUS_STYLE["unmatched"][0], type_cell, "—", "—",
                   "\n".join(why_lines)],
        "status": "unmatched", "conf": None, "n": 1, "url": "",
    }


def style_sheet(ws, rows_meta):
    for col, w in enumerate(WIDTHS, 1):
        ws.column_dimensions[get_column_letter(col)].width = w
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(HEADERS))}{ws.max_row}"
    manufacturer_col = HEADERS.index("设备厂家") + 1
    status_col = HEADERS.index("状态") + 1
    confidence_col = HEADERS.index("置信度") + 1
    source_col = HEADERS.index("来源") + 1

    for col in range(1, len(HEADERS) + 1):
        c = ws.cell(row=1, column=col)
        c.fill = HEAD_FILL
        c.font = HEAD_FONT
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        c.border = BORDER
    ws.row_dimensions[1].height = 30

    for r, meta in enumerate(rows_meta, 2):
        n = max(1, meta["n"])
        lines = meta.get("lines") or n * LINES_PER_CAND
        ws.row_dimensions[r].height = min(330, max(34, lines * 14 + 10))
        conf = meta["conf"]
        for col in range(1, len(HEADERS) + 1):
            c = ws.cell(row=r, column=col)
            c.font = BODY
            c.alignment = Alignment(vertical="center", wrap_text=True,
                                    horizontal="center" if col in (1, 4, status_col, confidence_col) else "left")
            c.border = BORDER
        for col in (5, 7):
            ws.cell(row=r, column=col).font = GREEN
        for col in (6, 8):
            ws.cell(row=r, column=col).font = BLUE
        for col in (7, 8):
            ws.cell(row=r, column=col).fill = TOTAL_FILL
        ws.cell(row=r, column=manufacturer_col).data_type = "s"
        sc = ws.cell(row=r, column=status_col)
        label, fill, color = STATUS_STYLE.get(meta["status"], STATUS_STYLE["unmatched"])
        sc.fill = fill
        sc.font = Font(name="微软雅黑", size=10, bold=True, color=color)
        cc = ws.cell(row=r, column=confidence_col)
        if isinstance(conf, (int, float)):
            cc.fill = CONF_HI if conf >= 0.8 else (CONF_MID if conf >= 0.5 else CONF_LOW)
        if meta["url"]:
            ws.cell(row=r, column=source_col).hyperlink = meta["url"]


def build_notes(wb, data, title):
    ws = wb.create_sheet("说明")
    ws.column_dimensions["A"].width = 118
    tax = data.get("tax_summary", {})
    sources = tax.get("sources") or []
    lines = [
        (f"{title} — 说明", "title"),
        ("", ""),
        ("税率依据", "h"),
        (f"{tax.get('law') or '《中华人民共和国增值税法》（2026-01-01 施行）'}。"
         "维持 13% / 9% / 6% 三档税率，简易计税征收率 3%；按主要业务适用税率（第十三条）。", ""),
        (f"{tax.get('formula') or '不含税 = 含税 ÷ (1 + 税率)'}。"
         "总价 = 对应单价 × 数量，含税/不含税分别计算；区间估算价按上下限分别乘数量得区间总价。", ""),
        ("税率与口径来源：", ""),
    ]
    for idx, url in enumerate(sources):
        label = SOURCE_LABELS[idx] if idx < len(SOURCE_LABELS) else f"来源 {idx + 1}"
        lines.append((f"[{idx + 1}] {label} — {url}", "link"))
    lines += [
        ("", ""),
        ("含税口径假设", "h"),
        (tax.get("assumption") or
         "公开采购与电商标价视为含税价（价税合计），据此反算不含税价；原文价格保留。", ""),
        ("", ""),
        ("分类统计", "h"),
        ("　".join(f"{k} {v} 条" for k, v in (tax.get("by_category") or {}).items()), ""),
        ("", ""),
        ("公开价格候选：同一设备从公开渠道检索到的每一条价格记录，均来自真实页面并附来源链接；"
         "同一设备可能有多条（不同品牌/型号/来源），全部列出供比对，不自动取平均或最低价。", ""),
        ("公开价核实：该设备至少有一条候选已打开来源页或公告附件，价格可在原文中逐字核对；"
         "「说明 / 依据」列标注匹配等级与核验等级，并附原文摘录。正式报价前仍建议人工复核。", ""),
        ("匹配等级：每条候选标注与本条设备的关系——完全匹配（品牌、型号逐字一致）、同系列（同品牌同系列，"
         "后缀或配置不同，差异见说明）、参数匹配（原表无型号，按关键参数逐项对应）、同类（仅品类相同，"
         "只作参考，置信度不超过 0.30）。拿不准时取低一级。", ""),
        ("核验等级：✓ 原文已核（已打开来源页或公告附件，价格逐字核对）；⚠ 仅搜索摘要（只看到搜索结果摘要、"
         "未核对原文，置信度不超过 0.20）。一条设备的全部候选都只是摘要时，状态显示“线索待核实”。", ""),
        ("估算价：未找到精确匹配时必须给出的估算区间，但估算不是凭空来的——每条都落在真实公开价格上。"
         "「来源」列给出依据链接与依据价，「说明 / 依据」列全文写明依据类型、推算过程、依据说明与每条依据的原文摘录；"
         "估算区间须落在依据价格的 0.5–2 倍内（由门禁脚本逐条核对）。标注“示例，非实际报价”，"
         "置信度不超过 0.30（成本构成估算不超过 0.20），仅供内部估算。", ""),
        ("未查到：三轮检索（含公告附件）并扩大同类范围后，连可作为估算依据的公开价格都没有找到；价格留空并记录已检索范围，建议人工询价。", ""),
        ("待询价：尚未检索的条目（条目较多时分批执行），检索后状态会更新；它不等于“未查到”。", ""),
        ("", ""),
        ("置信度说明", "h"),
        ("综合来源可靠性与时效，0–1 越高越可信。等级基准 A=0.95、B=0.80、C=0.60、D=0.30，再乘时效系数（30 天内 1.0、31–90 天 0.9、91–180 天 0.75、超过 180 天 0.5）：≥0.80 高（厂商官网等 A 级来源、时效 30 天内的 B 级中标记录）；0.50–0.79 中（第三方平台 C 级、时效较长的 B 级记录）；<0.50 低（论坛等 D 级来源；估算价 ≤0.30、其中成本构成估算 ≤0.20，已标“示例，非实际报价”；「同类」候选 ≤0.30，「仅搜索摘要」候选 ≤0.20）。同一设备多条报价时，①②③… 为候选编号，各价格列按编号横向对应，置信度逐条标注（每条候选各自的来源等级，不共用一个值）。", ""),
        ("公开价候选未显式给出置信度时，按来源等级补默认值：A=0.95 / B=0.80 / C=0.60 / D=0.30（与 tax_rules.md 的等级基准一致）。", ""),
        ("候选顺序：①②③ 先按核验等级（已打开原文核对的排在「仅搜索摘要」之前），同层级内先保留同项目明细，再按设备匹配度排列，再按来源等级 A/B/C/D（政采/官网优先于电商）与置信度降序；非按价格排序，也不自动取最低价。", ""),
        ("匹配度与置信度是两个独立维度：① 表示「证据已核实且最贴合本设备」，不等于置信度数值最高——A 级官网的同系列价可达 0.95，可能高于参数逐项对应但来自 B 级政采公告的 0.80；「仅搜索摘要」候选强制 ≤0.20、「同类」候选 ≤0.30。采用前请核对来源页的型号、配置与计价口径（单价／整套总价）。", ""),
        ("", ""),
        ("使用边界", "h"),
        ("价格按国家法定税率由公开价反算，总价由单价乘数量得出，仅供内部估算与方案比较，"
         "不构成对外报价或商务承诺。正式报价须以合同约定税率、发票类型及供应商报价为准，并经商务/财务复核。", ""),
        ("总价为估算值：同一设备有多条候选时存在多组总价，汇总前需先确定采用的报价。", ""),
    ]
    for i, (text, kind) in enumerate(lines, 1):
        c = ws.cell(row=i, column=1, value=text)
        c.alignment = Alignment(vertical="top", wrap_text=True)
        if kind == "title":
            c.font = Font(name="微软雅黑", size=15, bold=True, color="1A4F8A")
            ws.row_dimensions[i].height = 26
        elif kind == "h":
            c.font = Font(name="微软雅黑", size=11, bold=True, color="20456E")
            ws.row_dimensions[i].height = 22
        elif kind == "link":
            c.font = Font(name="微软雅黑", size=9, color="1A5FA8", underline="single")
            if " — http" in text:
                c.hyperlink = text.split(" — ", 1)[1]
            ws.row_dimensions[i].height = 30
        else:
            c.font = Font(name="微软雅黑", size=10, color="1B2733")
            ws.row_dimensions[i].height = max(20, 16 * (len(text) // 70 + 1))


def main():
    ap = argparse.ArgumentParser(description="Generate styled xlsx quote list matching the HTML columns.")
    ap.add_argument("--input", required=True, help="taxed result JSON")
    ap.add_argument("--out", required=True, help="output .xlsx path")
    ap.add_argument("--title", default="询价结果清单", help="project title shown on the notes sheet")
    args = ap.parse_args()

    with open(args.input, encoding="utf-8") as f:
        data = json.load(f)
    wb = Workbook()
    ws = wb.active
    ws.title = "询价清单"
    ws.append(HEADERS)
    metas = []
    for item in data.get("items", []):
        row = build_row(item)
        ws.append(row["values"])
        metas.append(row)
    style_sheet(ws, metas)
    build_notes(wb, data, args.title)
    import os
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    wb.save(args.out)
    print(json.dumps({"success": True, "out": args.out, "rows": ws.max_row - 1,
                      "cols": ws.max_column, "sheets": wb.sheetnames}, ensure_ascii=False))


if __name__ == "__main__":
    main()
