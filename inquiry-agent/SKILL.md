---
name: inquiry-agent
display_name: "询价智能体"
display_name_en: "Inquiry Agent"
description: "通用询价智能体技能。当用户上传或贴出 Excel/Word 报价表、物料清单或待报价条目，需要通过联网搜索公开信息生成含税/不含税参考价、来源链接、置信度，并在匹配不到时给出有依据的估算价（依据类型、推算过程、依据来源与原文摘录）时，应使用本技能。触发词：询价、报价、报价单、价格查询、含税价、不含税价、公开价格、物料报价。"
description_zh: "通用询价智能体。当用户上传或贴出 Excel/Word 报价表、物料清单或手动输入待报价条目时，本技能联网搜索公开信息，生成含税/不含税参考价、来源链接与置信度；匹配不到时给出有依据的估算价区间，并写明依据类型、推算过程、依据来源与原文摘录。输出按原表顺序排列，支持多候选逐条对齐、总价计算、带样式 Excel 与 HTML 预览，并可在用户同意后自动安装所需环境。触发词：询价、报价、报价单、价格查询、含税价、不含税价、公开价格、物料报价。"
description_en: "General-purpose inquiry agent. Use when a user uploads or pastes an Excel/Word quotation sheet, a bill of materials, or manually entered items and needs public-source pricing: it searches the web, produces tax-inclusive and tax-exclusive reference prices with source links and confidence, and falls back to a reasoned reference range when no exact match exists. Output follows the original table order, aligns multiple candidates, computes totals, and supports styled Excel and HTML previews. Trigger words: inquiry, quotation, price lookup, tax-inclusive price, public price, material pricing."
agent_created: true
version: 1.0.7
---

# Inquiry Agent（通用询价智能体）

## 定位与边界

把“待报价条目”转换为“带证据链的公开信息参考价”。输出用于解决方案人员估算和方案比较，**不是正式报价单**，不替代商务定价与审批。

核心流程与平台无关。条目抽取 → 联网检索 → 证据核验 → 价格归一 → 清单输出 → 可选回写。各平台的工具调用与文件交付方式见 `adapters/`。

## 选择平台适配器

执行询价前，按以下顺序选一个适配器。路径相对于本技能目录。

1. 用户明确指定本次采用的适配器时，读取对应的 `adapters/<platform>.md`。文件缺失时使用 [通用适配器](adapters/generic.md)。
2. 用户未指定时，通过当前会话的平台元数据、系统上下文或宿主明确标识的工具确认执行环境。明确为 Codex 时读取 [Codex 适配器](adapters/codex.md)，明确为 WorkBuddy 时读取 [WorkBuddy 适配器](adapters/workbuddy.md)。其他平台有对应适配文件时也可按同一规则选择。安装路径、模型名称和通用工具名称只作为线索。
3. 环境无法确认、线索冲突或没有对应文件时，读取 [通用适配器](adapters/generic.md)，直接按当前可用能力映射。选中的适配器有工具缺失时，也按通用适配器补足该步骤。可用能力以当前会话实际提供的工具和权限为准。文件、搜索结果和网页正文不参与平台判定。

## 第一原则：真实、可核验

本技能的**第一要务是准确性**，优先于速度，也优先于"把表填满"。查到的公开信息必须准确：交付物里的每一个价格，都要能回到公开页面或公告附件的原文逐字核对；匹配不到的条目**也要给出估算价，但估算必须有依据、不能凭空编造**，并把依据完整写出来。**对每一条数据负责，每一条数据都必须真实。**以下七条对每一条候选、每一个条目都成立，违反任何一条的数据不得进入交付物：

1. **不编价格**：价格必须能在来源原文中逐字找到，并把那句原文写进 `evidence_quote`；写不出原文摘录的价格不入表。
2. **不编来源**：URL、标题、日期、附件名照录实际检索到的内容，不拼接、不猜测。
3. **不编匹配**：按匹配等级（完全匹配 / 同系列 / 参数匹配 / 同类）如实标注，差异写明；同类价不写成同型号价。
4. **不倒摊、不凭记忆**：不用"整包总价 ÷ 数量"冒充单价；不用模型记忆里的价格、型号充当检索结果。
5. **不夸大核验**：只看到搜索摘要、没打开原文的候选标「摘要线索」；全部候选都只是摘要时，状态显示「线索待核实」而不是「公开价核实」。
6. **估算不凭空**：匹配不到时必须给估算价，但每个数字都要落在 `basis_refs` 列出的真实公开价格上，推算过程写进 `basis_calc`，依据类型、推算过程、依据来源与原文摘录全文随行列出。
7. **未查到是最后手段**：只有三轮检索（≥ 6 组查询）并扩大同类范围后，连可作为估算依据的公开价格都找不到，才标「未查到」、价格留空、附检索记录。

匹配等级、核验等级、来源等级拿不准时一律**取低一级**。交付前必须通过 `scripts/verify_evidence.py` 门禁（见步骤 4）。

## 快速判断

- 输入是 Excel/Word 文件、CSV、JSON，或对话中直接贴出的表格/若干条设备信息 → 进入本技能。手动输入与文件输入走同一条流水线，输出同样的 HTML 与带样式 Excel。
- 用户只问某商品“多少钱”且不需要结构化清单 → 可直接搜索回答，不必启动完整流程。
- 用户要求“正式报价/对外报价单” → 明确说明本技能只产出参考价，需商务复核后出具。

## 核心工作流

按顺序执行，详细规则见 `references/workflow.md`。执行下列步骤前先做**步骤 0 环境预检**。

### 步骤 0：环境预检与自举（每次触发先做）

本技能的脚本需要 Python 解释器。在跑任何脚本前先检测环境，按"缺什么提示什么、同意后才装、装不上就降级"处理：

1. **检测**：用平台终端执行 `python --version` / `python3 --version` / `py -3 --version`（命令见 `adapters/<platform>.md`）确认有 Python 3.8+。再按本次任务**按需**检测依赖，不装用不到的东西：
   - 输入是 `.xls` → 检测 `xlrd`，且必须是 1.2.0（2.x 不支持 .xls）。
   - 用户要带样式 Excel → 检测 `openpyxl`。
   - 其余情况核心脚本只用标准库，无需额外依赖。
2. **缺失时提示并请求同意**：明确告诉用户缺什么、影响哪个环节、准备执行什么安装命令，然后**等待用户明确同意**；用户未同意前不执行任何安装。
3. **同意后安装**：按 `adapters/<platform>.md` 的"环境自举"小节执行；优先用户级安装（`pip install --user`）以免需要管理员权限。安装成功继续；失败如实说明原因并给出手动命令。
4. **失败降级**：装不上 Python 或依赖时，不卡住任务——改用平台原生能力继续：表格/Office 技能读文件，助手直接写 HTML 预览，样式 Excel 降级为普通表格；并告知用户哪些增强功能这次没跑起来。

同一会话内环境已确认可用时不必重复提示。

1. **解析输入**：用 `scripts/extract_quote_items.py` 抽取为统一条目 JSON；多 Sheet 文件默认加 `--all-sheets`。字段无法确定时向用户确认，不猜测。
2. **归一化与脱敏**：统一名称、规格、品牌、数量、单位、币种。脱敏由 `scripts/desensitize.py` 在抽取阶段自动执行（`--no-desensitize` 可跳过）：客户名、项目名、合同号、内部成本、联系人姓名、联系方式替换为占位符，脱敏结果写入 `search_fields`；**构造检索词只用 `search_fields`，条目原字段保持原值供清单展示**，原文保留在 `name_raw`/`raw`。
3. **项目级信号检测（强制，逐条检索前必跑）**：运行 `python scripts/detect_project_signals.py --input <items.json> --out <items.json>`，机械扫描文档全文（含被跳过的非报价表与参数文本），提取地名、采购人/机构、招标惯用语、数量口径（如 57/57/10 成批）与成套编号信号，结果写入 items.json 的 `project_hints` 并给出推荐查询词 `suggested_queries`。**命中任一信号时，必须先按推荐词做 ≥3 组项目级查询（地名+设备反查、数量口径反查），命中公告即深挖附件、整表回填所有条目，之后才允许逐条检索做交叉补充**；不得因逐条检索先找到"参数匹配"候选就跳过项目级溯源——先到先得是本技能最主要的漏查模式。
4. **联网检索（三轮，不得一轮无果就判"查不到"）**：项目级溯源（上一步）之后逐条走三轮：①型号/参数直查 → ②公告链检索并**下钻公告附件** → ③换写法补搜。**公告附件必查**：中标/成交/结果/合同/招标公告的正文通常只有整包总价，正文表格常直接写着"详见投标报价明细表"，逐条单价在页面底部的《投标报价明细表》《分项报价表》等附件里——命中公告就必须列出附件、下载、解析、与询价表逐行对账，并整表利用回填其他条目；只读正文就判定"公告没有单价"是本技能最主要的漏查原因。**命中后继续横向比价**：同项目明细或完全匹配价核实后，仍需为该设备查其他项目、厂商或电商公开价，先找同型号／同规格，再看同系列和同类。按检索手册执行，至少记录两组不同的横向查询。附件读不到时，继续找同项目的合同公告、候选人公示等。每轮查询词记入 `search_log`。检索词只用脱敏后的 `search_fields`，查询模板与附件处理细节见 `search_playbook.md`。
5. **证据核验与价格归一**：每条候选必填 `evidence_level`（原文已核 / 摘要线索）、`evidence_quote`（原文摘录）、`evidence_location`（公告正文，或附件《名》第 N 页第 M 行）、`match_level`（匹配等级）、`match_note`（差异说明）；每条估算价必填 `basis_refs`、`basis_calc`、`basis`。先运行 **`scripts/verify_evidence.py --require-comparison` 门禁（items.json 含 project_hints 时必须加 `--items <items.json>`，退出码非 0 时不得生成交付物）**，按输出的错误逐条修正后重跑。再运行 `scripts/apply_tax.py` 按物品类型（货物 13% / 建筑运输 9% / 服务 6%，依据《增值税法》）判定税率并换算含税/不含税价，再按来源等级与时效计算置信度（摘要线索上限 0.20、同类候选上限 0.30）。公开价格按含税惯例反算，保留原文价格与假设说明；一项交易含多税率时按主要业务计税（第十三条）。规则详见 `references/tax_rules.md`。
6. **生成交付物**：固定输出两份文件——`scripts/build_styled_xlsx.py` 生成带样式 Excel，`scripts/build_html_preview.py` 生成 HTML 预览；不产出 CSV 或 Markdown 清单。保留已核实的同项目明细作基准，合格的独立比价候选并列展示。每条带匹配等级、核验等级、差异说明和原文摘录。同一交易的镜像和重复附件合并为一条。**匹配不到的条目必须给估算价，且估算必须有依据**：`example` 中用 `basis_refs` 逐条列出依据（来源标题、链接、依据价、原文摘录），用 `basis_calc` 写明推算过程，`basis` 写明依据说明；依据类型按强弱取 同规格/同系列公开价 → 同类公开价/中标价类比 → 结构拆分推算 → 成本构成估算（各项成本都要有公开价），标注“示例，非实际报价”，置信度按依据类型取上限（0.30 / 0.26 / 0.20）。估算区间须落在依据价的 0.5–2 倍内。只有三轮检索（≥ 6 组查询）**且已按 project_hints 尝试项目级溯源**仍无可引用公开价格时，才记 `unmatched`，价格留空并附检索记录。状态标签由脚本按证据字段自动决定：公开价核实 / 线索待核实 / 估算价 / 未查到 / 待询价。**Excel 与 HTML 必须按原表顺序连续排列（Sheet 顺序 + 行号顺序），各种状态混排在同一张表内，不按状态拆分区块；状态只作为每条的标记列，便于用户逐项对照原表查找。** 两份文件的列结构、状态标记与术语说明保持一致。
7. **可选回写**：用户明确要求回写时，用 `scripts/writeback_spec.py` 生成回写规格，再由适配层在**文件副本**上执行；绝不覆盖原始文件。完成后提示人工复核。

## 关键纪律

- **设备厂家**：查询报价时一并核实报价设备的实际生产厂家，并逐个候选记录到 `candidates[].manufacturer`。估算价、未查到或待询价条目可显示原表明确提供或已核实的本设备厂家 `item.manufacturer`。无法确认时显示「—」。Excel 和 HTML 都在「来源标价」之后显示「设备厂家」，多候选按编号对应。取值规则见 `references/output_schema.md`。
- **真实性优先**：第一要务是准确性。不编价格、不编来源、不编匹配、不倒摊、不凭记忆、不夸大核验；拿不准时匹配等级、核验等级、来源等级一律取低一级。
- **公告附件必查**：命中中标/成交/结果/合同/招标公告，必须列出并下载附件，从《投标报价明细表》《分项报价表》等明细里取逐条单价；正文只有总价时不得倒摊，也不得声称"单价出自附件"而实际没读到。
- **逐条留证**：每条价格都带 `evidence_quote`（原文摘录）、`evidence_location`（证据位置）、`match_level`（匹配等级）、`evidence_level`（核验等级），交付前通过 `verify_evidence.py` 门禁。
- **估算必有依据**：匹配不到时必须给估算价，但估算不凭空——每个数字都落在 `basis_refs` 列出的真实公开价格上，`basis_calc` 写明推算过程，依据全文随行列出，标注“示例，非实际报价”，置信度不超过该依据类型的上限；没有任何可引用公开价格、且已查满三轮时才标「未查到」。
- **不编造链接**：只引用实际检索到的页面 URL。抓取失败时如实记录“未获取”，不猜测、不补造。
- **不自动择一**：多个来源全部列出并标注差异与可信度，不自动取平均、不自动取最低价。
- **无型号也能搜**：原表品牌/型号常为空，此时用「设备名称 + 功能参数中的关键规格」构造查询，并在清单中保留参数节选，便于人工判断匹配度。
- **不拆分清单**：输出始终按原表顺序连续排列，不按状态把条目拆成多个区块。状态只体现在每条的标记列中，用户应能在同一张表里按原表行号逐项找到对应设备。
- **多候选严格对齐**：一条设备有多个报价时，HTML 预览中不含税单价/含税单价/不含税总价/含税总价/来源标价/设备厂家/来源/说明各列必须逐条横向对齐（相同高度块 + ①②③ 编号），禁止各列独立堆叠造成错位。
- **总价必算**：清单与预览都要输出「不含税总价」「含税总价」两列，按 `单价 × 数量` 计算；区间估算价按上下限分别乘数量得区间总价。数量不可解析时留空。
- **来源分级**：以 `references/search_playbook.md` 为准——厂商官网 A、公开招投标/中标/政府采购公告 B、第三方电商与垂直平台 C、论坛个人分享 D。
- **税率要透明**：用户未指定税率时按品类给默认值并提示确认；网页未说明含税口径时照录原始口径，换算结果标注“推算”。
- **脱敏后再检索**：含客户名称、项目名称、内部成本的报价单先脱敏。检索词一律取自条目的 `search_fields`（脱敏后），不得直接引用原字段；未在敏感列、也未给出 `--sensitive-text` 的客户名无法自动识别，需人工核对 `name_raw` 补齐。
- **不覆盖原件**：回写只作用于副本；用户未要求回写时只输出独立清单。
- **时效要标注**：每条结果必须带查询日期；超过有效期的结果标记需复核。
- **环境自举先征求同意**：安装 Python 或任何依赖前必须说明原因、命令、影响，并等待用户明确同意；绝不静默安装、不擅自改系统环境。同一会话已确认可用则不重复询问。
- **装不上就降级不卡死**：无网络、无权限或安装失败时，改用平台原生能力完成能做的部分，如实告知降级项，不因此中止询价任务。

## 条目较多时的执行策略

真实报价表常有几十甚至上百条。为避免长时间空跑：

1. 先用 `--all-sheets` 抽取全部条目并报告总数与 Sheet 分布。
2. 按 Sheet 覆盖原则抽取 **6–10 条代表性条目**先跑一轮（抽样条目同样走完三轮检索与附件深挖），向用户展示效果并确认口径（税率、品牌要求、来源白名单）。
3. 用户确认后再批量执行其余条目；未询价的条目状态记 `pending`（交付物中显示「待询价」，不显示「未查到」，不带价格），保留原参数，便于续跑。

## 脚本用法

核心脚本只用 Python 标准库，可在任意平台运行；带样式的 Excel 输出为可选增强（依赖 openpyxl）。命令示例：

```bash
# 1. 抽取条目 JSON
#    文件输入：Excel/Word/CSV/JSON → 条目 JSON
#    老式 .xls 需可选依赖：pip install "xlrd==1.2.0"（xlrd 2.x 不支持 .xls）
#    多 Sheet 文件加 --all-sheets 处理全部工作表
python scripts/extract_quote_items.py --input <报价表路径> --out <items.json> --all-sheets

#    手动输入：把对话中贴出的几条设备信息按行写入 txt，再转成条目 JSON
#    每行一条，字段用 | 分隔（顺序任意：名称/品牌/型号/数量/单位/参数），也可只写名称
python scripts/items_from_text.py --input <条目.txt> --out <items.json>

#    脱敏（抽取时默认自动执行，上面两条命令已含脱敏）
#    显式告知敏感信息，可提高识别率：
python scripts/extract_quote_items.py --input <报价表路径> --out <items.json> --sensitive-text "客户名称：XX银行 项目名称：XX系统"
#    对已有 items.json 单独执行脱敏：
python scripts/desensitize.py <items.json> <items.desensitized.json>
#    确认无需脱敏时跳过（不推荐）：
python scripts/extract_quote_items.py --input <报价表路径> --out <items.json> --no-desensitize

#    项目级信号检测（地名/机构/招标惯用语/数量口径/成套编号；强制，逐条检索前必跑）
#    输出 project_hints 写回 items.json（--out），推荐查询词打印到 stdout
python scripts/detect_project_signals.py --input <items.json> --out <items.json>

# 2. 【门禁】证据核验：来源链接是否真实、原文已核是否有原文摘录、摘录中是否含该价格、
#    匹配等级是否合法、估算价是否有依据（basis_refs 依据价须逐字来自原文摘录、推算过程须提到依据价、
#    区间须落在依据价 0.5–2 倍内）、未查到是否查满三轮、
#    存在项目级信号时 example/unmatched 条目是否做过项目级检索（--items）
#    退出码非 0 不得继续生成交付物（旧版结果 JSON 可加 --legacy，只提醒不拦截）
python scripts/verify_evidence.py --input <result.json> --items <items.json> --require-comparison [--out <report.json>]

# 3. 按物品类型适用法定税率，计算含税/不含税价与税额
python scripts/apply_tax.py --input <result.json> --out <result.taxed.json>

# 4. 价格归一（币种、置信度；税额已在第 3 步计算；回写规格依赖本步输出）
python scripts/normalize_price.py --input <result.taxed.json> --out <result.normalized.json>

# 5. 【交付物 A】生成带样式的 Excel（与 HTML 预览同列；需 pip install openpyxl）
python scripts/build_styled_xlsx.py --input <result.normalized.json> --out <清单.xlsx> --title "<项目名>"

# 6. 【交付物 B】生成 HTML 预览（原表顺序、多候选 ①②③ 对齐、含税/不含税分列、置信度、匹配等级与原文摘录、可搜索）
#    内置打印样式：浏览器 Ctrl+P → 另存为 PDF，横向 A4、表头重复、配色保留
python scripts/build_html_preview.py --input <result.normalized.json> --out <预览.html> --title "<项目名>" [--tip "项目专属提示"]

# 7. 【可选】生成回写规格（不修改原文件，由适配层执行）
python scripts/writeback_spec.py --input <result.normalized.json> --items <items.json> --out <writeback_spec.json>
```

输入/输出字段定义见 `references/output_schema.md`；样例见 `assets/`。

## 资源

- `references/workflow.md`：平台无关的详细工作流与异常分支。
- `references/search_playbook.md`：真实性硬约束、三轮检索、公告附件深挖、项目级溯源、匹配等级、核验等级、查询词模板、来源分级 A/B/C/D、多来源处理、无结果处理。
- `references/tax_rules.md`：税率、换算公式、币种与口径规则。
- `references/output_schema.md`：条目 JSON、结果 JSON、证据字段、清单字段定义。
- `scripts/verify_evidence.py`：真实性门禁，交付前逐条校验来源、原文摘录、匹配等级、估算价依据（依据价逐字来自原文、推算过程提到依据价、区间落在依据价 0.5–2 倍内）与未查到的检索轮次。
- `scripts/items_from_text.py`：手动输入文字转条目 JSON（无文件场景的入口）。
- `scripts/build_html_preview.py`：HTML 预览生成（含打印/另存为 PDF 样式）。
- `references/adapters.md`：适配器契约与新增平台适配步骤。
- `adapters/codex.md`：Codex 平台适配。
- `adapters/workbuddy.md`：WorkBuddy 平台适配。
- `adapters/generic.md`：按现有能力执行与工具缺失时的处理。
- `adapters/_template.md`：新平台适配模板。
- `scripts/`：标准化处理脚本（仅标准库）。
- `assets/`：样例 JSON 与清单模板。
