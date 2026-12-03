#!/usr/bin/env python3
"""Generate a write-back specification for a copy of the original file (never modify original)."""

import argparse
import json
import os
from datetime import date

TARGETS = {
    "price_excl": ("不含税单价", ("不含税单价", "未税单价", "净价")),
    "price_incl": ("含税单价", ("含税单价", "含税价", "单价")),
    "tax_rate": ("税率", ("税率", "增值税率")),
    "source_url": ("来源链接", ("来源链接", "信息来源", "链接", "URL")),
    "captured_at": ("查询日期", ("查询日期", "询价日期", "日期")),
    "confidence": ("置信度", ("置信度", "可信度")),
    "note": ("备注", ("备注", "说明")),
}


def match_existing(header_keys, aliases):
    for key in header_keys:
        k = str(key).strip().lower()
        for alias in aliases:
            if alias.lower() == k or alias.lower() in k:
                return str(key)
    return None


def main():
    ap = argparse.ArgumentParser(description="Generate write-back spec for a file copy.")
    ap.add_argument("--input", required=True, help="normalized result JSON")
    ap.add_argument("--items", required=True, help="extracted items JSON")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    with open(args.input, "r", encoding="utf-8") as f:
        result = json.load(f)
    with open(args.items, "r", encoding="utf-8") as f:
        items_data = json.load(f)

    header_keys = []
    for item in items_data.get("items", []):
        for k in (item.get("raw") or {}).keys():
            if k not in header_keys:
                header_keys.append(k)

    reasons = []
    warnings = items_data.get("warnings", [])
    if any("合并单元格" in w or "多层表头" in w for w in warnings):
        reasons.append("原表含合并单元格或多层表头，建议只输出独立清单")
    if not header_keys:
        reasons.append("无法读取原表表头，跳过回写")

    column_map = {}
    add_columns = []
    for field, (label, aliases) in TARGETS.items():
        existing = match_existing(header_keys, aliases)
        if existing:
            column_map[field] = existing
        else:
            column_map[field] = label
            add_columns.append(label)

    rows = []
    for item in result.get("items", []):
        candidates = item.get("candidates") or []
        best = max(candidates, key=lambda c: c.get("confidence", 0)) if candidates else None
        values = {}
        if best:
            for field, (label, _) in TARGETS.items():
                v = best.get(field)
                if field == "tax_rate" and v is not None:
                    v = f"{float(v) * 100:g}%"
                if field == "confidence" and v is not None:
                    v = round(float(v), 2)
                values[column_map[field]] = v if v is not None else ""
        elif item.get("example"):
            values[column_map["note"]] = (
                f"示例价：{item['example'].get('price_text', '')}；"
                f"依据：{item['example'].get('basis', '')}；示例，非实际报价"
            )
        else:
            values[column_map["note"]] = "未检索到公开信息"
        rows.append({
            "id": item.get("id"),
            "locator": item.get("locator"),
            "values": values,
        })

    spec = {
        "source_file": items_data.get("source_file"),
        "generated_at": result.get("generated_at") or date.today().isoformat(),
        "safe_to_writeback": len(reasons) == 0,
        "reasons": reasons,
        "existing_columns": header_keys,
        "column_map": column_map,
        "add_columns": add_columns,
        "rows": rows,
        "instruction": "在源文件副本上执行；不覆盖原文件。已有列写对应列，新增列追加到末尾。",
    }
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(spec, f, ensure_ascii=False, indent=2)
    print(json.dumps({"success": True, "out": args.out,
                      "safe_to_writeback": spec["safe_to_writeback"],
                      "reasons": reasons, "rows": len(rows)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
