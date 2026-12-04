# WorkBuddy 适配器

当前运行环境确认为 WorkBuddy，或用户明确选择 WorkBuddy 适配器时使用。工具缺失时参考 [通用适配器](generic.md)。

## 能力映射

| 能力代号 | WorkBuddy 实现 | 调用要点 |
|---|---|---|
| `web_search` | 内置联网搜索工具 | 保留用户给出的品牌、型号原文；涉及近期信息时按当前时间筛选 |
| `web_fetch` | 内置网页抓取工具 | 抓取页面正文用于核对价格口径与日期；抓取失败如实记录。抓取公告页时**明确要求"列出页面全部附件的名称与下载链接"** |
| `fetch_attachment` | 网页抓取工具取出附件直链 → 终端 `curl -L -o <文件> "<附件直链>"` 下载到工作目录 | 附件多为 pdf/docx/xlsx/zip 的公开直链；返回 403、验证码、需登录时**不绕过**，记录附件名与原因后改找同项目的其他公告 |
| `parse_attachment` | PDF：优先用平台自带的 PDF 解析能力；平台无该能力时，经用户同意后 `pip install --user pdfplumber` 用 Python 提取文本与表格（`page.extract_tables()`，输出转 JSON 供脚本比对），或用系统已有 `pdftotext -layout` 取文本再按列对齐；docx/xlsx：`extract_quote_items.py` 或表格/Office 能力；zip：Python 标准库解压；扫描件：看图/OCR 能力 | 文本型 PDF 直接取单元格；扫描件读不准的数字不采用；PDF 解析出的中文若为乱码（latin-1 转置），用 `s.encode('latin-1').decode('utf-8')` 修复后再用；定位到行后把整行原文摘录进 `evidence_quote` |
| `read_file` | 核心脚本 `extract_quote_items.py`（xls/xlsx/docx/csv）；复杂表格可用表格技能 | 先跑核心脚本；`.xls` 需 `xlrd==1.2.0`；多层表头/合并单元格时改用表格技能复核 |
| `write_file` | 文件写入工具 | 生成 HTML/JSON 交付物与中间文件 |
| `write_office` | 表格技能（Excel）/ Office 路由 + 本地编辑技能（Word） | 只写副本，不覆盖原件 |
| `present_file` | 文件预览工具 | 最终交付时展示清单文档 |

## 环境自举（检测 → 同意 → 安装 → 降级）

脚本需要 Python 3.8+。每次触发先检测，按需安装，装不上就降级。**任何安装前必须向用户说明并等待明确同意。**

**1. 检测命令**（终端工具执行，取第一个能用的）：

```bash
python3 --version      # macOS / Linux
python --version       # Windows 或部分 Linux
py -3 --version        # Windows Python 启动器
```

确认版本 ≥ 3.8。再按需查依赖：
```bash
python -m pip show openpyxl          # 要带样式 Excel 时
python -c "import xlrd; print(xlrd.__version__)"   # 输入是 .xls 时，须为 1.2.0
```

**2. 安装 Python**（用户同意后按系统选一条；有包管理器优先用，无需管理员权限优先）：

```bash
# Windows： winget（推荐，用户级）
winget install -e --id Python.Python.3.12 --scope user
# Windows： 若无 winget，提示从 https://www.python.org/downloads/ 下载安装并勾选 Add Python to PATH

# macOS： Homebrew
brew install python@3.12
# macOS： 若无 brew，提示从 python.org 下载安装包

# Linux（Debian/Ubuntu）
sudo apt-get update && sudo apt-get install -y python3 python3-pip
# Linux（RHEL/CentOS/Fedora）
sudo dnf install -y python3 python3-pip
```

安装后重新检测一次；若当前会话 PATH 未刷新，提示用户重开会话再继续。

**3. 安装依赖**（用户同意后；`--user` 避免管理员权限）：

```bash
python -m pip install --user openpyxl
python -m pip install --user "xlrd==1.2.0"     # 注意 xlrd 2.x 不支持 .xls
```

**4. 失败降级**：无网络、无权限、包管理器缺失或安装报错时，停止重试，告知用户失败原因和手动安装命令，然后用平台原生能力继续：表格技能读 Excel/Word、助手直接写 HTML 预览、样式 Excel 降级为普通表格。不因装不上依赖而中止询价。

## 平台约定

1. 用户在对话中上传的 Excel/Word 文件，先确认文件路径；若无法获取路径，请用户另存到工作区后再处理。
2. 涉及本地 Excel 内容读取/编辑时，先加载表格技能；涉及本地 Word 内容读取/编辑时，先加载 Office 路由技能。仅运行核心脚本做只读抽取时可不加载，但若脚本提示格式复杂，应切换为平台技能。
3. 联网搜索得到的 URL 可直接写入清单；不要编造链接、价格、原文摘录。没打开原文的候选 `evidence_level` 标「摘要线索」。
4. 命中中标/成交/结果/合同/招标公告时，按 `references/search_playbook.md`「公告附件深挖」取附件读明细单价；附件拿不到就如实记录，不填单价。
5. 最终交付固定为 HTML 预览 + 带样式 Excel 两份文件；不产出 CSV 或 Markdown 清单。
6. **匹配不到的条目必须给估算价，但估算必须有依据**：按 `search_playbook.md`「无结果处理」找可作为依据的公开价格（同规格/同类公开价 → 结构拆分 → 成本构成），`example` 里用 `basis_refs` 逐条列出依据（来源标题、链接、依据价、原文摘录），`basis_calc` 写明推算过程，`basis` 写明依据说明。没有任何依据的估算不得出现；查满三轮（≥ 6 组查询）并扩大同类范围后仍无可引用公开价格才标 `unmatched`。
7. 生成交付物前先运行 `scripts/verify_evidence.py`，退出码非 0 不得继续；按它指出的条目补依据或修正数据后重跑。
8. 回写副本时，文件名加后缀 `_询价结果`，例如 `报价表_询价结果.xlsx`。

## 推荐执行顺序

```
extract_quote_items.py → detect_project_signals.py（写入 project_hints；命中信号先做 ≥3 组项目级查询并深挖附件整表回填）
→ 联网搜索（三轮：直查 → 公告链+附件深挖 → 补搜）→ 人工组织结果 JSON（带证据字段；匹配不到的给估算价并写全依据）
→ verify_evidence.py --items items.json（门禁，必须通过）→ apply_tax.py → normalize_price.py
→ build_html_preview.py + build_styled_xlsx.py
→ （可选）writeback_spec.py → 平台技能回写副本 → present_file
```

## 已知限制

- 核心脚本以标准库解析 .xlsx/.docx/.csv；`.xls` 需额外安装 `xlrd==1.2.0`（xlrd 2.x 已移除 .xls 支持）。能处理常见表格，但复杂样式、公式结果、宏、受保护工作表无法完整还原。
- 部分招标信息站点会返回 429 限流或 403；此时以搜索结果摘要为依据并标注「建议人工复核」（`evidence_level=摘要线索`），不要声称已核验原页面。
- 部分省级公共资源交易平台的附件需要登录或页面脚本渲染后才能下载；拿不到就记录附件名与原因，建议人工下载，不绕过。
- Word 跨页表格与合并单元格需要人工核对。
- 联网搜索结果受地区、时间、登录状态影响；必须标注查询日期与来源等级。
