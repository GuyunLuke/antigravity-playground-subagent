# playground-subagent

将 **Google AI Studio Playground** 作为 Google Antigravity 对话的「手动外部子代理」使用：由当前对话先做可行性评估与上下文清洗、弹窗请示后生成自包含 `.md` 任务包，用户手动复制或上传给 Playground，再把回复带回当前对话进行本地核验与落地。

> **触发策略**：本 Skill **仅按需触发**。只有当你明确说出「用 playground 当子代理」「交给 AI Studio」「导出给 playground 的 md」「回收 playground 回复」等指令时才会启用，不会干扰日常内置子代理的自动调度。

---

## 目录结构

```text
~/.gemini/config/skills/playground-subagent/
├── SKILL.md                         # Antigravity 技能主指令（工作流与边界约束）
├── README.md                        # 本说明文档（给人看的使用手册）
├── references/
│   └── handoff-template.md          # 首轮 (-r1.md) 与增量续传 (-r2.md) 任务包模板
└── scripts/
    └── pack_transcript.py           # 只读测算、三档清洗与占位符原地注入脚本（Python 3.8+ 标准库）
```

---

## 日常使用流程（4 步闭环）

### 1. 提出需求（按需触发）
在任意 Antigravity 对话中明确提出，例如：
- 「把这个架构评审任务用 playground 当子代理处理，帮我导出一份任务包」
- 「把当前对话清洗一下，导出给 AI Studio Playground」

### 2. 可行性评估与弹窗请示
在写入任何 `.md` 文件之前，Agent 会先评估任务并**弹窗请示**你：
- **能力边界判定**：结合 Playground **无本地文件系统、无终端执行、无 MCP/浏览器/数据库访问、无跨会话记忆** 的限制，给出三档判定：
  - **A. 完全适合**：纯推理、长文润色、静态代码/方案评审等，打包上下文即可独立完成。
  - **B. 部分适合（可拆分）**：由主对话先在本地收集文件与日志打包，Playground 产出方案或草稿后，回传主对话在本地修改并跑测试。
  - **C. 不适合**：强依赖多轮动态搜索大仓库、实时跑命令试错调试、操作本地服务/浏览器/数据库或核心数据高度涉密。
- **显式决定是否附带对话历史**：
  - **常规任务（默认）**：子代理只需最小必要上下文，无需带聊天流水。弹窗会显式让你选择「不附带对话历史（推荐，仅打包任务书 + 最小背景与相关文件）」还是「附带清洗后的对话记录」。如果你选附带，Agent 才会去测算转录体积并让你选清洗档位。
  - **你明确要求带上聊天记录时**：Agent 会直接先跑只读 `profile` 测算 `transcript_full.jsonl` 体积，并在同一次弹窗里让你一步选好执行方式和清洗档位。

### 3. 生成纯净 `.md` 并投喂 Playground
确认后，Agent 会在当前对话的临时目录生成文件（不污染任何 Git 仓库）：
- 默认路径：`<Artifact Directory Path>\scratch\playground-subagent\<YYYYMMDD-HHMM>-<short-slug>-r1.md`
- 文件内只包含写给 Playground 看的提示词、环境边界声明、内联代码片段与清洗后的历史记录，不含给人类看的杂项说明。
- **操作方式**：点击对话中给出的文件链接，**全选复制**或**直接将 `.md` 上传**到 AI Studio Playground；如需联网检索或高思考档位，可在 Playground 界面自行按需开启。

### 4. 回收回复、本地核验与多轮续传
拿到 Playground 的回复后，任选一种方式回传给当前对话：
- **方式 A**：直接在对话窗口粘贴 Playground 的回复（例如：「这是 playground 的回复，请核验并落地：…」）。
- **方式 B**：保存到本地 `reply.md`，把路径发给对话让 Agent 读取。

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

## `pack_transcript.py` 手动命令行参考

无需任何第三方依赖（Python 3.8+ 标准库即可运行）：

```powershell
# 1. 只读测算体积与三档清洗效果
python "$env:USERPROFILE\.gemini\config\skills\playground-subagent\scripts\pack_transcript.py" profile `
  --file "<path-to>\transcript_full.jsonl"

# 2. 导出清洗后的纯文本（不传 --out 则直接输出到标准输出）
python "$env:USERPROFILE\.gemini\config\skills\playground-subagent\scripts\pack_transcript.py" slim `
  --file "<path-to>\transcript_full.jsonl" `
  --mode standard `
  --last-steps 60 `
  --out "<output-dir>\cleaned.txt"

# 3. 将清洗结果原地注入任务包 .md 中的 <!-- PACK_TRANSCRIPT_HERE --> 占位符
python "$env:USERPROFILE\.gemini\config\skills\playground-subagent\scripts\pack_transcript.py" inject `
  --file "<path-to>\transcript_full.jsonl" `
  --mode standard `
  --target "<Artifact Directory Path>\scratch\playground-subagent\task-r1.md"
```

---

## 只读红线与隐私提醒

1. **原始会话数据绝对只读**：脚本与工作流严禁写入或修改 `.system_generated/`、`conversations/`、`conversation_summaries.db` 及源 `transcript_full.jsonl`。若目标路径落入 Antigravity 数据目录，脚本仅放行 `<base>/brain/<uuid>/scratch/`，其余位置一律拒绝写入。
2. **上传前复核隐私**：清洗后的对话与内联源码可能仍包含本机路径、内网地址、配置或业务信息；生成任务包后、投喂给云端 Playground 前请先快速复核一遍。
