# inquiry-agent 询价智能体 Skill

把 Excel、Word 报价表或几条设备信息交给 AI 助手，由它检索公开价格并核对来源。询价清单按原表顺序排列，列出含税与不含税单价、总价、匹配等级、置信度、来源链接和原文摘录。找不到精确结果时，可根据可引用的公开价格估算，并列出依据和推算过程。完整流程交付 **HTML 预览和带样式的 Excel**。

> 本技能只产出**内部估算参考**，不是正式报价单，不替代商务定价与审批。
>
> **第一要务是准确性**：查到的公开信息必须准确——每一个价格都必须能在公开页面或公告附件的原文中逐字核对，不编造价格、来源和匹配关系。匹配不到时也必须给估算价，但估算不是凭空来的：每个数字都要落在真实公开价格上，并把依据写出来。

## 特性

- **条目抽取**：Excel / Word / CSV / 手动输入统一解析，多 Sheet 支持，自动脱敏后再构造检索词
- **三轮检索**：型号直查 → 中标/成交/合同公告 + **公告附件深挖**（明细单价都在《投标报价明细表》等附件里）→ 换写法补搜
- **项目级溯源强制门禁**：自动检测文档中的地名、采购人、数量口径等信号（如"吉林市 + 57套"），命中即反查真实招标项目、深挖公告附件整表回填——防止"逐条泛化检索先到先得"漏掉真实同项目中标价
- **证据核验门禁**：交付前自动校验来源链接、原文摘录、匹配等级、估算依据（依据价须逐字来自原文摘录、区间落在依据价 0.5–2 倍内），不通过不出清单
- **税率与价税分离**：依据《增值税法》（2026-01-01 施行），货物 13% / 建筑运输 9% / 服务 6%，公开价按价税合计反算
- **估算价有据可查**：匹配不到时按依据强弱分级（同规格 → 同类类比 → 结构拆分 → 成本构成），每条估算附依据类型、推算过程、来源链接与原文摘录
- **跨平台** 共用核心流程。已知平台使用 WorkBuddy 或 Codex 适配器，其他环境可以按会话提供的能力执行

## 仓库结构

```
inquiry-agent-skill/
├── README.md            本文件
├── LICENSE              MIT
├── CHANGELOG.md         版本记录
└── inquiry-agent/       技能本体（整个文件夹拷进技能目录即完成安装）
    ├── SKILL.md         技能主指令（流程、硬性规则）
    ├── scripts/         抽取 / 信号检测 / 证据门禁 / 税率 / 清单与预览生成等 11 个 Python 脚本
    ├── references/      检索策略、输出字段定义、税率规则、适配器契约、完整工作流
    ├── adapters/        WorkBuddy、Codex、通用适配和新平台模板
    └── assets/          输入/输出样例
```

## 安装

### 通过对话安装

如果当前会话可以读取 GitHub 仓库并写入本机技能目录，可直接把对应的提示词发给助手。提示词应说明仓库地址、仓库内的技能目录和安装目标。

**WorkBuddy**

```text
请从 https://github.com/liuchang2978/inquiry-agent-skill 安装询价 Skill。克隆这个仓库，把仓库内的 inquiry-agent/ 整个目录复制到 ~/.workbuddy/skills/。完成后确认 ~/.workbuddy/skills/inquiry-agent/SKILL.md 存在，并告诉我如何调用。
```

WorkBuddy 的对话也支持搜索技能市场。安装本仓库时，在提示词中给出 GitHub 地址和仓库内目录。[WorkBuddy 技能文档](https://www.codebuddy.cn/docs/workbuddy/From-Beginner-to-Expert-Guide/Function-Description/Skills-Market)

**Codex**

```text
$skill-installer 从 https://github.com/liuchang2978/inquiry-agent-skill 安装仓库内的 inquiry-agent/ 目录。安装到用户主目录下的 .agents/skills/，完成后确认 ~/.agents/skills/inquiry-agent/SKILL.md 存在，并告诉我如何调用。
```

只在当前 Codex 项目中使用时，把目标改为该项目的 `.agents/skills/`。[Codex 对话安装说明](https://learn.chatgpt.com/docs/build-skills#install-curated-skills-for-local-use)

通过 GitHub 安装取得的是远端已推送的版本。要安装尚未推送的本地改动，可以在提示词中提供本地仓库路径，请助手从该目录复制。安装后按下表验证调用。

### 手动安装和验证

先克隆仓库。

```bash
git clone https://github.com/liuchang2978/inquiry-agent-skill.git
```

把仓库内的 `inquiry-agent/` 整个目录复制到对应平台的技能目录，确认 `SKILL.md` 位于下表所示位置。Windows 下的 `~` 表示用户主目录，例如 `C:\Users\<用户名>`。

| 平台 | 安装后的 `SKILL.md` 路径 | 验证调用 |
|---|---|---|
| WorkBuddy | `~/.workbuddy/skills/inquiry-agent/SKILL.md` | 重开会话，输入「用询价智能体查一台 10 kVA UPS 的公开价格」 |
| Codex 用户级 | `~/.agents/skills/inquiry-agent/SKILL.md` | 在技能选单选中 `inquiry-agent`，或用 `$inquiry-agent` 附上询价条目 |
| Codex 项目级 | `<项目目录>/.agents/skills/inquiry-agent/SKILL.md` | 在该项目的 Codex 会话中调用 `inquiry-agent` |

Codex 技能列表未更新时，重启 Codex。已有同名技能时，核对本次加载的目录。更新仓库后，手动复制安装的副本也需要同步更新。[Codex Skill 文档](https://learn.chatgpt.com/docs/build-skills#where-codex-loads-local-skills)

### 运行依赖

核心脚本需要 Python 3.8+。带样式的 Excel 使用 `openpyxl`，老式 `.xls` 使用 `xlrd==1.2.0`。公告 PDF 优先用平台现有能力解析，也可使用已有的 `pdftotext` 或 `pdfplumber`。缺少所需环境时，助手会说明影响和安装命令，经用户同意后再安装。

如果仅缺少 Excel 生成能力，证据核验通过后仍可交付 HTML。若没有可用的 Python，无法运行证据门禁时，可先整理条目、来源线索和检索进度，待核验通过后再交付含价格的清单。

## 使用

不需要记命令，直接说需求并给出文件：

- "帮我询价这份表：@`C:\...\设备询价参数.xls`，有多个 sheet 都看一下"
- "把这份 Word 需求表询价：@`...\询价需求表.docx`"
- "手动询价几条：会议室平板 65寸 5台、华为交换机 S5735 3台、UPS 10kVA 2套"

触发词：询价、报价、报价单、价格查询、含税价、不含税价、公开价格、物料报价。

助手自动执行：解析条目 → 信号检测（命中则项目级溯源先行）→ 三轮检索 → 逐条证据核验 → 含税/不含税计算 → 生成清单与预览。条目多时（几十条以上）先抽 6–10 条代表项确认口径，再批量执行其余。

## 输出

| 文件 | 内容 |
|---|---|
| `HTML 预览` | 主交付。按原表顺序连续排列，多候选 ①②③ 横向对齐，含税/不含税分列，带搜索框；说明列含匹配等级、核验等级与证据位置，悬停显示原文摘录；内置打印样式，`Ctrl+P` 可另存为 PDF |
| `带样式 Excel` | 与 HTML 同 15 列，「来源标价」后显示「设备厂家」。冻结首行、自动筛选、状态/置信度分色、来源超链接；另有「说明」sheet |

状态标签五种：**公开价核实 / 线索待核实 / 估算价 / 未查到 / 待询价**。每条候选标注**匹配等级**（完全匹配 / 同系列 / 参数匹配 / 同类）与**核验等级**（原文已核 / 仅搜索摘要）。

## 口径与边界

- **来源分级**：厂商官网 A、招投标公告 B、第三方平台 C、论坛分享 D；置信度 = 等级基准（0.95/0.80/0.60/0.30）× 时效系数（30 天内 1.0 → 超 180 天 0.5）。
- **公开价候选全列出**供比对，不自动取平均或最低价。
- **估算区间**必须落在真实公开价的 0.5–2 倍内，依据价逐字来自原文摘录（门禁强制）。
- **不编造、不覆盖原件**：不编造价格、链接、摘录与匹配关系；不用整包总价倒摊单价；不绕过登录/验证码/反爬；回写只写文件副本。

## 平台识别与扩展

1. 用户可以明确选择适配器，例如「本次使用 Codex 适配器」。
2. 用户未指定时，助手根据当前会话的平台信息，选择 [WorkBuddy](inquiry-agent/adapters/workbuddy.md) 或 [Codex](inquiry-agent/adapters/codex.md) 等专用适配器。
3. 平台无法确认、适配文件缺失或专用工具不可用时，按[通用适配器](inquiry-agent/adapters/generic.md)查找可用能力。受工具或权限限制而尚未完成的条目标为「待询价」。完成规定检索、仍无可引用价格时才标为「未查到」。

需要固定其他平台的工具入口或交付方式时，按[适配器契约](inquiry-agent/references/adapters.md)复制并填写[模板](inquiry-agent/adapters/_template.md)。除了搜索，还要确认平台能否打开公告原文、取得附件并读出明细单价。

## 脚本命令速查（可选）

以下命令从仓库根目录开始。若 Skill 安装在项目外，可从实际加载的 `SKILL.md` 所在目录定位 `scripts/`，以脚本的绝对路径执行，并把输入和输出指向任务工作区。

```bash
cd inquiry-agent

# 1. 抽取条目（多 Sheet 加 --all-sheets；手动输入用 items_from_text.py）
python scripts/extract_quote_items.py --input "报价表.xlsx" --out items.json --all-sheets

# 2. 项目级信号检测（地名/采购人/数量口径，强制先行）
python scripts/detect_project_signals.py --input items.json --out items.json
```

助手检索并核对公开价格后，按[结果字段定义](inquiry-agent/references/output_schema.md)整理 `result.json`，再执行证据核验。

```bash
# 3. 证据门禁
python scripts/verify_evidence.py --input result.json --items items.json --require-comparison
```

证据门禁返回成功后，再计算税价并生成交付物。

```bash
# 4. 税率判定与价税分离 → 价格归一
python scripts/apply_tax.py --input result.json --out result.taxed.json
python scripts/normalize_price.py --input result.taxed.json --out result.normalized.json

# 5. 交付物：带样式 Excel（需 openpyxl）+ HTML 预览
python scripts/build_styled_xlsx.py --input result.normalized.json --out 清单.xlsx --title "项目名"
python scripts/build_html_preview.py --input result.normalized.json --out 预览.html --title "项目名"
```

详见[检索策略](inquiry-agent/references/search_playbook.md)和[税率规则](inquiry-agent/references/tax_rules.md)。

## License

[MIT](LICENSE)
