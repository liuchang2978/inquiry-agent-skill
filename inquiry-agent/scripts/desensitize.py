#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""脱敏：把条目中的敏感信息替换为占位符。

规则来源：references/workflow.md 步骤 2「敏感信息：客户名、项目名、合同号、
内部成本、联系人姓名一律替换为占位符后再检索。」

两种模式：
  masked  —— 供检索词构造使用，敏感串替换为占位符
  raw     —— 保留原文，供清单展示使用

本模块只做「显式配置 + 字段名启发式」两类检测，不做语义推断；
未配置的客户名若出现在名称或参数里，只能靠人工或上游字典拦截。
"""
import re

# 占位符形式：方括号包裹，便于从还原后的文本中区分
PLACEHOLDER = {
    "客户名": "[客户名]",
    "项目名": "[项目名]",
    "合同号": "[合同号]",
    "内部成本": "[内部成本]",
    "联系人姓名": "[联系人姓名]",
    "联系方式": "[联系方式]",
}

# 字段名启发式：字段名本身命中即视为敏感列
SENSITIVE_FIELD_HINTS = (
    "客户", "甲方", "委托方", "采购方", "业主", "项目名称", "项目名",
    "合同", "合同号", "编号", "成本", "底价", "预算", "联系人", "联系电话",
    "电话", "手机", "邮箱", "地址",
)

# 参数文本里的金额与联系方式模式
_AMOUNT_PATTERNS = [
    re.compile(r"(?:￥|¥|RMB|CNY)\s*\d[\d,]*(?:\.\d+)?\s*元?"),
    re.compile(r"\d[\d,]*(?:\.\d+)?\s*(?:万元|元)(?![/每])"),
    re.compile(r"\d[\d,]*(?:\.\d+)?\s*元(?:以内|以下|以上)?"),
]
_CONTACT_PATTERNS = [
    re.compile(r"1[3-9]\d{9}"),
    re.compile(r"\d{3,4}-\d{7,8}"),
    re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+"),
]

# 合同号/订单号类：字母数字混合且含连字符或"字""号"字样
_CODE_PATTERNS = [
    re.compile(r"\b[A-Z]{2,4}[-_]?\d{4,}[-_]\d{2,}\b"),
    re.compile(r"(?:合同|订单|协议)[编号]?\s*[:：]?\s*[A-Za-z0-9\-_]{6,}"),
]

# 中文姓名模式：需有上下文前缀（联系人/负责人/经理 等），避免误伤普通词
_NAME_CONTEXT = r"(?:联系人|负责人|项目经理|销售代表|业务员|经理)"
_CN_NAME_PATTERNS = [
    re.compile(_NAME_CONTEXT + r"\s*[:：]?\s*([\u4e00-\u9fa5]{2,4})(?=[，,。;；\s]|$)"),
    re.compile(_NAME_CONTEXT + r"\s*[:：]\s*([\u4e00-\u9fa5]{2,4})"),
]


def _mask_text(text, mapping, mask_fields=True):
    """对单个文本串做占位符替换。"""
    if not text:
        return text, False
    out = text
    hit = False
    if mask_fields:
        for pat in _CN_NAME_PATTERNS:
            if pat.search(out):
                out = pat.sub(lambda m: m.group(0).replace(m.group(1), PLACEHOLDER["联系人姓名"]), out)
                hit = True
        for pat in _CODE_PATTERNS:
            if pat.search(out):
                out = pat.sub(PLACEHOLDER["合同号"], out)
                hit = True
        for pat in _CONTACT_PATTERNS:
            if pat.search(out):
                out = pat.sub(PLACEHOLDER["联系方式"], out)
                hit = True
        for pat in _AMOUNT_PATTERNS:
            if pat.search(out):
                out = pat.sub(PLACEHOLDER["内部成本"], out)
                hit = True
    for key, token in mapping.items():
        if key and key in out:
            out = out.replace(key, PLACEHOLDER.get(key, "[%s]" % key))
            hit = True
    return out, hit


def mask_item(item, mapping=None):
    """返回带脱敏检索字段的条目副本。mapping 为 {敏感原值: 敏感类别}。

    设计要点：脱敏只作用于「检索词」，不改动条目本身的展示字段。
    - 条目原字段（name/spec/param/brand）保持原值，供清单展示与对照原表；
    - 新增 search_fields，内含脱敏后的 name/spec/param，构造检索词时只用它；
    - 敏感原值永远保留在 name_raw 与 raw 中，便于追溯与复核。

    识别方式：
    1) 显式 mapping 命中的原值 → 对应类别占位符；
    2) 字段名命中 SENSITIVE_FIELD_HINTS 的列 → 整列占位；
    3) 文本中的金额、联系方式、合同号 → 按模式占位。
    """
    mapping = mapping or {}
    out = dict(item)
    out.setdefault("name_raw", item.get("name", ""))
    hits = []

    # 1) 整列敏感字段：按字段名判断
    for field in list(out.keys()):
        if field in ("name_raw", "raw", "id", "locator", "search_fields"):
            continue
        if not isinstance(out.get(field), str):
            continue
        if any(h in field for h in SENSITIVE_FIELD_HINTS):
            out[field] = PLACEHOLDER["客户名"]
            hits.append("%s=整列敏感" % field)

    # 2) 检索专用字段：逐个脱敏
    search_fields = {}
    for field in ("name", "spec", "param", "brand"):
        val = item.get(field)
        if not isinstance(val, str) or not val:
            search_fields[field] = val
            continue
        new_val, hit = _mask_text(val, mapping)
        if hit:
            search_fields[field] = new_val
            hits.append("%s=模式/字典" % field)
        else:
            search_fields[field] = val

    # 3) 整列敏感字段的检索值也用占位符
    for field in list(out.keys()):
        if field in ("name_raw", "raw", "id", "locator", "search_fields"):
            continue
        if isinstance(out.get(field), str) and any(h in field for h in SENSITIVE_FIELD_HINTS):
            search_fields[field] = PLACEHOLDER["客户名"]

    out["search_fields"] = search_fields
    out["name_raw"] = item.get("name", "")
    out["desensitized"] = bool(hits)
    if hits:
        out["desensitized_fields"] = hits
    return out


def search_text(item):
    """构造检索词时使用的文本：只取脱敏后的字段，拼接为一段可检索文本。

    检索词构造应调用本函数，不要直接使用 item 的原始 name/spec/param。
    """
    sf = item.get("search_fields") or {}
    parts = []
    for field in ("brand", "name", "spec", "param"):
        val = sf.get(field)
        if val:
            parts.append(str(val))
    return " ".join(parts)


def mask_items(items, mapping=None):
    return [mask_item(it, mapping) for it in items]


def build_mapping_from_text(text, keys=("客户名称", "客户名", "项目名称", "项目名",
                                        "合同号", "联系人", "联系人姓名")):
    """从一段说明文字里抠出「字段名: 值」形式，构成显式敏感字典。

    例：「客户名称：XX银行  项目名称：XX系统集成」→ {"XX银行": "客户名", "XX系统集成": "项目名"}
    """
    mapping = {}
    if not text:
        return mapping
    for key in keys:
        pat = re.compile(key + r"\s*[:：]\s*([^\s，,；;、\n\t]+)")
        for m in pat.finditer(text):
            val = m.group(1).strip()
            if len(val) < 2:
                continue
            cat = "客户名" if "客户" in key else (
                "项目名" if "项目" in key else (
                "合同号" if "合同" in key else "联系人姓名"))
            mapping[val] = cat
    return mapping


def mask_items_from_items(items, extra_text=None):
    """便捷入口：从条目自身 + 可选补充文字构建字典后整体脱敏。"""
    mapping = {}
    if extra_text:
        mapping.update(build_mapping_from_text(extra_text))
    for it in items:
        raw = it.get("raw") or {}
        if isinstance(raw, dict):
            for key, val in raw.items():
                if any(h in str(key) for h in SENSITIVE_FIELD_HINTS) and val:
                    mapping[str(val)] = ("客户名" if ("客户" in str(key) or "甲方" in str(key)
                                                 or "采购方" in str(key))
                                         else "项目名" if "项目" in str(key)
                                         else "合同号" if "合同" in str(key)
                                         else "联系人姓名")
    return mask_items(items, mapping), mapping


if __name__ == "__main__":
    import argparse
    import json
    import os
    import sys

    ap = argparse.ArgumentParser(description="对已有 items.json 执行脱敏")
    ap.add_argument("src", help="条目 JSON 路径")
    ap.add_argument("dst", nargs="?", help="输出 JSON 路径；省略则打印到标准输出")
    ap.add_argument("--sensitive-text", help="额外的敏感信息说明文本，如「客户名称：XX银行」")
    args = ap.parse_args()

    with open(args.src, "r", encoding="utf-8") as f:
        data = json.load(f)
    items = data.get("items") if isinstance(data, dict) else data
    if not isinstance(items, list):
        print("输入需为数组或含 items 数组的对象")
        sys.exit(1)
    masked, mapping = mask_items_from_items(items, args.sensitive_text)
    if isinstance(data, dict):
        data["items"] = masked
        data["desensitized"] = True
        data["sensitive_mapping"] = dict(mapping)
        data["desensitized_count"] = sum(1 for it in masked if it.get("desensitized"))
    else:
        data = masked
    text = json.dumps(data, ensure_ascii=False, indent=2)
    if args.dst:
        with open(args.dst, "w", encoding="utf-8") as f:
            f.write(text)
        print("已脱敏条目 %d 条，识别敏感值 %d 个 → %s" %
              (len(masked), len(mapping), args.dst))
        for k, v in mapping.items():
            print("  %s → %s" % (v, k))
    else:
        print(text)
