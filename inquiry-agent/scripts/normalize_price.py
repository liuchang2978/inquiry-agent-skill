#!/usr/bin/env python3
"""Normalize tax-included / tax-excluded prices, currency and confidence (stdlib only)."""

import argparse
import json
import os
import re
import sys
from datetime import date
from decimal import Decimal, ROUND_HALF_UP

GRADE_BASE = {"A": Decimal("0.95"), "B": Decimal("0.80"), "C": Decimal("0.60"), "D": Decimal("0.30")}
CURRENCY_ALIASES = {"¥": "CNY", "￥": "CNY", "RMB": "CNY", "人民币": "CNY", "CNY": "CNY",
                    "$": "USD", "USD": "USD", "€": "EUR", "EUR": "EUR"}


def money(value):
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def parse_number(text):
    if text is None:
        return None
    if isinstance(text, (int, float, Decimal)):
        return Decimal(str(text))
    s = str(text).replace(",", "").replace("，", "")
    m = re.search(r"-?\d+(?:\.\d+)?", s)
    if not m:
        return None
    try:
        return Decimal(m.group())
    except Exception:
        return None


def parse_rate(value):
    if value is None:
        return None
    if isinstance(value, (int, float, Decimal)):
        v = Decimal(str(value))
        return v / 100 if v > 1 else v
    s = str(value).strip()
    m = re.search(r"\d+(?:\.\d+)?", s)
    if not m:
        return None
    v = Decimal(m.group())
    return v / 100 if ("%" in s or v > 1) else v


def parse_tax_flag(value):
    if value is True:
        return True
    if value is False:
        return False
    if value is None:
        return None
    s = str(value).strip().lower()
    if s in ("含税", "含税价", "true", "yes", "included", "1"):
        return True
    if s in ("不含税", "未税", "不含税价", "false", "no", "excluded", "0"):
        return False
    return None


def freshness_factor(captured_at, generated_at):
    try:
        d1 = date.fromisoformat(str(captured_at)[:10])
        d2 = date.fromisoformat(str(generated_at)[:10])
        days = max(0, (d2 - d1).days)
    except Exception:
        days = 999
    if days <= 30:
        return Decimal("1.0"), days
    if days <= 90:
        return Decimal("0.9"), days
    if days <= 180:
        return Decimal("0.75"), days
    return Decimal("0.5"), days


def confidence_of(candidate, generated_at, status):
    grade = str(candidate.get("source_grade", "C")).upper()
    base = GRADE_BASE.get(grade, GRADE_BASE["C"])
    factor, days = freshness_factor(candidate.get("captured_at"), generated_at)
    conf = base * factor
    # Only evidence_level decides whether the price was verified in the fetched page.
    # Do NOT infer "snippet only" from note keywords such as 附件未获取/抓取失败:
    # a candidate can be verified from the page body while an optional attachment
    # was unavailable; penalising those double-counts and mislabels verified prices.
    snippet_only = (str(candidate.get("evidence_level") or "") == "摘要线索"
                    or candidate.get("snippet_only") is True)
    if snippet_only:
        # Price seen only in a search snippet, never in the fetched page: low trust.
        conf = min(conf, Decimal("0.20"))
    if str(candidate.get("match_level") or "") == "同类":
        # Same category only: a reference, not a price for this exact device.
        conf = min(conf, Decimal("0.30"))
    if status == "example":
        conf = min(conf, Decimal("0.30"))
    return float(money(conf)), days


def candidate_sort_key(candidates):
    """Rank candidates by evidence trust, project match, device match and confidence.

    The researcher supplies candidates ordered by match level; we preserve that
    match-level order (derived from first appearance) instead of hard-coding it.
    Verified evidence must outrank snippet-only clues, otherwise an unverified
    price would be shown as the top recommendation. Ties break by confidence.
    """
    match_order = {}
    for c in candidates:
        ml = str(c.get("match_level") or "")
        if ml not in match_order:
            match_order[ml] = len(match_order)

    def key(c):
        unverified = 0 if str(c.get("evidence_level") or "") == "原文已核" else 1
        rank = match_order.get(str(c.get("match_level") or ""), len(match_order))
        # Government procurement / official sources outrank marketplace listings,
        # even when an older grade-B bid has a lower freshness-adjusted confidence
        # than a recent grade-C retail price.
        grade = {"A": 0, "B": 1, "C": 2, "D": 3}.get(
            str(c.get("source_grade") or "").upper(), 4)
        conf = c.get("confidence")
        conf = float(conf) if isinstance(conf, (int, float)) else -1.0
        same_project = 0 if c.get("same_project") is True else 1
        return (unverified, same_project, rank, grade, -conf)

    return key


def normalize_candidate(c, generated_at, status):
    raw = parse_number(c.get("raw_price") if c.get("raw_price") is not None
                       else c.get("raw_price_text"))
    rate = parse_rate(c.get("tax_rate"))
    flag = parse_tax_flag(c.get("tax_included"))
    incl = excl = None
    conv = "口径未说明，未换算"
    if raw is not None and rate is not None:
        if flag is True:
            incl = money(raw)
            excl = money(raw / (Decimal("1") + rate))
            conv = f"由含税价推算，税率 {rate * 100}%"
        elif flag is False:
            excl = money(raw)
            incl = money(raw * (Decimal("1") + rate))
            conv = f"由不含税价推算，税率 {rate * 100}%"
    elif raw is not None and flag is not None:
        conv = "税率缺失，未换算"
    currency = str(c.get("currency") or "CNY").strip()
    currency = CURRENCY_ALIASES.get(currency.upper(), CURRENCY_ALIASES.get(currency, currency))
    conf, days = confidence_of(c, generated_at, status)
    out = dict(c)
    out.update({
        "raw_price": float(raw) if raw is not None else None,
        "price_incl": float(incl) if incl is not None else None,
        "price_excl": float(excl) if excl is not None else None,
        "tax_rate": float(rate) if rate is not None else None,
        "tax_included": flag,
        "currency": currency,
        "conversion_note": conv,
        "confidence": conf,
        "freshness_days": days,
    })
    return out


def main():
    ap = argparse.ArgumentParser(description="Normalize prices in a quote result JSON.")
    ap.add_argument("--input", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--default-tax-rate", default=None,
                    help="e.g. 0.13 or 13%%, used when candidate has no tax_rate")
    args = ap.parse_args()

    with open(args.input, "r", encoding="utf-8") as f:
        data = json.load(f)
    generated_at = data.get("generated_at") or date.today().isoformat()
    default_rate = parse_rate(args.default_tax_rate) if args.default_tax_rate else None

    warnings = []
    counts = {"verified": 0, "example": 0, "unmatched": 0}
    resorted = 0
    for item in data.get("items", []):
        status = item.get("status", "verified")
        counts[status] = counts.get(status, 0) + 1
        candidates = item.get("candidates") or []
        for c in candidates:
            if c.get("tax_rate") is None and default_rate is not None:
                c["tax_rate"] = float(default_rate)
            normalized = normalize_candidate(c, generated_at, status)
            c.clear()
            c.update(normalized)
            if not str(c.get("source_url") or "").startswith(("http://", "https://")):
                warnings.append(f"条目 {item.get('id')} 的来源链接缺失或格式非法，已保留但不作有效证据")
            if c.get("raw_price") is None:
                warnings.append(f"条目 {item.get('id')} 的价格无法解析：{c.get('raw_price_text')}")
        if len(candidates) > 1:
            candidates.sort(key=candidate_sort_key(candidates))
            resorted += 1
        if status == "example" and item.get("example"):
            ex = item["example"]
            # Estimates may declare a confidence, capped by the strength of their basis
            # (0.30 in general, 0.26 for structural splits, 0.20 for cost build-ups).
            basis = str(ex.get("basis_type") or "")
            cap = 0.26 if ("结构拆分" in basis or "同批次" in basis) else 0.30
            if "成本构成" in basis:
                cap = 0.20
            try:
                declared = float(ex.get("confidence", cap))
            except (TypeError, ValueError):
                declared = cap
            ex["confidence"] = min(max(declared, 0.10), cap)
            ex["note"] = "示例，非实际报价"

    data["summary"] = counts
    data["warnings"] = warnings
    data["normalized_at"] = date.today().isoformat()
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print(json.dumps({"success": True, "out": args.out, "summary": counts,
                      "resorted_items": resorted, "warnings": warnings}, ensure_ascii=False))


if __name__ == "__main__":
    main()
