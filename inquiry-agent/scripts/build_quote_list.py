#!/usr/bin/env python3
"""Optional helper: build a Markdown + CSV list from a normalized result JSON.

Not used by the default workflow, which delivers only XLSX + HTML.
Keep for users who explicitly request a plain-text/CSV data export.
"""

import argparse
import csv
import json
import os
from datetime import date

GRADE_CONF = {"A": 0.95, "B": 0.80, "C": 0.60, "D": 0.30}

COLUMNS = [
    "序号", "原文件定位", "名称", "物品类型", "规格型号", "品牌", "数量", "单位", "关键参数（节选）", "币种",
    "来源标价", "不含税单价", "含税单价", "不含税总价", "含税总价", "税率", "税率依据", "价格类型", "来源标题", "来源链接",
    "查询日期", "置信度", "备注",
]


def cell(value):
    if value is None:
        return "—"
    s = str(value).strip()
    return s if s else "—"


def md_cell(value):
    return cell(value).replace("|", "\\|").replace("\n", " ")


def fmt_price(value):
    if value is None:
        return "—"
    try:
        return f"{float(value):,.2f}"
    except (TypeError, ValueError):
        return cell(value)


def excerpt(value, limit=110):
    s = cell(value)
    return s if len(s) <= limit else s[:limit] + "…"


def fmt_rate(value):
    if value is None:
        return "—"
    try:
        return f"{float(value) * 100:g}%"
    except (TypeError, ValueError):
        return cell(value)


def qty_num(item):
    try:
        return float(str(item.get("qty") or "").replace(",", ""))
    except (TypeError, ValueError):
        return None


def cand_confidence(c):
    v = c.get("confidence")
    if v is not None:
        return v
    return GRADE_CONF.get(c.get("source_grade"))


def total_num(value, qty):
    if value is None or qty is None:
        return None
    try:
        return float(value) * qty
    except (TypeError, ValueError):
        return None


def fmt_total(value, qty):
    t = total_num(value, qty)
    return "—" if t is None else f"{t:,.2f}"


def build_rows(data):
    rows = []
    generated = data.get("generated_at") or date.today().isoformat()
    for item in data.get("items", []):
        base = [cell(item.get("id")), cell(item.get("locator")), cell(item.get("name")),
                cell(item.get("item_type")),
                cell(item.get("spec")), cell(item.get("brand")), cell(item.get("qty")),
                cell(item.get("unit")), excerpt(item.get("param"))]
        qty = qty_num(item)
        status = item.get("status", "verified")
        if status == "verified" and item.get("candidates"):
            for c in item["candidates"][:5]:
                note_parts = [str(c.get("note") or ""), str(c.get("conversion_note") or "")]
                note_parts = [p for p in note_parts if p]
                rows.append(base + [
                    cell(c.get("currency", "CNY")),
                    cell(c.get("raw_price_text")),
                    fmt_price(c.get("price_excl")),
                    fmt_price(c.get("price_incl")),
                    fmt_total(c.get("price_excl"), qty),
                    fmt_total(c.get("price_incl"), qty),
                    fmt_rate(c.get("tax_rate")),
                    cell(c.get("tax_basis")),
                    cell(c.get("price_type")),
                    cell(c.get("source_title")),
                    cell(c.get("source_url")),
                    cell(c.get("captured_at") or generated),
                    cell(cand_confidence(c)),
                    "；".join(note_parts) or "—",
                ])
        elif status == "example" and item.get("example"):
            ex = item["example"]
            basis_type = ex.get("basis_type") or "参考估算"
            def ex_range(lo, hi):
                if lo is None and hi is None:
                    return "—"
                if lo == hi:
                    return fmt_price(lo)
                return f"{fmt_price(lo)}–{fmt_price(hi)}"

            rows.append(base + [
                cell(ex.get("currency", "CNY")),
                cell(ex.get("price_text")),
                ex_range(ex.get("price_low_excl"), ex.get("price_high_excl")),
                ex_range(ex.get("price_low_incl"), ex.get("price_high_incl")),
                ex_range(total_num(ex.get("price_low_excl"), qty), total_num(ex.get("price_high_excl"), qty)),
                ex_range(total_num(ex.get("price_low_incl"), qty), total_num(ex.get("price_high_incl"), qty)),
                fmt_rate(item.get("tax_rate")),
                cell(item.get("tax_basis")),
                f"示例依据·{basis_type}",
                cell(ex.get("source_title")),
                cell(ex.get("source_url")),
                generated,
                cell(ex.get("confidence", 0.30)),
                f"{cell(ex.get('basis'))}；{cell(ex.get('tax_assumption'))}；示例，非实际报价",
            ])
        else:
            rows.append(base + ["—", "—", "—", "—", "—", "—", "—", "—", "—", "—", "—", generated, "—",
                                cell(item.get("item_note")) or "未检索到公开信息，未给出示例"])
    return rows


def main():
    ap = argparse.ArgumentParser(description="Build Markdown and CSV quote list.")
    ap.add_argument("--input", required=True)
    ap.add_argument("--out-md", required=True)
    ap.add_argument("--out-csv", required=True)
    args = ap.parse_args()

    with open(args.input, "r", encoding="utf-8") as f:
        data = json.load(f)
    rows = build_rows(data)
    summary = data.get("summary", {})
    warnings = data.get("warnings", [])

    md = []
    md.append("# 公开信息询价结果清单")
    md.append("")
    md.append(f"生成日期：{data.get('generated_at') or date.today().isoformat()}　|　"
              f"已核实 {summary.get('verified', 0)} 条　|　"
              f"示例 {summary.get('example', 0)} 条　|　"
              f"未匹配 {summary.get('unmatched', 0)} 条")
    md.append("")
    md.append("> 本清单基于公开信息生成，仅供内部估算与方案比较，不构成对外报价或商务承诺。")
    md.append("")
    md.append("| " + " | ".join(COLUMNS) + " |")
    md.append("| " + " | ".join(["---"] * len(COLUMNS)) + " |")
    for row in rows:
        md.append("| " + " | ".join(md_cell(v) for v in row) + " |")
    if warnings:
        md.append("")
        md.append("## 处理提示")
        md.append("")
        for w in warnings:
            md.append(f"- {w}")

    os.makedirs(os.path.dirname(os.path.abspath(args.out_md)), exist_ok=True)
    with open(args.out_md, "w", encoding="utf-8") as f:
        f.write("\n".join(md) + "\n")

    os.makedirs(os.path.dirname(os.path.abspath(args.out_csv)), exist_ok=True)
    with open(args.out_csv, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(COLUMNS)
        writer.writerows(rows)

    print(json.dumps({"success": True, "out_md": args.out_md, "out_csv": args.out_csv,
                      "rows": len(rows)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
