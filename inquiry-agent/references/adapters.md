# 适配器契约

核心指令与脚本不依赖任何平台工具名。每个平台通过一个 `adapters/<platform>.md` 文件声明“能力 → 平台工具/技能”的映射。

## 必须定义的能力

| 能力代号 | 含义 | 最低要求 |
|---|---|---|
| `web_search` | 联网搜索公开信息 | 返回标题、URL、摘要 |
| `web_fetch` | 抓取网页正文 | 返回页面文本与日期线索；抓取公告页时能列出附件名称与下载链接 |
| `fetch_attachment`（建议） | 下载公告附件（pdf/docx/xlsx/zip） | 附件拿不到时如实记录，不绕过登录/验证码/反爬 |
| `parse_attachment`（建议） | 解析附件（PDF 表格、docx、xlsx、zip） | 能定位到行并摘录原文；读不准的数字不采用 |
| `read_file` | 读取本地文件 | 支持 Excel/Word/CSV/JSON |
| `write_file` | 写入本地文件 | 支持 HTML/JSON 交付物与中间文件 |
| `write_office` | 写入 Excel/Word | 支持在副本上补列或追加列 |
| `present_file` | 向用户展示交付物 | 可预览或下载 |

## 适配器文件格式

参照 `adapters/_template.md`，至少包含：

1. 平台识别方式（用户如何指定该平台）
2. 能力映射表
3. 文件读写注意事项（尤其是 Excel/Word）
4. 交付方式
5. 已知限制

## 新增适配步骤

1. 复制 `adapters/_template.md` 为 `adapters/<platform>.md`。
2. 填写能力映射，不修改 `SKILL.md` 与 `references/` 下的核心文档。
3. 若平台无法直接读写 Excel/Word，可在适配器中规定“核心脚本抽取 + 平台工具回写”的组合方式。
4. 在 SKILL.md 的平台列表中补充名称（可选）。
5. 用一个真实报价表跑通完整流程后再标记可用。

## 当前适配器

- `workbuddy`：默认，已实现。
- `_template`：模板，不参与运行。
