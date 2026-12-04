# 平台适配模板：<平台名>

> 复制本文件为 `adapters/<platform>.md` 后填写。复用现有业务流程和脚本。

## 平台识别方式

填写运行环境如何明确标识该平台，以及用户可以用什么名称选择本适配器。平台识别顺序见 [SKILL.md](../SKILL.md#选择平台适配器)。个别工具不可用时参考[通用适配器](generic.md)。

## 环境自举（检测 → 同意 → 安装 → 降级）

- Python 检测命令：待填写（如 `python3 --version`）。
- 本平台安装 Python 的命令：待填写（无包管理器则给出手动下载指引）。
- 安装可选依赖的命令：`python -m pip install --user openpyxl`、`python -m pip install --user "xlrd==1.2.0"`。
- 纪律：安装前必须说明并等待用户同意；安装失败时改用平台原生能力降级，不中止任务。

## 能力映射

| 能力代号 | 本平台实现 | 调用要点 |
|---|---|---|
| `web_search` | 待填写 | 需返回标题、URL、摘要 |
| `web_fetch` | 待填写 | 需返回正文与日期线索；抓取公告页时需列出附件名称与下载链接 |
| `fetch_attachment` | 待填写 | 下载公告附件（pdf/docx/xlsx/zip）；拿不到时如实记录，不绕过登录/验证码/反爬 |
| `parse_attachment` | 待填写 | 解析附件（PDF 表格、docx、xlsx、zip），定位到行并摘录原文 |
| `read_file` | 待填写 | 支持 Excel/Word/CSV/JSON |
| `write_file` | 待填写 | 支持 HTML/JSON 交付物与中间文件 |
| `write_office` | 待填写 | 在副本上补列或追加列 |
| `present_file` | 待填写 | 预览或下载交付物 |

## 文件读写约定

- Excel：说明如何读取表头、如何回写副本。
- Word：说明如何遍历表格、如何处理合并单元格。
- 若无平台原生能力，说明是否由核心脚本 + 中间格式（JSON）承接。

## 交付方式

最终交付物固定为 HTML 预览 + 带样式 Excel 两份文件，以什么形式交付给用户（文件路径、预览、链接等）。

## 已知限制

- 待填写。
