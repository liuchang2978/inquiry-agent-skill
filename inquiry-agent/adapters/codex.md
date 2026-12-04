# Codex 适配器

当前运行环境确认为 Codex，或用户明确选择 Codex 适配器时使用。桌面端、CLI 和 IDE 中，以本次会话实际暴露的工具为准。

## 能力映射

| 能力代号 | Codex 实现与调用要点 |
|---|---|
| `web_search` | 使用当前会话的网页搜索能力。例如网页工具提供 `search_query` 时，用它取得标题、URL 和摘要。仅有摘要时记录为线索。 |
| `web_fetch` | 使用网页工具的打开页面与链接能力。例如工具提供 `open` / `click` 时，用它们打开实际来源、读取正文，并检查公告页里的附件链接。无法读正文时按[通用适配器](generic.md)处理。 |
| `fetch_attachment` | 有工具能直接打开公开附件时先用它。需要本地解析时，从已核实的公开直链下载到任务工作区。终端有网络权限时可使用 `curl.exe`（Windows）或 `curl`（macOS/Linux）。网页检索和终端网络权限可能独立。 |
| `parse_attachment` | 有可用 PDF 能力时优先用它核对页码和原文行。下载到本地的文件按[通用适配器](generic.md)解析，含表格的 PDF 要检查列对齐。 |
| `read_file` | 用会话已提供的附件路径或工作区路径运行 `extract_quote_items.py`。复杂表格或文档可用当前会话已有的表格或文档能力复核。 |
| `write_file` | 用终端运行核心脚本，在可写的任务工作区生成 JSON、HTML 和 XLSX。 |
| `write_office` | 用户要求回写时，按 `writeback_spec.py` 生成的规格定位 Sheet、行与列，用当前可用的本地 Office 能力写入副本。 |
| `present_file` | 本地 Codex 会话用绝对路径 Markdown 链接交付 HTML 和 XLSX。远程会话使用客户端提供的文件交付能力。 |

## 环境自举

使用当前会话提供的终端和已可用的 Python。若平台提供文档处理运行时，优先检查该运行时能否直接执行核心脚本并导入所需依赖。检测、缺失处理和安装授权见[通用适配器](generic.md)。Python 命令按终端与操作系统选择。
