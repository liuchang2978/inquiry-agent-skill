# 适配器契约

核心指令与脚本共用一套能力代号。适配器是供助手读取的 Markdown 说明，记录能力如何由平台的工具、技能或脚本实现。平台仍需在当前会话提供这些调用能力。具体选择顺序见 [SKILL.md](../SKILL.md#选择平台适配器)。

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

1. 平台标识及当前会话可确认的识别依据
2. 能力映射表（实际工具、必要参数、期望结果及不可用时的处理）
3. 文件读写注意事项（尤其是 Excel/Word）
4. 交付方式
5. 已知限制

## 新增适配步骤

1. 复制 `adapters/_template.md` 为 `adapters/<platform>.md`。
2. 填写能力映射，继续复用核心业务流程与脚本。缺失能力可引用[通用适配器](../adapters/generic.md)。
3. 若平台无法直接读写 Excel/Word，可在适配器中规定“核心脚本抽取 + 平台工具回写”的组合方式。
4. 若新平台的宿主标识与文件名不一致，在 `SKILL.md` 的平台选择规则中补充映射。
5. 用报价表验证该平台能自动选中适配器、搜索并打开原文、核对公告附件中的明细行，最后交付 HTML 和 Excel。另验证搜索不可用时会说明缺失环节并保留待询价状态。

## 当前适配器

- [`workbuddy`](../adapters/workbuddy.md) 用于 WorkBuddy。
- [`codex`](../adapters/codex.md) 用于 Codex。
- [`generic`](../adapters/generic.md) 用于未知平台或单个能力的备选路径。
- [`_template`](../adapters/_template.md) 用于编写新适配器。
