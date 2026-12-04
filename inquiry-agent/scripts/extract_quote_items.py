#!/usr/bin/env python3
"""Extract quote items from XLSX / DOCX / CSV / JSON using only the Python stdlib."""

import argparse
import csv
import json
import os
import re
import sys
import zipfile
from xml.etree import ElementTree as ET

NAME_HINTS = ("名称", "品名", "物料", "项目", "产品", "描述", "货物", "内容", "item", "name", "description")
SPEC_HINTS = ("规格", "型号", "型号规格", "spec", "model", "part")
PARAM_HINTS = ("参数", "功能参数", "技术参数", "规格参数", "技术要求", "项目要求", "需求", "要求", "功能描述", "param", "specification")
BRAND_HINTS = ("品牌", "厂家", "制造商", "厂商", "brand", "manufacturer")
MANUFACTURER_HEADERS = ("设备厂家", "厂家", "制造商", "制造商名称", "生产厂家", "生产厂商", "manufacturer")
QTY_HINTS = ("数量", "数目", "个数", "qty", "quantity")
UNIT_HINTS = ("单位", "计量单位", "unit")
PRICE_HINTS = ("单价", "价格", "含税", "不含税", "price", "amount")


def local(tag):
    return tag.split("}")[-1] if "}" in tag else tag


def col_letter(n):
    result = ""
    while n > 0:
        n, rem = divmod(n - 1, 26)
        result = chr(65 + rem) + result
    return result


def text_of(elem):
    return "".join(t.text or "" for t in elem.iter() if local(t.tag) == "t").strip()


def score_header(row):
    text = " ".join(str(c) for c in row).lower()
    score = 0
    for hint in NAME_HINTS:
        if hint.lower() in text:
            score += 2
    for group in (SPEC_HINTS, BRAND_HINTS, QTY_HINTS, UNIT_HINTS, PRICE_HINTS):
        if any(h.lower() in text for h in group):
            score += 1
    return score


def detect_header(rows):
    best_idx, best_score = -1, 0
    for i, row in enumerate(rows[:12]):
        s = score_header(row)
        if s > best_score:
            best_idx, best_score = i, s
    if best_idx < 0 or best_score < 2:
        return -1, {}
    header = [str(c).strip() for c in rows[best_idx]]

    def find(group):
        for i, cell in enumerate(header):
            low = cell.lower()
            if any(h.lower() in low for h in group):
                return i
        return None

    mapping = {
        "name": find(NAME_HINTS),
        "spec": find(SPEC_HINTS),
        "param": find(PARAM_HINTS),
        "brand": find(BRAND_HINTS),
        "manufacturer": next((i for i, cell in enumerate(header) if cell.lower() in MANUFACTURER_HEADERS), None),
        "qty": find(QTY_HINTS),
        "unit": find(UNIT_HINTS),
    }
    if mapping["name"] is None:
        return -1, {}
    return best_idx, mapping


def rows_to_items(rows, header_idx, mapping, locator_fn, source_type, warnings):
    items = []
    header = rows[header_idx] if header_idx >= 0 else []
    for offset, row in enumerate(rows[header_idx + 1:], start=header_idx + 2):
        def cell(field):
            idx = mapping.get(field)
            if idx is None or idx >= len(row):
                return ""
            return str(row[idx]).strip()

        name = cell("name")
        if not name or name.lower() in ("合计", "总计", "小计", "备注", "说明", "质保期要求"):
            continue
        if name.endswith("：") or name.endswith(":"):
            continue
        if any(name.startswith(p) for p in ("资质要求", "期望收货", "质保期", "发票税率",
                                            "补充说明", "报价单位名称", "付款方式", "到货时间",
                                            "联系人", "设备承诺", "账期")):
            continue
        item = {
            "id": str(len(items) + 1),
            "locator": locator_fn(offset, len(row)),
            "name": name,
            "name_raw": name,
            "spec": cell("spec"),
            "param": cell("param"),
            "brand": cell("brand"),
            "qty": cell("qty"),
            "unit": cell("unit"),
            "raw": {str(header[i]).strip(): str(v).strip()
                    for i, v in enumerate(row) if i < len(header) and str(v).strip()},
        }
        manufacturer = cell("manufacturer")
        if manufacturer:
            item["manufacturer"] = manufacturer
        items.append(item)
    if not items:
        warnings.append("未抽取到有效条目，请检查表头或数据区域")
    return items


def parse_xls(path, sheet_arg, all_sheets):
    """Read legacy .xls (OLE2/BIFF) via xlrd. Requires xlrd==1.2.0 as an optional dependency."""
    warnings = []
    try:
        import xlrd
    except ImportError:
        return [], ["读取 .xls 需要可选依赖 xlrd 1.2.0，请先执行：pip install \"xlrd==1.2.0\""]

    book = xlrd.open_workbook(path)
    sheets = book.sheets()
    selected = []
    if all_sheets:
        selected = sheets
    elif sheet_arg:
        for idx, sh in enumerate(sheets, 1):
            if sheet_arg == sh.name or sheet_arg == str(idx):
                selected = [sh]
                break
        if not selected:
            warnings.append(f"未找到指定工作表 {sheet_arg}，改用第一个工作表")
    if not selected:
        selected = sheets[:1]
    if len(sheets) > 1 and not all_sheets:
        warnings.append(f"文件含 {len(sheets)} 个工作表，默认只处理“{selected[0].name}”；如需全部请加 --all-sheets")

    all_items = []
    for sh in selected:
        rows = []
        for r in range(sh.nrows):
            row = []
            for c in range(sh.ncols):
                value = sh.cell_value(r, c)
                if isinstance(value, float) and value.is_integer():
                    value = str(int(value))
                else:
                    value = str(value).strip()
                row.append(value)
            rows.append(row)
        if not rows:
            warnings.append(f"工作表 {sh.name} 无数据")
            continue
        hidx, mapping = detect_header(rows)
        if hidx < 0:
            warnings.append(f"工作表 {sh.name} 未识别到表头，按首行作为数据行")
            hidx = -1
            mapping = {"name": 0, "spec": None, "param": None,
                       "brand": None, "qty": None, "unit": None}
        local_items = rows_to_items(
            rows, hidx, mapping,
            lambda rnum, width: f"{sh.name}!A{rnum}:{col_letter(max(1, width))}{rnum}",
            "xls", warnings)
        all_items.extend(local_items)
    for i, it in enumerate(all_items, 1):
        it["id"] = str(i)
    return all_items, warnings


def parse_xlsx(path, sheet_arg, all_sheets):
    warnings = []
    with zipfile.ZipFile(path) as z:
        names = set(z.namelist())
        shared = []
        if "xl/sharedStrings.xml" in names:
            root = ET.fromstring(z.read("xl/sharedStrings.xml"))
            for si in root:
                if local(si.tag) == "si":
                    shared.append(text_of(si))

        sheets = []
        if "xl/workbook.xml" in names:
            wb = ET.fromstring(z.read("xl/workbook.xml"))
            rels = {}
            if "xl/_rels/workbook.xml.rels" in names:
                rr = ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))
                for rel in rr:
                    rels[rel.get("Id")] = rel.get("Target")
            rid_key = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
            for sh in wb.iter():
                if local(sh.tag) != "sheet":
                    continue
                name = sh.get("name", "Sheet")
                target = rels.get(sh.get(rid_key), "worksheets/sheet1.xml")
                target = target.lstrip("/")
                if not target.startswith("xl/"):
                    target = "xl/" + target
                sheets.append((name, target))
        if not sheets:
            sheets = [(os.path.basename(n), n) for n in sorted(names)
                      if n.startswith("xl/worksheets/sheet") and n.endswith(".xml")]

        selected = []
        if all_sheets:
            selected = sheets
        elif sheet_arg:
            for name, target in sheets:
                if sheet_arg == name or sheet_arg == str(sheets.index((name, target)) + 1):
                    selected = [(name, target)]
                    break
            if not selected:
                warnings.append(f"未找到指定工作表 {sheet_arg}，改用第一个工作表")
        if not selected:
            selected = sheets[:1]
        if len(sheets) > 1 and not all_sheets:
            warnings.append(f"文件含 {len(sheets)} 个工作表，默认只处理“{selected[0][0]}”；如需全部请加 --all-sheets")

        all_items = []
        for sheet_name, target in selected:
            if target not in names:
                warnings.append(f"工作表 {sheet_name} 内容缺失，已跳过")
                continue
            root = ET.fromstring(z.read(target))
            cells = {}
            max_col = 0
            rows_index = {}
            for row_elem in root.iter():
                if local(row_elem.tag) != "row":
                    continue
                rnum = int(row_elem.get("r", "0")) or len(rows_index) + 1
                rows_index[rnum] = row_elem
                for c in row_elem:
                    if local(c.tag) != "c":
                        continue
                    ref = c.get("r", "")
                    m = re.match(r"([A-Z]+)(\d+)", ref)
                    if not m:
                        continue
                    col_str, _ = m.groups()
                    col = 0
                    for ch in col_str:
                        col = col * 26 + (ord(ch) - 64)
                    max_col = max(max_col, col)
                    ctype = c.get("t")
                    value = ""
                    if ctype == "inlineStr":
                        value = text_of(c)
                    else:
                        v = next((e for e in c if local(e.tag) == "v"), None)
                        if v is not None and v.text is not None:
                            value = v.text
                            if ctype == "s":
                                try:
                                    value = shared[int(value)]
                                except (ValueError, IndexError):
                                    pass
                    cells[(rnum, col)] = str(value).strip()

            if not rows_index:
                warnings.append(f"工作表 {sheet_name} 无数据")
                continue
            row_nums = sorted(rows_index)
            rows = [[cells.get((rn, c), "") for c in range(1, max_col + 1)] for rn in row_nums]
            hidx, mapping = detect_header(rows)
            if hidx < 0:
                warnings.append(f"工作表 {sheet_name} 未识别到表头，按首行作为数据行")
                hidx = -1
                mapping = {"name": 0, "spec": None, "param": None,
                           "brand": None, "qty": None, "unit": None}
                data_start = 0
            else:
                data_start = hidx + 1

            def locator_fn(rnum, width):
                return f"{sheet_name}!A{rnum}:{col_letter(max(1, width))}{rnum}"

            merged = sum(1 for e in root.iter() if local(e.tag) == "mergeCell")
            if merged:
                warnings.append(f"工作表 {sheet_name} 含 {merged} 处合并单元格，字段对应需人工核对")

            local_items = rows_to_items(rows, hidx, mapping,
                                        lambda rnum, width: locator_fn(row_nums[rnum - 1] if rnum - 1 < len(row_nums) else rnum, width),
                                        "xlsx", warnings)
            # rows_to_items uses offset relative to full rows; rebuild locator with real row numbers
            for it, (rn, _) in zip(local_items, [(r, None) for r in row_nums[data_start:]]):
                if it["name"]:
                    it["locator"] = f"{sheet_name}!A{rn}:{col_letter(max(1, max_col))}{rn}"
            all_items.extend(local_items)
    for i, it in enumerate(all_items, 1):
        it["id"] = str(i)
    return all_items, warnings


def parse_docx(path):
    warnings = []
    with zipfile.ZipFile(path) as z:
        if "word/document.xml" not in z.namelist():
            return [], ["DOCX 缺少 word/document.xml，文件可能损坏"]
        root = ET.fromstring(z.read("word/document.xml"))
        tables = [e for e in root.iter() if local(e.tag) == "tbl"]
        if not tables:
            return [], ["未在 Word 中找到表格，可直接贴出条目文本"]
        all_items = []
        for t_idx, table in enumerate(tables, 1):
            rows = []
            for tr in table.iter():
                if local(tr.tag) != "tr":
                    continue
                cells = [local(c.tag) == "tc" for c in tr]
                row = [text_of(c) for c in tr if local(c.tag) == "tc"]
                rows.append(row)
                if any(c.get("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}val") for c in tr.iter()
                       if local(c.tag) in ("gridSpan", "vMerge")):
                    warnings.append(f"表{t_idx}含合并单元格，字段对应需人工核对")
            if not rows:
                continue
            hidx, mapping = detect_header(rows)
            # 只处理含报价列（数量/单位/单价）的表格，跳过说明表、商务条款表
            header_cells = [str(c).strip() for c in rows[hidx]] if hidx >= 0 else []
            has_quote_cols = (mapping.get("qty") is not None or mapping.get("unit") is not None or
                              any(any(h.lower() in c.lower() for h in PRICE_HINTS) for c in header_cells))
            if not has_quote_cols:
                warnings.append(f"表{t_idx}未发现数量/单位/单价列，判定为非报价表，已跳过")
                continue
            if hidx < 0:
                warnings.append(f"表{t_idx}未识别到表头，按首行作为数据行")
                hidx = -1
                mapping = {"name": 0, "spec": None, "param": None,
                           "brand": None, "qty": None, "unit": None}
            items = rows_to_items(rows, hidx, mapping,
                                  lambda rnum, width: f"表{t_idx}第{rnum}行", "docx", warnings)
            all_items.extend(items)
        for i, it in enumerate(all_items, 1):
            it["id"] = str(i)
        return all_items, warnings


def parse_csv(path):
    warnings = []
    text = None
    for enc in ("utf-8-sig", "gbk", "utf-8"):
        try:
            with open(path, "r", encoding=enc) as f:
                text = f.read()
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        return [], ["CSV 编码无法识别，请另存为 UTF-8"]
    rows = list(csv.reader(text.splitlines()))
    hidx, mapping = detect_header(rows)
    if hidx < 0:
        warnings.append("未识别到表头，按首行作为数据行")
        hidx = -1
        mapping = {"name": 0, "spec": None, "param": None,
                   "brand": None, "qty": None, "unit": None}
    items = rows_to_items(rows, hidx, mapping,
                          lambda rnum, width: f"第{rnum}行", "csv", warnings)
    return items, warnings


def parse_json(path):
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    rows = data.get("items") if isinstance(data, dict) else data
    if not isinstance(rows, list):
        return [], ["JSON 需为数组或含 items 数组的对象"]
    items = []
    for i, row in enumerate(rows, 1):
        item = {
            "id": str(row.get("id", i)),
            "locator": str(row.get("locator", f"条目{i}")),
            "name": str(row.get("name") or row.get("名称") or "").strip(),
            "name_raw": str(row.get("name_raw") or "").strip(),
            "spec": str(row.get("spec") or row.get("规格") or row.get("型号") or "").strip(),
            "param": str(row.get("param") or row.get("参数") or row.get("技术参数") or "").strip(),
            "brand": str(row.get("brand") or row.get("品牌") or "").strip(),
            "qty": str(row.get("qty") or row.get("数量") or "").strip(),
            "unit": str(row.get("unit") or row.get("单位") or "").strip(),
            "raw": row,
        }
        manufacturer = str(next((row[key] for key in MANUFACTURER_HEADERS if row.get(key)), "")).strip()
        if manufacturer:
            item["manufacturer"] = manufacturer
        if item["name"]:
            items.append(item)
    return items, []


def main():
    ap = argparse.ArgumentParser(description="Extract quote items to a unified JSON structure.")
    ap.add_argument("--input", required=True, help="xls/xlsx/docx/csv/tsv/json file")
    ap.add_argument("--out", required=True, help="output JSON path")
    ap.add_argument("--sheet", help="sheet name or 1-based index (xls/xlsx)")
    ap.add_argument("--all-sheets", action="store_true", help="process all worksheets")
    ap.add_argument("--no-desensitize", action="store_true",
                    help="跳过脱敏（默认按 workflow.md 步骤2 执行脱敏）")
    ap.add_argument("--sensitive-text", help="额外的敏感信息说明文本，如「客户名称：XX银行」")
    args = ap.parse_args()

    ext = os.path.splitext(args.input)[1].lower()
    if ext == ".xls":
        items, warnings = parse_xls(args.input, args.sheet, args.all_sheets)
    elif ext in (".xlsx", ".xlsm"):
        items, warnings = parse_xlsx(args.input, args.sheet, args.all_sheets)
    elif ext in (".docx", ".docm"):
        items, warnings = parse_docx(args.input)
    elif ext in (".csv", ".tsv"):
        items, warnings = parse_csv(args.input)
    elif ext == ".json":
        items, warnings = parse_json(args.input)
    else:
        print(json.dumps({"success": False, "error": f"unsupported_extension: {ext}"}, ensure_ascii=False))
        sys.exit(1)

    out = {
        "source_file": os.path.basename(args.input),
        "source_type": ext.lstrip("."),
        "warnings": warnings,
        "items": items,
    }
    if not args.no_desensitize:
        try:
            from desensitize import mask_items_from_items
        except ImportError:
            sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
            from desensitize import mask_items_from_items
        masked, mapping = mask_items_from_items(items, args.sensitive_text)
        out["items"] = masked
        out["desensitized"] = True
        out["sensitive_mapping"] = {k: v for k, v in mapping.items()}
        n = sum(1 for it in masked if it.get("desensitized"))
        out["desensitized_count"] = n
        if n:
            out["warnings"] = warnings + ["已对 %d 条条目执行脱敏，原始值保留在 name_raw / raw" % n]
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    print(json.dumps({"success": True, "out": args.out, "count": len(items),
                      "warnings": warnings}, ensure_ascii=False))


if __name__ == "__main__":
    main()
