#!/usr/bin/env python3
"""Evidence gate for an inquiry result JSON (stdlib only).

Run it BEFORE any deliverable is built. It blocks data that cannot be traced
back to a real public source:

- every priced candidate needs an http(s) source URL, the price text actually
  seen on the page, an evidence level (原文已核 / 摘要线索), a match level, and
  -- when marked 原文已核 -- a verbatim quote from the page or announcement
  attachment that contains the price;
- estimates (status=example, shown as 估算价) are mandatory whenever no direct
  public price matches, but they must rest on cited public prices: basis_refs
  (source, price, verbatim quote), the derivation basis_calc that mentions those
  prices, and a range that stays within 0.5x-2x of the cited prices;
- status=unmatched ("no basis at all, not even for an estimate") is a last
  resort: it needs a full three-round search_log (>= 6 distinct queries) and an
  item_note explaining what was tried.

Usage:
  python scripts/verify_evidence.py --input <result.json> [--out report.json] [--legacy] [--quiet]

--legacy  relaxes checks for result files written before the evidence fields
          existed (missing fields become warnings). Placeholder / non-http
          URLs are always errors.
--require-comparison  require comparison search records for verified items.
--quiet   print only errors and the summary line.

Exit code: 0 = no errors (warnings allowed), 1 = errors found.
"""
import argparse
import json
import re
import sys
from decimal import Decimal, InvalidOperation
from urllib.parse import urldefrag, urlparse

FULL, SNIPPET = "原文已核", "摘要线索"
CIRCLED = "①②③④⑤⑥⑦⑧⑨⑩"
MATCH_LEVELS = ("完全匹配", "同系列", "参数匹配", "同类")
PRICED_MATCH = ("完全匹配", "同系列", "参数匹配")
KNOWN_BASIS = ("同规格公开价", "同系列公开价", "同类公开价类比", "同类中标价类比",
               "同批次公开价类比", "系统结构拆分推算", "成本构成估算")
# keyword in basis_type -> (confidence cap, how cited prices combine into the reference price)
BASIS_RULES = (
    ("成本构成", Decimal("0.20"), "sum"),      # sum of component prices
    ("结构拆分", Decimal("0.26"), None),        # fraction of a verified total: derivation must cite the number
    ("同批次", Decimal("0.26"), None),
)
EXAMPLE_CAP = Decimal("0.30")
RANGE_LO, RANGE_HI = Decimal("0.5"), Decimal("2")
MIN_UNMATCHED_QUERIES = 6
PLACEHOLDER_HOSTS = ("example.com", "example.org", "example.net", "localhost", "127.0.0.1")
URL_SPLIT = re.compile(r"[；;\n\r \t]+")
NUM_RE = re.compile(r"(\d[\d,]*(?:\.\d+)?)\s*(万)?")
MAX_QUOTE_LEN = 200


def urls_of(text):
    return [p for p in URL_SPLIT.split(str(text or "")) if p]


def bad_url(url):
    try:
        p = urlparse(url)
    except Exception:
        return True
    if p.scheme not in ("http", "https") or not p.netloc:
        return True
    host = p.netloc.lower().split(":")[0]
    return any(host == h or host.endswith("." + h) for h in PLACEHOLDER_HOSTS)


def to_dec(v):
    try:
        return Decimal(str(v))
    except (InvalidOperation, ValueError, TypeError):
        return None


def price_forms(raw):
    """Digit spellings of one price that may legitimately appear in a quote."""
    d = to_dec(raw)
    if d is None:
        return set()
    forms = {format(d.normalize(), "f"), f"{d:.2f}"}
    if d == d.to_integral_value():
        forms.add(str(int(d)))
        if d >= 10000 and d % 10000 == 0:
            forms.add(f"{int(d // 10000)}万")
    return forms


def quote_has_price(quote, raw):
    """True when the quote contains the price as a standalone number (1200 does not match 200)."""
    cleaned = re.sub(r"[,，\s　￥¥]", "", str(quote))
    for form in price_forms(raw):
        if form.endswith("万"):
            if form in cleaned:
                return True
            continue
        core = form.rstrip("0").rstrip(".") if "." in form else form
        if re.search(rf"(?<![\d.]){re.escape(core)}(?:\.0+)?(?![\d.])", cleaned):
            return True
    return False


def basis_rule(basis_type):
    for keyword, cap, combine in BASIS_RULES:
        if keyword in basis_type:
            return keyword, cap, combine
    return None, EXAMPLE_CAP, "max"


def estimate_range(ex):
    """(low, high) of the estimate as decimal numbers, from taxed fields or price_text."""
    vals = []
    for key in ("price_low_incl", "price_high_incl"):
        v = to_dec(ex.get(key))
        if v is not None:
            vals.append(v)
    if len(vals) < 2:
        vals = []
        for m in NUM_RE.finditer(str(ex.get("price_text") or "")):
            v = to_dec(m.group(1).replace(",", ""))
            if v is not None:
                vals.append(v * 10000 if m.group(2) else v)
    if len(vals) < 2:
        return None, None
    return min(vals), max(vals)


def count_queries(item):
    log = item.get("search_log") or []
    qs = {str(q.get("query") if isinstance(q, dict) else q or "").strip() for q in log}
    return len([q for q in qs if q])


def queries_text(item):
    log = item.get("search_log") or []
    return re.sub(r"\s+", "", " ".join(
        str(q.get("query") if isinstance(q, dict) else q or "") for q in log))


def project_trace_check(where, item, hints, rep):
    """Hard gate: with project-level signals present, estimates/unmatched items
    must show at least one project-level query (place name or batch quantity)."""
    status = item.get("status")
    places = [p for p in (hints.get("place_names") or []) if p]
    qty_tokens = []
    for bq in hints.get("batch_quantities") or []:
        m = re.search(r"(\d+)\s*(套|台|个|件|处|根|节|块|米|公里)", str(bq))
        if m:
            qty_tokens.append(m.group(1) + m.group(2))
    qtext = queries_text(item)
    has_place = any(p in qtext for p in places)
    has_qty = any(t in qtext for t in qty_tokens)
    if has_place or has_qty:
        return
    if status in ("example", "unmatched"):
        rep.err(where, "E_PROJECT_TRACE_MISSING",
                "文档存在项目级溯源信号（地名: " + "、".join(places[:3]) +
                ("；数量口径: " + "、".join(qty_tokens[:3]) if qty_tokens else "") +
                "），但该条 search_log 中没有任何含地名或数量口径的项目级查询；"
                "强同源中标明细优先级高于同类价，请先做项目级溯源再标估算价/未查到")
    elif status == "verified":
        rep.warn(where, "W_PROJECT_TRACE_SKIPPED",
                 "存在项目级溯源信号（地名: " + "、".join(places[:3]) +
                 "），建议补充项目级查询交叉验证：同项目强同源价优先级高于逐条检索到的参数匹配价")


class Report:
    def __init__(self):
        self.issues = []

    def add(self, level, where, code, message):
        self.issues.append({"level": level, "where": where, "code": code, "message": message})

    def err(self, where, code, message):
        self.add("error", where, code, message)

    def warn(self, where, code, message):
        self.add("warning", where, code, message)

    @property
    def errors(self):
        return [i for i in self.issues if i["level"] == "error"]

    @property
    def warnings(self):
        return [i for i in self.issues if i["level"] == "warning"]


def check_urls(tag, text, rep, what="来源链接"):
    urls = urls_of(text)
    if not urls:
        rep.err(tag, "E_URL", f"缺少{what} source_url")
        return []
    for u in urls:
        if bad_url(u):
            rep.err(tag, "E_URL", f"{what}不是可访问的 http(s) 地址或为占位链接：{u[:80]}")
    return urls


def check_candidate(where, idx, c, legacy, rep, stats):
    tag = f"{where} 候选{CIRCLED[idx - 1] if idx <= len(CIRCLED) else idx}"
    missing = rep.warn if legacy else rep.err

    check_urls(tag, c.get("source_url"), rep)
    if not str(c.get("source_title") or "").strip():
        rep.err(tag, "E_TITLE", "缺少来源标题 source_title")
    if not str(c.get("raw_price_text") or "").strip():
        rep.err(tag, "E_PRICE_TEXT", "缺少来源标价原文 raw_price_text")
    if c.get("raw_price") is None:
        rep.warn(tag, "W_PRICE_UNPARSED", "价格无法解析，交付物中只能作为线索展示")
    if not re.match(r"^\d{4}-\d{2}-\d{2}", str(c.get("captured_at") or "")):
        rep.warn(tag, "W_DATE", "抓取日期缺失或不是 YYYY-MM-DD 格式")

    level = c.get("evidence_level")
    if level is None:
        missing(tag, "E_LEVEL_MISSING", "缺少 evidence_level（原文已核 / 摘要线索）")
    elif level not in (FULL, SNIPPET):
        rep.err(tag, "E_LEVEL_VALUE", f"evidence_level 取值无效：{level!r}")
    else:
        stats["full" if level == FULL else "snippet"] += 1
        quote = str(c.get("evidence_quote") or "").strip()
        if level == FULL:
            if not quote:
                missing(tag, "E_QUOTE_MISSING", "标为「原文已核」但没有原文摘录 evidence_quote")
            elif len(quote) > MAX_QUOTE_LEN:
                rep.warn(tag, "W_QUOTE_LONG", f"原文摘录超过 {MAX_QUOTE_LEN} 字，应只摘录含价格的那一句或那一行")
            elif c.get("raw_price") is not None and not quote_has_price(quote, c.get("raw_price")):
                rep.warn(tag, "W_QUOTE_PRICE", "原文摘录中找不到该价格数字，请核对是否抄错或摘错行")
        else:
            conf = c.get("confidence")
            if isinstance(conf, (int, float)) and conf > 0.20 + 1e-9:
                rep.warn(tag, "W_SNIPPET_CONF",
                         f"仅搜索摘要的候选置信度应 ≤ 0.20（当前 {conf}），请先运行 normalize_price.py")

    ml = c.get("match_level")
    if ml is None:
        missing(tag, "E_MATCH_MISSING", "缺少 match_level（完全匹配 / 同系列 / 参数匹配 / 同类）")
    elif ml not in MATCH_LEVELS:
        rep.err(tag, "E_MATCH_VALUE", f"match_level 取值无效：{ml!r}")
    elif ml != "完全匹配" and not str(c.get("match_note") or "").strip():
        missing(tag, "E_MATCH_NOTE", f"「{ml}」候选必须用 match_note 写明匹配依据与差异")


def check_example(where, ex, legacy, rep, stats):
    """An estimate is only acceptable when its numbers can be traced to cited public prices."""
    tag = f"{where} 估算价"
    missing = rep.warn if legacy else rep.err

    if not str(ex.get("price_text") or "").strip():
        rep.err(tag, "E_EXAMPLE_PRICE", "估算价缺少 price_text")

    # 1. cited references: the public prices the estimate is derived from
    refs = ex.get("basis_refs")
    cited = []
    if isinstance(refs, list) and refs:
        for n, r in enumerate(refs, 1):
            rtag = f"{tag} 依据{CIRCLED[n - 1] if n <= len(CIRCLED) else n}"
            check_urls(rtag, r.get("source_url"), rep)
            if not str(r.get("source_title") or "").strip():
                rep.err(rtag, "E_TITLE", "依据缺少来源标题 source_title")
            quote = str(r.get("evidence_quote") or "").strip()
            if not quote:
                missing(rtag, "E_QUOTE_MISSING", "依据缺少原文摘录 evidence_quote（含价格的那一句或那一行，逐字照录）")
            level = r.get("evidence_level") or ex.get("evidence_level")
            if level is not None and level not in (FULL, SNIPPET):
                rep.err(rtag, "E_LEVEL_VALUE", f"依据 evidence_level 取值无效：{level!r}")
            price = to_dec(r.get("price"))
            if price is None:
                rep.warn(rtag, "W_REF_PRICE", "依据未填 price（该来源里的价格数字），门禁无法核对推算过程")
            elif quote and not quote_has_price(quote, price):
                rep.err(rtag, "E_QUOTE_PRICE",
                        f"依据原文摘录中找不到 price={price}：依据价格必须逐字来自原文摘录，不得改写或推算")
            else:
                cited.append(price)
    elif legacy:
        check_urls(tag, ex.get("source_url"), rep)
        rep.warn(tag, "W_BASIS_REFS", "估算价没有 basis_refs 结构化依据，无法核对推算过程；请按 output_schema.md 补齐")
    else:
        rep.err(tag, "E_BASIS_REFS",
                "估算价必须用 basis_refs 列出依据来源（source_title / source_url / price / evidence_quote），没有依据的估算不得出现")

    # 2. basis type, description and derivation
    basis = str(ex.get("basis_type") or "")
    if not basis:
        rep.err(tag, "E_BASIS", "缺少 basis_type（依据类型）")
    elif not any(b in basis for b in KNOWN_BASIS):
        rep.warn(tag, "W_BASIS", "basis_type 建议取值：" + " / ".join(KNOWN_BASIS))
    if not str(ex.get("basis") or "").strip():
        rep.err(tag, "E_BASIS_DESC", "缺少依据说明 basis（引用了哪些来源、与本条设备的异同）")
    calc = str(ex.get("basis_calc") or "").strip()
    if not calc:
        missing(tag, "E_BASIS_CALC", "缺少推算过程 basis_calc：估算区间是怎么从依据价格得出的（取值、加减、比例、单位换算）")
    if cited:
        calc_clean = re.sub(r"[,，\s　￥¥]", "", calc)
        if not any(quote_has_price(calc, p) for p in cited):
            missing(tag, "E_CALC_CITES_PRICE",
                    "推算过程 basis_calc 没有提到任何依据价格（" + " / ".join(str(p) for p in cited) + "），无法说明估算从何而来")

    # 3. the range must be explainable by the cited prices
    _, cap, combine = basis_rule(basis)
    lo, hi = estimate_range(ex)
    if cited and combine and lo is not None:
        ref = sum(cited) if combine == "sum" else max(cited)
        if hi * RANGE_LO > ref or lo > ref * RANGE_HI:
            rep.err(tag, "E_RANGE_OFF_BASIS",
                    f"估算区间 {lo}–{hi} 与依据价格（{combine}={ref}）相差超出 0.5–2 倍，依据撑不起这个区间；请补充更接近的依据或修正区间")
    if not cited and lo is not None and not legacy:
        rep.warn(tag, "W_RANGE_UNCHECKED", "没有带价格的依据，估算区间未经核对")

    # 4. confidence follows the strength of the basis
    conf = to_dec(ex.get("confidence"))
    if conf is not None and conf > cap + Decimal("0.005"):
        rep.err(tag, "E_EXAMPLE_CONF", f"该依据类型的估算价置信度不得超过 {cap}（当前 {conf}）")

    level = ex.get("evidence_level")
    if level is None:
        missing(tag, "E_LEVEL_MISSING", "估算价缺少 evidence_level（原文已核 / 摘要线索）")
    elif level not in (FULL, SNIPPET):
        rep.err(tag, "E_LEVEL_VALUE", f"估算价 evidence_level 取值无效：{level!r}")

    if cited and calc:
        stats["estimates_checked"] += 1


def check_comparison(where, item, candidates, rep):
    queries = {
        " ".join(entry["query"].casefold().split())
        for entry in item.get("search_log") or []
        if isinstance(entry, dict) and entry.get("round") == "横向比价"
        and isinstance(entry.get("query"), str)
    }
    queries.discard("")
    if len(queries) < 2:
        rep.err(where, "E_COMPARISON_SHORT_SEARCH", "公开价条目需记录至少两组不同的横向比价查询")

    original_sources = {
        urldefrag(str(c["source_url"]).strip()).url
        for c in candidates
        if c.get("evidence_level") == FULL and c.get("source_url")
    }
    if len(original_sources) < 2 and not str(item.get("comparison_note") or "").strip():
        rep.err(where, "E_COMPARISON_NOTE", "独立原文价格来源不足两项，需说明横向比价结果")


def check_item(item, legacy, rep, stats, hints=None, require_comparison=False):
    where = f"条目 {item.get('id')}"
    status = item.get("status")
    cands = item.get("candidates") or []
    stats["items"] += 1
    for idx, c in enumerate(cands, 1):
        stats["candidates"] += 1
        check_candidate(where, idx, c, legacy, rep, stats)
    if hints:
        project_trace_check(where, item, hints, rep)

    if status == "verified":
        stats["verified"] += 1
        if not cands:
            rep.err(where, "E_NO_CANDIDATE", "状态为 verified 但没有候选")
        else:
            if require_comparison:
                check_comparison(where, item, cands, rep)
            known = [c.get("match_level") for c in cands if c.get("match_level") in MATCH_LEVELS]
            if known and not any(ml in PRICED_MATCH for ml in known):
                rep.err(where, "E_ALL_SAME_CATEGORY",
                        "全部候选都只是「同类」，不能标为公开价核实；应改为估算价（status=example）并写明依据")
            if not any(c.get("evidence_level") == FULL for c in cands):
                rep.warn(where, "W_NO_FULL_TEXT", "没有「原文已核」的候选，交付物中该条显示为「线索待核实」")
    elif status == "example":
        stats["example"] += 1
        check_example(where, item.get("example") or {}, legacy, rep, stats)
        if any(c.get("raw_price") is not None for c in cands):
            rep.warn(where, "W_MIXED", "估算价条目不应再带价格候选；同类来源请写进 example 的 basis_refs")
    elif status == "pending":
        stats["pending"] += 1
        ex = item.get("example")
        if (ex and str(ex.get("price_text") or "").strip()) or any(c.get("raw_price") is not None for c in cands):
            rep.err(where, "E_PENDING_HAS_PRICE", "待询价条目不应带价格或估算价；已检索的条目请改为 verified / example / unmatched")
    elif status == "unmatched":
        stats["unmatched"] += 1
        ex = item.get("example")
        if ex and str(ex.get("price_text") or "").strip():
            rep.err(where, "E_UNMATCHED_HAS_PRICE",
                    "状态为未查到却带了估算价；有依据的估算请改 status=example")
        if any(c.get("raw_price") is not None for c in cands):
            rep.err(where, "E_UNMATCHED_HAS_CANDIDATE", "状态为未查到却带了价格候选")
        n_q = count_queries(item)
        if n_q < MIN_UNMATCHED_QUERIES:
            (rep.warn if legacy else rep.err)(where, "E_UNMATCHED_SHORT_SEARCH",
                        f"匹配不到时必须给估算价；只有三轮检索（至少 {MIN_UNMATCHED_QUERIES} 组不同查询）并扩大同类范围后"
                        f"仍找不到任何可引用的公开价格，才能标未查到（当前 search_log 仅 {n_q} 组）")
        if not str(item.get("item_note") or "").strip():
            (rep.warn if legacy else rep.err)(where, "W_NO_SEARCH_LOG", "未查到的条目应用 item_note 写明查过什么、为何连估算依据都没有")
    else:
        rep.err(where, "E_STATUS", f"未知状态 {status!r}（应为 verified / example / unmatched / pending）")

    if status in ("example", "unmatched") and not item.get("search_log"):
        rep.warn(where, "W_NO_SEARCH_LOG", "建议记录三轮检索用过的查询词 search_log，便于人工接力")


def main():
    ap = argparse.ArgumentParser(description="Verify that every price in a result JSON is traceable to a real public source.")
    ap.add_argument("--input", required=True, help="result JSON (before or after apply_tax.py)")
    ap.add_argument("--items", default=None,
                    help="optional items.json (with project_hints from detect_project_signals.py); "
                         "enables the project-level tracing gate")
    ap.add_argument("--out", default=None, help="optional path for the JSON report")
    ap.add_argument("--legacy", action="store_true",
                    help="treat missing evidence fields as warnings (for files written before these fields existed)")
    ap.add_argument("--require-comparison", action="store_true",
                    help="require independent comparison searches for verified items")
    ap.add_argument("--quiet", action="store_true", help="print only errors and the summary line")
    args = ap.parse_args()

    with open(args.input, encoding="utf-8") as f:
        data = json.load(f)

    hints = None
    if args.items:
        with open(args.items, encoding="utf-8") as f:
            items_data = json.load(f)
        hints = items_data.get("project_hints")
        if not hints:
            print(json.dumps({"note": "--items 已提供但其中没有 project_hints；"
                              "请先运行 scripts/detect_project_signals.py --input items.json --out items.json",
                              "items": args.items}, ensure_ascii=False))

    rep = Report()
    stats = {"items": 0, "candidates": 0, "verified": 0, "example": 0, "unmatched": 0, "pending": 0,
             "full": 0, "snippet": 0, "estimates_checked": 0}
    for item in data.get("items", []):
        check_item(item, args.legacy, rep, stats, hints, args.require_comparison)

    summary = {
        "input": args.input,
        "passed": not rep.errors,
        "errors": len(rep.errors),
        "warnings": len(rep.warnings),
        "legacy": args.legacy,
        **stats,
    }
    print(json.dumps(summary, ensure_ascii=False))
    for issue in rep.issues:
        if args.quiet and issue["level"] == "warning":
            continue
        print(f"[{'错误' if issue['level'] == 'error' else '提醒'}] {issue['where']} {issue['code']}：{issue['message']}")
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump({"summary": summary, "issues": rep.issues}, f, ensure_ascii=False, indent=2)
    sys.exit(0 if summary["passed"] else 1)


if __name__ == "__main__":
    main()
