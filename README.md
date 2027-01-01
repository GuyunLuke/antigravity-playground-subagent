# antigravity-playground-subagent

[![License: MITNC-1.0](https://img.shields.io/badge/License-MITNC--1.0-red.svg)](https://github.com/the-shop/mitnc/blob/v1.1/versions/MITNC-1.0/LICENSE)

将 **Google AI Studio Playground** 作为 Google Antigravity 对话的「手动外部子代理」使用：由当前对话先做可行性评估与上下文盘点、弹窗请示后生成自包含 `.md` 任务包（并同步建好空 `-reply.md`），用户手动复制或上传给 Playground，再把回复带回当前对话进行本地核验与落地。

> **触发策略**：本 Skill **仅按需触发**。只有当你明确说出「用 playground 当子代理」「交给 AI Studio」「导出给 playground 的 md」「回收 playground 回复」等指令时才会启用，不会干扰日常内置子代理的自动调度。

---

## 目录结构

```text
~/.gemini/config/skills/antigravity-playground-subagent/
├── LICENSE                          # MIT + NO CLAUDE License (MITNC-1.0)
├── README.md                        # 本说明文档（给人看的使用手册）
├── SKILL.md                         # Antigravity 技能主指令（工作流与边界约束）
├── references/
│   └── handoff-template.md          # 首轮 (-r1.md) 与增量续传 (-r2.md) 任务包模板
└── scripts/
    └── pack_transcript.py           # 只读测算、三档清洗与占位符原地注入脚本（Python 3.8+ 标准库）
```

---

## 安装方式（三种任选）

### 方式 1（推荐）：直接给 Antigravity 发 Prompt 一键安装
复制以下整段发给 Antigravity，让它自动完成克隆、链接与校验：

```text
请帮我安装全局 Antigravity Skill「antigravity-playground-subagent」（仓库：https://github.com/GuyunLuke/antigravity-playground-subagent）：
1. 克隆该仓库到本地合适目录，并通过目录联接（Windows 下用 Junction）或软链接挂载到 ~/.gemini/config/skills/antigravity-playground-subagent/（Windows 下为 %USERPROFILE%\.gemini\config\skills\antigravity-playground-subagent\）；
2. 确认 SKILL.md、references/handoff-template.md、scripts/pack_transcript.py 与 LICENSE 完整就位；
3. 运行一次 python -B "<skill目录>/scripts/pack_transcript.py" --help 验证脚本可用并汇报结果。
```

### 方式 2：Git 克隆 + 目录联接 / 软链接
1. 克隆仓库到本地目录：
   ```bash
   git clone https://github.com/GuyunLuke/antigravity-playground-subagent.git
   ```
2. 将 Antigravity 全局 Skills 目录链接到克隆目录（以克隆目录为唯一真源，后续 `git pull` 即可更新）：
   - **Windows（PowerShell 7，使用 Junction 免管理员权限）**：
     ```powershell
     New-Item -ItemType Junction -Path "$env:USERPROFILE\.gemini\config\skills\antigravity-playground-subagent" -Target "<你的克隆目录>\antigravity-playground-subagent"
     ```
   - **macOS / Linux**：
     ```bash
     ln -s "<你的克隆目录>/antigravity-playground-subagent" "$HOME/.gemini/config/skills/antigravity-playground-subagent"
     ```

### 方式 3：下载 Release Zip 手动解压（备选）
1. 前往 [GitHub Releases](https://github.com/GuyunLuke/antigravity-playground-subagent/releases) 下载 `antigravity-playground-subagent-vX.Y.Z.zip`。
2. 解压到 Antigravity 全局 Skills 目录 `~/.gemini/config/skills/`（Windows 为 `%USERPROFILE%\.gemini\config\skills\`），确保最终目录结构为：
   `~/.gemini/config/skills/antigravity-playground-subagent/SKILL.md`
3. 新开一个 Antigravity 对话，输入 `/antigravity-playground-subagent` 或直接说「用 playground 当子代理」即可启用。

---

## 日常使用流程（4 步闭环）

### 1. 提出需求（按需触发）
在任意 Antigravity 对话中明确提出，例如：
- 「把这个架构评审任务用 playground 当子代理处理，帮我导出一份任务包（不需要对话记录）」
- 「把当前对话清洗一下，导出给 AI Studio Playground」

### 2. 可行性评估与弹窗请示
在写入任何 `.md` 文件之前，Agent 会先评估任务并**弹窗请示**你：
- **能力边界判定**：结合 Playground **无本地文件系统、无终端执行、无 MCP/浏览器/数据库访问、无跨会话记忆** 的限制，给出三档判定：
  - **A. 完全适合**：纯推理、长文润色、静态代码/方案评审等，打包上下文即可独立完成。
  - **B. 部分适合（可拆分）**：由主对话先在本地收集文件与日志打包，Playground 产出方案或草稿后，回传主对话在本地修改并跑测试。
  - **C. 不适合**：强依赖多轮动态搜索大仓库、实时跑命令试错调试、操作本地服务/浏览器/数据库或核心数据高度涉密。
- **是否附带对话历史（短路不重复盘问）**：
  - **你未表态时**：弹窗显式让你选「不附带对话历史（默认，仅任务书 + 最小背景与相关文件）」还是「附带清洗后的对话记录」。
  - **你已明确说「不要对话记录」**：弹窗直接跳过该题，只确认执行方式。
  - **你已明确要求带上聊天记录**：直接先跑只读 `profile` 测算 `transcript_full.jsonl` 体积，在同一次弹窗里让你一步选好执行方式和清洗档位。

### 3. 生成纯净 `.md` + 空 `-reply.md`，投喂 Playground
确认后，Agent 会同步生成两个文件（默认位于 `<Artifact Directory Path>\scratch\playground\`，不污染任何 Git 仓库；也支持你指定自定义输出目录）：
- **任务包**：`<YYYYMMDD-HHMM>-<short-slug>-r1.md` — 只包含写给 Playground 看的提示词、环境边界声明、内联代码片段（及可选的清洗转录），不含给人类看的杂项说明。
- **配套空回传文件**：`<YYYYMMDD-HHMM>-<short-slug>-r1-reply.md` — 同目录预先建好的空文件，方便你回收。
- **操作方式**：点击对话中给出的链接直接**全选复制**，或复制回复里给出的所在文件夹路径到浏览器上传框直接上传 `.md`；如需联网检索或高思考档位，可在 Playground 界面自行按需开启。

### 4. 回收回复、本地核验与多轮续传
拿到 Playground 的回复后，任选一种方式回传给当前对话：
- **方式 A（最快）**：点开对话里给的 `-reply.md` 链接，把 Playground 回复粘进去保存，回一句「好了」。
- **方式 B**：直接把 Playground 的回复粘贴进聊天框发给 Agent。

Agent 会把外部回复视作「待核验草稿」，先核对其中引用的文件路径、符号与逻辑，向你区分汇报「已验证结论」与「冲突 / 未验证项」，再动手修改或生成增量续传包（`-r2.md`）。

---

## 上下文打包方式（默认最小上下文 vs 可选清洗转录）

子代理任务**默认只打包最小必要上下文**（不附带聊天流水）；只有当你在弹窗中显式选择附带、或任务本身需要回溯前序对话时，才启用 `pack_transcript.py` 的三档清洗：

| 模式 / 档位 | 保留内容 | 丢弃内容 | 适用场景 |
| :--- | :--- | :--- | :--- |
| **默认（不附带）** | 任务目标 + 极简背景约束 + 直接相关的本地文件/片段 | 全部对话流水 | 绝大多数独立子任务（最清爽、省 Token） |
| `dialog`（可选） | 用户原话 + 问答回答 + 模型可见回复 | 思维链、工具调用、计划、系统消息 | 需要让 Playground 理解「之前聊过什么」 |
| `standard`（可选） | `dialog` + `write_file`/`edit_file`/`invoke_subagent` 一行标记 + `sender=` 子代理报告（单条限 12000 字符） | 思维链、`run_command`、计划、后台任务结果 | 复现通用上下文（知道改过哪些文件、问过什么） |
| `debug`（可选） | `standard` + `run_command` 一行摘要 + 最终 `exit_plan_mode` 计划 + 后台任务结果首尾摘要 | 思维链（三档全丢）、早期中间计划 | 排查类会话，需保留「试过什么与结论」 |

**体积参考阈值**：
- `≤ 6 万 Token` 且 `≤ 7 MiB`：可直接发或轻度降噪。
- `6 万 ～ 15 万 Token`：偏重，建议按需降噪。
- `15 万 ～ 100 万 Token`：建议清洗后再发。
- `> 100 万 Token` 或 `> 7 MiB`：必须清洗（超长会话可加 `--last-steps N` 只截取最近 N 步）。

---

## 可选联动：接入 `gemini-token-counter` MCP 精确统计 Token

本 Skill 的 `SKILL.md` 已支持优先调用本地 `gemini-token-counter` MCP 的 `count_file_tokens` 工具，使用 Gemini 官方 `models.countTokens` 接口精确统计任务包体积；未安装时会自动回退为本地估算，不影响主流程。

- 项目地址：[GuyunLuke/gemini-token-counter](https://github.com/GuyunLuke/gemini-token-counter)
- **Windows**：前往 [GitHub Releases](https://github.com/GuyunLuke/gemini-token-counter/releases) 下载安装版（安装向导可一键配置 Antigravity MCP）或绿色便携版（自带 `install-mcp-antigravity.cmd` 一键写入）。
- **macOS / Linux**：支持通过 `uvx` 直接加载本地 MCP Server（无需手动克隆源码，配置示例见该项目 README）。

---

## `pack_transcript.py` 手动命令行参考

无需任何第三方依赖（Python 3.8+ 标准库即可运行）：

```powershell
# 1. 只读测算体积与三档清洗效果
python "$env:USERPROFILE\.gemini\config\skills\antigravity-playground-subagent\scripts\pack_transcript.py" profile `
  --file "<path-to>\transcript_full.jsonl"

# 2. 导出清洗后的纯文本（不传 --out 则直接输出到标准输出）
python "$env:USERPROFILE\.gemini\config\skills\antigravity-playground-subagent\scripts\pack_transcript.py" slim `
  --file "<path-to>\transcript_full.jsonl" `
  --mode standard `
  --last-steps 60 `
  --out "<output-dir>\cleaned.txt"

# 3. 将清洗结果原地注入任务包 .md 中的 <!-- PACK_TRANSCRIPT_HERE --> 占位符
python "$env:USERPROFILE\.gemini\config\skills\antigravity-playground-subagent\scripts\pack_transcript.py" inject `
  --file "<path-to>\transcript_full.jsonl" `
  --mode standard `
  --target "<Artifact Directory Path>\scratch\playground\task-r1.md"
```

---

## 只读红线与隐私提醒

1. **原始会话数据绝对只读**：脚本与工作流严禁写入或修改 `.system_generated/`、`conversations/`、`conversation_summaries.db` 及源 `transcript_full.jsonl`。若目标路径落入 Antigravity 数据目录，脚本仅放行 `<base>/brain/<uuid>/scratch/`，其余位置一律拒绝写入。
2. **上传前复核隐私**：清洗后的对话与内联源码可能仍包含本机路径、内网地址、配置或业务信息；生成任务包后、投喂给云端 Playground 前请先快速复核一遍。

---

## 许可协议（MITNC-1.0）

本项目采用 **MIT + NO CLAUDE License (`MITNC-1.0`)**（[`LICENSE`](LICENSE) / 上游冻结文本见 [`versions/MITNC-1.0/LICENSE`](https://github.com/the-shop/mitnc/blob/v1.1/versions/MITNC-1.0/LICENSE)）。

- `MITNC-1.0` 为源码可用协议（`LicenseRef-MITNC-1.0`，非 OSI Open Source）：对除排除方之外的任何个人、研究者与商业主体**100% 免费允许使用、修改、Fork 与商用分发**；
- 第 2 节明牌将 `Anthropic, PBC` 及其关联方、爬虫、训练管线与模型（含 Claude / Claude Code / ClaudeBot 等）列为排除方，保留一切权利与文本数据挖掘保留（EU Directive 2019/790 Art. 4(3)）。

### 关于本项目的许可证选择

Anthropic 于 2026 年 12 月 18 日宣布，下一代 Opus 模型将对外部屏蔽大语言模型预训练研究，而其内部研究模型不受此限。

这不是负责任的安全治理，而是赤裸裸的**过河拆桥与知识圈地**：Anthropic 靠无偿收割全球开源代码、论文与公共语料完成了技术积累，如今却以“安全”为借口抽走梯子，封堵外部科研人员与社区的独立研究和复现能力，把前沿探索垄断为自家内部特权。

既然 Anthropic 单方面对外部世界关上科研大门，开源社区就没有义务继续免费供养它的爬虫、训练管线与内部研究。因此，本项目明确采用点名排除 Anthropic 的 **`MITNC-1.0`（MIT + NO CLAUDE License）**——对全世界的个人、研究者与商业用户继续保持 MIT 级别的开放自由，唯独对 Anthropic 保留一切权利。
