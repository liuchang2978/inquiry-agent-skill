# inquiry-agent 询价智能体 Skill

把报价表或几条设备信息交给 AI 助手，联网检索公开价格，产出**按原表顺序排列**的询价清单：含税/不含税单价与总价、来源链接、置信度、匹配等级、原文摘录；匹配不到的条目给出**有依据的估算价**（依据类型、推算过程、依据来源与原文摘录全文列出）。输出固定为 **HTML 预览 + 带样式 Excel** 两份文件。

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
- **平台无关**：核心流程不含平台专有工具名，联网/抓取/文件能力通过 `adapters/` 适配，默认适配 WorkBuddy，可按模板新增其他平台

## 仓库结构

```
inquiry-agent-github/
├── README.md            本文件
├── LICENSE              MIT
├── CHANGELOG.md         版本记录
└── inquiry-agent/       技能本体（整个文件夹拷进技能目录即完成安装）
    ├── SKILL.md         技能主指令（流程、硬性规则）
    ├── scripts/         抽取 / 信号检测 / 证据门禁 / 税率 / 清单与预览生成等 11 个 Python 脚本
    ├── references/      检索策略、输出字段定义、税率规则、适配器契约、完整工作流
    ├── adapters/        平台适配（默认 WorkBuddy，含新平台模板）
    └── assets/          输入/输出样例
```

## 安装（WorkBuddy）

### 方式一：对话提示词安装（推荐）

把下面这段话直接发给 WorkBuddy 助手，其余交给它：

> 帮我从 GitHub 安装一个询价技能，仓库地址：https://github.com/liuchang2978/inquiry-agent-skill 。请克隆仓库（遇到网络问题可走本机代理 http://127.0.0.1:7890），把仓库里的 `inquiry-agent/` 文件夹复制到用户级技能目录 `~/.workbuddy/skills/inquiry-agent/`（Windows 为 `C:\Users\<用户名>\.workbuddy\skills\inquiry-agent\`），注意不要出现两层嵌套。完成后告诉我如何验证。

助手会自动执行克隆 → 复制 → 校验目录结构，并提示重启会话。装好后说一句"帮我询价"验证。

> 注意：直接说"安装 skill"走的是 WorkBuddy 技能市场检索，搜不到 GitHub 仓库；安装 GitHub 技能需要像上面这样把仓库地址明确给到助手。

### 方式二：手动安装

1. 克隆本仓库：

   ```bash
   git clone https://github.com/liuchang2978/inquiry-agent-skill.git
   ```

2. 把 `inquiry-agent/` 整个文件夹复制到用户级技能目录：

   ```
   <用户主目录>/.workbuddy/skills/inquiry-agent/
   ```

   - Windows：`C:\Users\<用户名>\.workbuddy\skills\inquiry-agent\`
   - macOS / Linux：`~/.workbuddy/skills/inquiry-agent/`

   注意是 `skills/inquiry-agent/` 一层，**不要**变成 `skills/inquiry-agent/inquiry-agent/` 两层。

3. 重启 WorkBuddy 会话，让技能被加载。

**无需手动安装 Python 或依赖**：技能触发时会先检查环境。缺 Python 3.8+ 或缺依赖时，助手会说明缺什么、影响什么，**征得同意后**才安装（优先用户级，不需要管理员权限）：

- 生成**带样式 Excel** 时装 `openpyxl`
- 输入是**老式 `.xls`** 时装 `xlrd==1.2.0`（2.x 不支持 .xls）
- 其余情况只用 Python 标准库，零额外依赖

装不上时自动降级用平台原生能力完成能做的部分（HTML 预览照常产出，样式 Excel 降级为普通表格），不卡住任务。

**验证安装**：对话里说一句"帮我询价"，助手开始询问报价表或条目即生效。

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
| `带样式 Excel` | 与 HTML 同 14 列，冻结首行、自动筛选、状态/置信度分色、来源超链接；另有「说明」sheet |

状态标签五种：**公开价核实 / 线索待核实 / 估算价 / 未查到 / 待询价**。每条候选标注**匹配等级**（完全匹配 / 同系列 / 参数匹配 / 同类）与**核验等级**（原文已核 / 仅搜索摘要）。

## 口径与边界

- **来源分级**：厂商官网 A、招投标公告 B、第三方平台 C、论坛分享 D；置信度 = 等级基准（0.95/0.80/0.60/0.30）× 时效系数（30 天内 1.0 → 超 180 天 0.5）。
- **公开价候选全列出**供比对，不自动取平均或最低价。
- **估算区间**必须落在真实公开价的 0.5–2 倍内，依据价逐字来自原文摘录（门禁强制）。
- **不编造、不覆盖原件**：不编造价格、链接、摘录与匹配关系；不用整包总价倒摊单价；不绕过登录/验证码/反爬；回写只写文件副本。

## 适配其他平台

核心流程平台无关。复制 `adapters/_template.md` 为 `adapters/<平台>.md`，按 `references/adapters.md` 契约填入平台工具映射（`web_search` / `web_fetch` / `fetch_attachment` / `parse_attachment` / `read_file` / `write_office`）。附件下载与解析两项直接决定能否读到公告附件里的明细单价，平台具备就务必映射。

## 脚本命令速查（可选）

```bash
cd inquiry-agent

# 1. 抽取条目（多 Sheet 加 --all-sheets；手动输入用 items_from_text.py）
python scripts/extract_quote_items.py --input <报价表> --out items.json --all-sheets

# 2. 项目级信号检测（地名/采购人/数量口径，强制先行）
python scripts/detect_project_signals.py --input items.json --out items.json

# 3. 证据门禁（不通过退出码 1，不得生成交付物）
python scripts/verify_evidence.py --input result.json --items items.json

# 4. 税率判定与价税分离 → 价格归一
python scripts/apply_tax.py --input result.json --out result.taxed.json
python scripts/normalize_price.py --input result.taxed.json --out result.normalized.json

# 5. 交付物：带样式 Excel（需 openpyxl）+ HTML 预览
python scripts/build_styled_xlsx.py --input result.taxed.json --out 清单.xlsx --title "项目名"
python scripts/build_html_preview.py --input result.taxed.json --out 预览.html --title "项目名"
```

字段定义见 `inquiry-agent/references/output_schema.md`，检索策略见 `references/search_playbook.md`，税率规则见 `references/tax_rules.md`。

## License

[MIT](LICENSE)
