#!/usr/bin/env python3
"""把手动输入的条目文字转换成标准条目 JSON。

输入方式：
  1) 文本文件（每行一条，字段用 | 、制表符、逗号或分号分隔）
  2) 标准输入（--input -）

支持两种写法：
  A. 结构化：名称 | 品牌 | 型号 | 数量 | 单位 | 参数说明
     （字段顺序可任意，脚本按内容自动识别数量/单位/型号/品牌，其余为名称与参数）
  B. 自由写法：千兆交换机 5台；或「交换机，5，台，24口千兆」
     （只有名称时数量默认 1、单位默认「项」）

输出格式与 extract_quote_items.py 一致，可直接进入询价流水线。
仅依赖 Python 标准库。
"""
import argparse
import json
import re
import sys

UNITS = {
    "台", "套", "个", "只", "件", "张", "块", "片", "支", "把", "部", "路", "门",
    "米", "箱", "批", "项", "人天", "次", "年", "月", "套/节点", "㎡", "平方米",
    "平米", "m2", "u", "U", "芯", "对", "组", "架", "柜", "条", "根", "盘", "扇",
    "座", "间", "处", "点", "路", "系统", "license", "License",
}
UNIT_CANON = {"平方米": "㎡", "平米": "㎡", "m2": "㎡", "M2": "㎡"}
BRANDS = {
    "华为", "HUAWEI", "huawei", "H3C", "h3c", "新华三", "锐捷", "Ruijie", "中兴", "ZTE",
    "思科", "Cisco", "海康", "海康威视", "Hikvision", "大华", "Dahua", "宇视", "Uniview",
    "联想", "浪潮", "曙光", "中科可控", "长城", "同方", "兆芯", "飞腾", "龙芯", "麒麟",
    "希沃", "seewo", "鸿合", "讯维", "Yamaha", "雅马哈", "博世", "BOSCH", "索尼", "SONY",
    "三星", "SAMSUNG", "LG", "施耐德", "APC", "维谛", "艾默生", "Polycom", "宝利通",
    "真地", "中控智慧", "中控", "达实", "霍尼韦尔", "Honeywell", "亚克力", "图腾", "APC",
    "Aruba", "爱快", "TP-LINK", "D-Link", "水星", "MERCURY", "TCL", "创维", "海信",
}
NUM_RE = re.compile(r"^[0-9]+(?:\.[0-9]+)?$")
QTY_UNIT_RE = re.compile(r"^([0-9]+(?:\.[0-9]+)?)\s*([\u4e00-\u9fa5A-Za-z㎡]+)$")
MODEL_RE = re.compile(r"[A-Za-z]")
HEADER_WORDS = ("名称", "品名", "设备", "物料", "项目", "产品", "序号", "数量", "单位",
                "规格", "型号", "品牌", "参数", "要求", "单价", "备注")


def is_number(value):
    return bool(NUM_RE.match(value.strip()))


def canon_unit(value):
    return UNIT_CANON.get(value, value)


def split_fields(line):
    for sep in ("|", "｜", "\t", ";", "；"):
        if sep in line:
            return [p.strip() for p in line.split(sep) if p.strip()]
    for sep in ("，", ","):
        if sep in line:
            parts = [p.strip() for p in line.split(sep) if p.strip()]
            if len(parts) >= 2:
                return parts
    # 自由写法：末尾直接跟数量和单位，如「千兆交换机 5台」
    m = re.match(r"^(.*?)\s*([0-9]+(?:\.[0-9]+)?)\s*([\u4e00-\u9fa5A-Za-z㎡]{1,4})$", line.strip())
    if m and m.group(1).strip() and canon_unit(m.group(3)) in UNITS:
        return [m.group(1).strip(), m.group(2), canon_unit(m.group(3))]
    return [line.strip()] if line.strip() else []


def has_chinese(value):
    return bool(re.search(r"[\u4e00-\u9fa5]", value))


def is_model(value):
    # 型号不含中文；含中文的描述性文字（如「65寸 4K触控」）一律不当型号
    if has_chinese(value) or not MODEL_RE.search(value) or len(value) > 40:
        return False
    if re.fullmatch(r"[A-Za-z0-9\-_/\.]+", value):
        return True
    return bool(re.search(r"[0-9]", value))


def looks_like_header(fields):
    joined = "".join(fields)
    if len(joined) > 40:
        return False
    hits = sum(1 for w in HEADER_WORDS if w in joined)
    return hits >= 2 and not is_number(fields[0]) if fields else False


def classify(fields):
    qty = unit = spec = brand = name = ""
    params = []
    for raw in fields:
        p = raw.strip()
        if not p:
            continue
        if not qty and is_number(p):
            qty = p
            continue
        m = QTY_UNIT_RE.match(p)
        if m and not qty and canon_unit(m.group(2)) in UNITS:
            qty, unit = m.group(1), canon_unit(m.group(2))
            continue
        if p in UNITS and not unit:
            unit = canon_unit(p)
            continue
        if p in BRANDS and not brand:
            brand = p
            continue
        if not spec and is_model(p):
            spec = p
            continue
        if not name:
            # 有中文的描述性字段优先当名称；纯规格（如 65寸 4K）先暂存为参数
            if has_chinese(p) or not params:
                name = p
            else:
                params.append(p)
        else:
            params.append(p)
    return {
        "name": name,
        "spec": spec,
        "brand": brand,
        "qty": qty or "1",
        "unit": unit or "项",
        "param": "；".join(params),
    }


def parse_text(text, source="手动输入"):
    items, warnings = [], []
    for lineno, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#") or line.startswith("//"):
            continue
        fields = split_fields(line)
        if not fields:
            continue
        if looks_like_header(fields):
            continue
        data = classify(fields)
        if not data["name"]:
            warnings.append(f"第{lineno}行未能识别设备名称，已跳过")
            continue
        items.append({
            "id": str(len(items) + 1),
            "locator": f"手动输入第{len(items) + 1}条",
            "name": data["name"],
            "name_raw": data["name"],
            "spec": data["spec"],
            "brand": data["brand"],
            "qty": data["qty"],
            "unit": data["unit"],
            "param": data["param"],
            "raw": {"输入行": line},
        })
    if not items:
        warnings.append("未识别到任何条目，请检查输入格式：每行一条，字段用 | 或逗号分隔")
    return {"source_file": source, "source_type": "manual",
            "warnings": warnings, "items": items}, warnings


def main():
    ap = argparse.ArgumentParser(description="手动输入文字 → 标准条目 JSON")
    ap.add_argument("--input", required=True, help="文本文件路径，或 - 表示从标准输入读取")
    ap.add_argument("--out", required=True, help="输出 JSON 路径")
    ap.add_argument("--source", default="手动输入", help="来源名称，写入 source_file")
    ap.add_argument("--no-desensitize", action="store_true",
                    help="跳过脱敏（默认按 workflow.md 步骤2 执行脱敏）")
    ap.add_argument("--sensitive-text", help="额外的敏感信息说明文本，如「客户名称：XX银行」")
    args = ap.parse_args()
    if args.input == "-":
        text = sys.stdin.read()
    else:
        with open(args.input, encoding="utf-8") as f:
            text = f.read()
    data, warnings = parse_text(text, args.source)
    if not args.no_desensitize:
        try:
            from desensitize import mask_items_from_items
        except ImportError:
            sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
            from desensitize import mask_items_from_items
        masked, mapping = mask_items_from_items(data["items"], args.sensitive_text)
        data["items"] = masked
        data["desensitized"] = True
        data["sensitive_mapping"] = {k: v for k, v in mapping.items()}
        n = sum(1 for it in masked if it.get("desensitized"))
        data["desensitized_count"] = n
        if n:
            warnings = warnings + ["已对 %d 条条目执行脱敏，原始值保留在 name_raw / raw" % n]
            data["warnings"] = warnings
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print(json.dumps({"success": True, "out": args.out, "count": len(data["items"]),
                      "desensitized_count": data.get("desensitized_count", 0),
                      "warnings": warnings}, ensure_ascii=False))


if __name__ == "__main__":
    main()
