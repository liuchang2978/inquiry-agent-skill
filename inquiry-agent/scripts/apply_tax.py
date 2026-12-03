#!/usr/bin/env python3
"""Apply VAT rates by item type and compute tax-included / tax-excluded prices.

Basis: VAT Law of PRC (effective 2026-01-01) Article 10: 13% / 9% / 6%;
Implementation Regulations Article 16: taxable sales = tax-included / (1 + rate).
Public procurement / e-commerce list prices are treated as tax-included unless
the source explicitly states otherwise; the assumption is always recorded.

stdlib only.
"""
import argparse
import json
import os
import re
from decimal import Decimal, ROUND_HALF_UP

# VAT Law Art.10 (2026-01-01): 13% goods / processing / movable property lease;
# 9% transport, postal, basic telecom, construction, real estate lease, etc.;
# 6% other services and intangible assets; 3% simplified taxation method.
GOODS = 0.13
CONSTRUCTION = 0.09
SERVICES = 0.06

# Keyword -> (rate, category, note). Applied to the ITEM NAME first (main
# business); parameters are consulted only as a fallback, because clauses like
# "含安装调试、驻场服务" are incidental to a goods sale and must not reclassify
# the whole line as construction (VAT Law Art.13: main business governs).
NAME_RULES = [
    (("安装施工", "安装工程", "施工服务", "布线工程", "装修工程", "装饰工程"), CONSTRUCTION, "建筑安装服务",
     "《增值税法》第十条第二项：建筑服务 9%"),
    (("运输服务", "物流服务", "货运服务"), CONSTRUCTION, "交通运输服务",
     "《增值税法》第十条第二项：交通运输服务 9%"),
    (("软件开发", "软件开发服务", "定制开发", "技术服务", "维保服务", "运维服务", "服务费", "咨询费", "培训费", "测评服务"), SERVICES, "现代服务",
     "《增值税法》第十条第三项：服务、无形资产 6%"),
    (("软件", "系统平台", "管理平台", "授权", "许可"), GOODS, "软件产品（货物）",
     "软件产品按销售货物 13%（单独的技术开发/服务按 6%，以合同为准）"),
    ((), GOODS, "货物",
     "《增值税法》第十条第一项：销售货物 13%；设备附带安装调试按主业务货物计税（第十三条）"),
]

# Fallback: only strong standalone service signals in parameters, not phrases
# that describe installation included with hardware.
PARAM_SERVICE_RULES = (
    ("软件开发服务", "定制开发"), SERVICES, "现代服务", "《增值税法》第十条第三项：服务、无形资产 6%")

CATEGORY_ORDER = ["货物", "软件产品（货物）", "现代服务", "建筑安装服务", "交通运输服务"]


def money(v):
    return v.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def classify(name, param=""):
    # Main business determined by the item name.
    for keywords, rate, category, note in NAME_RULES:
        if not keywords:
            break  # default rule reached; try parameter fallback first
        if any(k in name for k in keywords):
            return rate, category, note
    # Fallback: explicit standalone service wording in parameters.
    keywords, rate, category, note = PARAM_SERVICE_RULES
    if param and any(k in param for k in keywords):
        return rate, category, note
    return GOODS, "货物", NAME_RULES[-1][3]


def parse_range(text):
    """Extract numeric price bounds from text like '约 6,000–10,000 元/台'."""
    if not text:
        return None, None
    s = str(text).replace(",", "").replace("，", "")
    nums = re.findall(r"\d+(?:\.\d+)?", s)
    if not nums:
        return None, None
    vals = [Decimal(n) for n in nums]
    return min(vals), max(vals)


def tax_fields(rate, incl):
    excl = money(incl / (Decimal("1") + Decimal(str(rate))))
    amount = money(incl - excl)
    return float(excl), float(amount)


def apply_to_candidate(c, rate, category, note):
    raw = c.get("raw_price")
    if raw is None:
        raw = parse_range(c.get("raw_price_text"))[0]
    c["tax_rate"] = rate
    c["item_type"] = category
    c["tax_basis"] = note
    if raw is None:
        c["tax_included"] = None
        c["price_incl"] = None
        c["price_excl"] = None
        c["tax_amount"] = None
        c["conversion_note"] = "原文价格无法解析，未换算"
        return
    incl = money(Decimal(str(raw)))
    flag = c.get("tax_included")
    if flag is None:
        # Public procurement / e-commerce list prices: tax-included by convention.
        c["tax_included"] = True
        excl, amount = tax_fields(rate, incl)
        c["price_incl"] = float(incl)
        c["price_excl"] = excl
        c["tax_amount"] = amount
        c["conversion_note"] = (
            f"公开价格按含税处理（政府采购/电商报价惯例），按 {rate * 100:g}% 反算不含税；"
            "若来源明确为不含税请以原文为准")
    elif flag is True:
        excl, amount = tax_fields(rate, incl)
        c["price_incl"] = float(incl)
        c["price_excl"] = excl
        c["tax_amount"] = amount
        c["conversion_note"] = f"来源明确含税，按 {rate * 100:g}% 反算不含税"
    else:
        excl = money(incl)
        incl_calc = money(incl * (Decimal("1") + Decimal(str(rate))))
        c["price_incl"] = float(incl_calc)
        c["price_excl"] = float(excl)
        c["tax_amount"] = float(money(incl_calc - excl))
        c["conversion_note"] = f"来源明确不含税，按 {rate * 100:g}% 计算含税"


def apply_to_example(ex, rate, category, note):
    low, high = parse_range(ex.get("price_text"))
    ex["tax_rate"] = rate
    ex["item_type"] = category
    ex["tax_basis"] = note
    ex["tax_included"] = True
    ex["tax_assumption"] = (
        "估算区间按含税口径给出；政府采购/电商公开报价通常为价税合计。"
        "若合同按不含税口径，请以不含税区间为准")
    if low is None:
        ex["price_low_incl"] = ex["price_high_incl"] = None
        ex["price_low_excl"] = ex["price_high_excl"] = None
        return
    incl_low, incl_high = money(low), money(high)
    ex["price_low_incl"] = float(incl_low)
    ex["price_high_incl"] = float(incl_high)
    ex["price_low_excl"], _ = tax_fields(rate, incl_low)
    ex["price_high_excl"], _ = tax_fields(rate, incl_high)


def main():
    ap = argparse.ArgumentParser(description="Apply VAT rates by item type.")
    ap.add_argument("--input", required=True, help="result JSON (with examples)")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    with open(args.input, "r", encoding="utf-8") as f:
        data = json.load(f)

    counts = {}
    for item in data.get("items", []):
        rate, category, note = classify(item.get("name", ""), item.get("param", ""))
        counts[category] = counts.get(category, 0) + 1
        item["item_type"] = category
        item["tax_rate"] = rate
        item["tax_basis"] = note
        for c in item.get("candidates") or []:
            apply_to_candidate(c, rate, category, note)
        if item.get("example"):
            apply_to_example(item["example"], rate, category, note)

    data["tax_summary"] = {
        "law": "《中华人民共和国增值税法》（2026-01-01 施行）第十条",
        "formula": "不含税销售额 = 含税销售额 ÷ (1 + 税率)（实施条例第十六条）",
        "rates": {"货物/加工修理修配/有形动产租赁": "13%",
                  "交通运输/邮政/基础电信/建筑/不动产租赁": "9%",
                  "其他服务/无形资产": "6%", "简易计税征收率": "3%"},
        "assumption": "公开采购与电商标价视为含税价（价税合计），据此反算不含税价；原文价格保留。",
        "by_category": counts,
        "sources": [
            "https://www.chinatax.gov.cn/chinatax/n810219/n810780/c5237361/content.html",
            "https://www.chinatax.gov.cn/chinatax/n810219/n810780/c5248293/content.html",
            "https://znhd.neimenggu.chinatax.gov.cn:8443/znhdzsknsrd/detail?id=632861",
            "https://www.ccgp.gov.cn/cggg/dfgg/gzgg/202608/t20260819_27167479.htm",
        ],
    }
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print(json.dumps({"success": True, "out": args.out, "by_category": counts},
                     ensure_ascii=False))


if __name__ == "__main__":
    main()
