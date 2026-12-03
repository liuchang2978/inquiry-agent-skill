#!/usr/bin/env python3
"""Detect project-level tracing signals in extracted quote items (stdlib only).

The biggest miss in this skill is skipping project-level tracing: a quote
sheet that IS the attachment of a real tender usually hides place names,
purchaser names, batch quantities and numbered spec sections deep inside
parameter text. This script extracts those signals mechanically (no model
judgement needed) and writes:

- a top-level "project_hints" object into the items JSON (--out), which
  verify_evidence.py --items later uses as a hard gate;
- suggested project-level queries to stdout so the agent runs them BEFORE
  any per-item generic search.

Usage:
  python scripts/detect_project_signals.py --input items.json [--out items.with_hints.json]

Exit code: 0 always (signals found or not; check stdout JSON).
"""
import argparse
import json
import re
import sys

PLACE_RE = re.compile(r"[\u4e00-\u9fa5]{2,3}(?:市|县|自治州|盟)")
PLACE_LEAD_BLOCK = set("全各本该跨外驻某每沿省")  # tokens starting with these are generic, not places
PLACE_EXTRA_BLOCK = {"城区", "园区", "社区", "片区", "辖区", "区域", "城区"}
LEAD_STRIP = set("用接对与和及在到从由按照向为以入出过经居至受利请")
# place tokens containing any of these chars are generic phrases, not place names
PLACE_NOISE_CHARS = set("在布分辖管览总业或园内外上下域某区")
INST_RE = re.compile(
    r"[\u4e00-\u9fa5]{2,10}?(?:生态环境局|环境局|管理局|水务局|水利局|住建局|自然资源局|人民政府|"
    r"采购中心|交易中心|大数据(?:管理)?(?:局|中心|平台)|智慧水务[\u4e00-\u9fa5]{0,6}平台|集团|公司)")
TENDER_PHRASES = ("应答人", "送标地址", "报价单盖章", "资质要求", "评分办法", "采购计划编号",
                  "招标编号", "唯一授权", "磋商文件", "投标须知", "最高限价")
SECTION_NUM_RE = re.compile(r"(?<!\d)(1[0-9]|[2-9])\.[1-9]\d?(?!\d)")
STAR_MARK = "★"


def texts_of(items):
    for it in items:
        blob = " ".join(str(v) for v in [
            it.get("name"), it.get("name_raw"), it.get("spec"), it.get("param"),
            json.dumps(it.get("raw", {}), ensure_ascii=False)])
        yield it, blob


def strip_leads(tok):
    """Trim verb/particle prefixes captured before a place or institution name."""
    while len(tok) > 2 and tok[0] in LEAD_STRIP:
        tok = tok[1:]
    return tok


def short_name(name):
    return re.sub(r"[（(].*?[)）]", "", str(name or "")).strip()


def main():
    ap = argparse.ArgumentParser(description="Detect project-level tracing signals in quote items.")
    ap.add_argument("--input", required=True, help="items.json from extract_quote_items.py")
    ap.add_argument("--out", default=None, help="write enriched items JSON with project_hints (default: print only)")
    args = ap.parse_args()

    with open(args.input, encoding="utf-8") as f:
        data = json.load(f)
    items = data.get("items", [])

    place_counts = {}
    inst_counts = {}
    phrases_found = {}
    section_style = set()
    for it, blob in texts_of(items):
        for m in PLACE_RE.finditer(blob):
            tok = strip_leads(m.group(0))
            if len(tok) < 2 or tok[0] in PLACE_LEAD_BLOCK or tok in PLACE_EXTRA_BLOCK:
                continue
            if any(ch in PLACE_NOISE_CHARS for ch in tok[:-1]):
                continue
            place_counts[tok] = place_counts.get(tok, 0) + 1
        for m in INST_RE.finditer(blob):
            inst_counts[strip_leads(m.group(0))] = inst_counts.get(m.group(0), 0) + 1
        for p in TENDER_PHRASES:
            if p in blob:
                phrases_found[p] = phrases_found.get(p, 0) + 1
        if SECTION_NUM_RE.search(blob):
            section_style.add(it.get("id"))
        if STAR_MARK in blob:
            section_style.add(it.get("id") + "*")

    # batch quantity signature: several items, at least one qty >= 20, all numeric
    qty_items = []
    for it in items:
        try:
            q = int(float(str(it.get("qty") or "").strip()))
        except (ValueError, TypeError):
            continue
        if q > 0:
            qty_items.append((it, q))
    batch_signal = len(items) >= 2 and any(q >= 20 for _, q in qty_items)

    places = [p for p, n in sorted(place_counts.items(), key=lambda x: -x[1]) if n >= 1][:5]
    insts = [i for i, n in sorted(inst_counts.items(), key=lambda x: -x[1])][:5]
    names = [short_name(it.get("name")) for it in items if short_name(it.get("name"))]

    suggested = []
    for p in places[:2]:
        for nm in names[:3]:
            suggested.append(f"{p} {nm} 中标 公告")
        if len(names) >= 2:
            suggested.append(f"{p} {names[0]} {names[1]} 采购 中标")
    for it, q in qty_items[:3]:
        if q >= 5:
            suggested.append(f"{short_name(it.get('name'))} {q}{it.get('unit') or '套'} 中标 单价")
    for inst in insts[:2]:
        for nm in names[:2]:
            suggested.append(f"{inst} {nm} 采购")
    suggested = list(dict.fromkeys(suggested))

    hints = {
        "detected_by": "detect_project_signals.py",
        "place_names": places,
        "institutions": insts,
        "tender_phrases": sorted(phrases_found),
        "batch_quantity_signal": batch_signal,
        "batch_quantities": [f"{short_name(it.get('name'))} {q}{it.get('unit') or '套'}" for it, q in qty_items if q >= 5],
        "numbered_spec_style": sorted(section_style),
        "suggested_queries": suggested,
        "note": "命中任一信号时，逐条检索前必须先执行项目级溯源（至少 3 组查询，优先用 suggested_queries）；"
                "verify_evidence.py --items 将检查 example/unmatched 条目的 search_log 是否包含地名或数量口径查询。",
    }
    triggered = bool(places or insts or phrases_found or batch_signal or section_style)

    out_summary = {"triggered": triggered, "project_hints": hints}
    print(json.dumps(out_summary, ensure_ascii=False, indent=1))

    if args.out:
        data["project_hints"] = hints
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
