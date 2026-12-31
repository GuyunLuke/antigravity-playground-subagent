---
name: antigravity-playground-subagent
description: >-
  仅按需触发：当用户明确要求将任务交给 Google AI Studio Playground 作为手动外部子代理、
  导出给 Playground 的自包含 .md 任务包、清洗打包 Antigravity 会话记录给 Playground，
  或回收并核验 Playground 回复时启用（例如「用 playground 当子代理」「交给 AI Studio」
  「导出给 playground 的 md」「回收 playground 回复」）。严禁在普通内置子代理任务中主动抢跑触发。
---

# Playground 手动子代理工作流

将 Google AI Studio Playground 作为当前对话的**手动外部子代理**：先评估任务可行性与上下文体积并弹窗请示，再生成纯净自包含的 `.md` 任务包交由用户投喂给 Playground，最后回收回复、核验落地或做增量续传。

---

## 零、核心原则与红线

1. **先评估、先弹窗、再落盘**：生成任何 `.md` 前，必须完成可行性评估，并调用 `ask_question` 弹窗请示用户（含是否附带前序对话记录的显式选择）；用户明确确认前禁止写入 `.md`。
2. **最小必要上下文为默认**：把 Playground 当作真正独立工作的外部子代理——默认只给**任务目标 + 极简背景约束 + 直接相关的文件/片段**，不主动读取或附带冗长的聊天历史；是否附带清洗后的对话记录，由用户在弹窗中显式决定。
3. **原始会话数据绝对只读**：`~/.gemini/antigravity` 与 `~/.gemini/antigravity-cli` 下的 `transcript_full.jsonl`、`.system_generated/`、`conversations/`、`conversation_summaries.db` 永远只读，严禁修改、覆盖、删除或往 `.system_generated/` 写入任何文件。任务包默认写入当前对话的 `<Artifact Directory Path>\scratch\playground\`（若用户指定自定义输出目录，则按用户指定目录输出）。
4. **`.md` 任务包纯净原则**：生成的 `.md` 只放可直接全选复制或拖拽上传给 Playground 的自包含提示词与上下文，不混入给人类看的提示语；操作建议、模型设置提醒、隐私提示和回传方式写在聊天回复里。
5. **外部回复先核验再落地**：回收的 Playground 回复视为外部草稿，须在本地核对其中引用的文件路径、符号、代码片段与假设是否属实，再向用户分开汇报「已验证事实」与「冲突 / 未验证 / 待确认项」。

---

## 一、阶段一：可行性评估与上下文盘点

### 1. Playground 能力边界
- **没有**：本地文件系统读取、终端命令执行、构建/测试运行、本地 MCP 工具、浏览器自动化、本地数据库/内网访问、跨会话记忆。
- **擅长**：超长上下文深度推理、架构与代码静态评审、长文创作与润色、多方案对比分析（用户可在 Playground 界面自行开关 Search / URL Grounding）。

### 2. 三档可行性判定
- **A. 完全适合**：纯文本/代码静态分析、方案设计、文档起草、长上下文总结等，把必要材料打包进 `.md` 即可独立完成。
- **B. 部分适合（可拆分）**：整体需要本地环境，但可由当前对话先在本地收集相关源码/日志打包给 Playground 做分析或起草，回收后再由当前对话在本地修改并跑命令验证。
- **C. 不适合**：强依赖多轮动态检索大型仓库、实时执行命令试错调试、操作本地服务/浏览器/数据库，或核心数据高度涉密不宜上传云端。

### 3. 两条准备路径（按用户是否主动要求带对话历史分流）
- **路径 1（常规子代理任务，用户未提带入聊天记录）**：
  - **不跑 `pack_transcript.py profile`**，仅盘点完成该子任务所需的最小背景、文件与代码片段。
- **路径 2（用户触发时已明确要求带上/清洗对话记录）**：
  - 先运行只读 `profile` 测算 `transcript_full.jsonl` 体积与三档清洗预估（详见「可选扩展：附带清洗后的会话记录」）。

### 4. 隐私自查
打包前检查拟写入的源码、配置、日志或对话转录中是否包含 API Key、Token、密码、内网地址或私密账号信息，在下一阶段向用户显式提示。

---

## 二、阶段二：汇报评估并弹窗请示（`ask_question`）

> **弹窗短路规则（禁止重复盘问）**：
> - 若用户已在请求中明确说明**「不需要对话记录 / 只做子代理」**，弹窗**只问问题 1（执行决策）**，严禁再重复问是否附带对话记录；
> - 若用户已明确要求**带上 / 清洗对话记录**，走下方「路径 2」一次弹窗选好执行方式与档位；
> - 仅当用户**未表态**时，才在「路径 1」弹窗中显式给出问题 2。

### 路径 1：常规子代理任务（默认）
1. 先在对话回复中简明汇报：**可行性判定（A / B / C）与理由**（明确 Playground 能做什么 vs 缺本地环境做不了什么）、拟打包的最小文件/材料清单，以及**隐私提示**。
2. 紧接着调用 `ask_question` 弹窗请示：
   - **问题 1（执行决策，必问）**：
     - A 档：`(Recommended) 生成 Playground 任务包 .md` / `改由当前对话直接完成` / `先调整任务范围或补充材料`
     - B 档：`(Recommended) 拆分执行：我先收集上下文并生成任务包，回收后由我本地落地验证` / `改为全部在本地直接完成` / `仅导出纯文本方案任务包（不涉及本地执行）`
     - C 档：`(Recommended) 取消导出，改由当前对话或内置子代理本地处理` / `仅拆出其中的纯思考/规划部分导出给 Playground` / `仍强行生成 .md（接受无本地环境限制）`
   - **问题 2（是否附带前序对话记录 — 仅在用户尚未表态时询问）**：
     - `(Recommended) 不附带对话历史：仅打包任务书 + 最小必要背景与相关文件`
     - `附带清洗后的对话记录：先测算体积，再由我选清洗档位（dialog / standard / debug）`
3. **后续分支**：
   - 用户明确不需要或选「不附带」→ 直接进入阶段三生成纯净 `.md`；
   - 用户选「附带」→ 运行只读 `profile` 汇报体积与各档丢弃项，再用一次简短的 `ask_question` 让用户选择 `dialog` / `standard` / `debug`（或退回不附带），确认后进入阶段三。

### 路径 2：用户已明确要求带入对话记录
1. 在对话回复中一并汇报：**可行性判定（A / B / C）**、**`profile` 体积/粗估 Token 及各档丢弃内容**，以及**隐私提示**。
2. 用一次 `ask_question` 弹窗同时确认「问题 1（执行决策）」与「问题 2（上下文打包档位：`不附带对话历史（仅最小背景摘要）` / `dialog` / `standard` / `debug`，把最适合当前任务的放第一位并标 `(Recommended)`）」。

---

## 可选扩展：附带清洗后的会话记录（仅在用户要求或选择附带时启用）

1. **只读体积测算**：

```powershell
python "$env:USERPROFILE\.gemini\config\skills\antigravity-playground-subagent\scripts\pack_transcript.py" profile --file "<Artifact Directory Path>\.system_generated\logs\transcript_full.jsonl"
```

2. **体积判断参考**：`≤6 万 Token 且 ≤7 MiB` 可直接保留或轻度降噪；`6 万～15 万` 偏重按需降噪；`15 万～100 万` 建议清洗；`>100 万` 或 `>7 MiB` 必须清洗（超长会话可加 `--last-steps N` 截取最近 N 步）。
3. **三档清洗说明**（均剥离元数据与 `thinking`）：
   - `dialog`：仅用户原话 + 问答回答 + 模型可见回复；
   - `standard`：`dialog` + `write_file`/`edit_file`/`invoke_subagent`/`ask_question` 一行标记 + `sender=` 子代理报告（单条限 12000 字符）；
   - `debug`：`standard` + `run_command` 一行摘要 + 最终 `exit_plan_mode` 计划 + 后台任务结果首尾摘要。
4. 汇报时必须写明各档**会丢弃的内容**（`thinking` 三档全丢、`exit_plan_mode` 计划、`run_command` 输出、后台任务结果、`sender=` 截断）。

---

## 三、阶段三：生成自包含 `.md` 任务包

用户确认后执行：

1. 读取模板 [handoff-template.md](./references/handoff-template.md)，按轮次选择首轮模板（`-r1.md`）或续轮模板（`-r2.md`）。
2. 默认输出路径（若用户未指定自定义目录）：
   - 任务包：`<Artifact Directory Path>\scratch\playground\<YYYYMMDD-HHMM>-<short-slug>-r1.md`（续轮 `-r2.md`、`-r3.md`，UTF-8 + LF）
   - **配套空回传文件（必建）**：同目录下同步创建一个空文件 `<YYYYMMDD-HHMM>-<short-slug>-r1-reply.md`（或 `-r2-reply.md`），方便用户直接打开粘贴 Playground 回复。
3. 将最小必要背景与精选本地文件内容（带精确文件路径与行号范围）写入骨架：
   - **未附带对话记录（默认）**：直接写完即为最终 `.md`，不插入转录占位符。
   - **用户选择了 `dialog` / `standard` / `debug` 清洗转录**：在 `# 打包上下文` 末尾留下一行 `<!-- PACK_TRANSCRIPT_HERE -->`，再运行 `inject` 原地注入（避免把数万字转录读进当前模型上下文），脚本会自动校验路径安全并打印最终体积与粗估 Token：

```powershell
python "$env:USERPROFILE\.gemini\config\skills\antigravity-playground-subagent\scripts\pack_transcript.py" inject --file "<Artifact Directory Path>\.system_generated\logs\transcript_full.jsonl" --mode <dialog|standard|debug> --target "<handoff.md>"
```

4. **交付前强制自检闸门（Output Gate）**：回复用户前必须逐项确认：
   - 任务包 `-rN.md` 已落盘、非空且纯净（不含给人类看的提示语；未附带转录时不含 `<!-- PACK_TRANSCRIPT_HERE -->`）；
   - 配套空回传文件 `-rN-reply.md` 已在同目录创建完毕；
   - 若为批量内联文件写了临时打包脚本（如 `scratch/build_*.py`），生成完成后已立即删除；
   - **精确 Token 测算（优先 MCP）**：生成最终 `-rN.md` 后，若当前环境已挂载 `gemini-token-counter` MCP，优先调用 `count_file_tokens`（传入 `-rN.md` 绝对路径，按目标模型或默认模型）获取官方精确 Token 数；若 MCP 不可用或调用失败，再回退为 `pack_transcript.py` 的粗估 Token 并注明为估算值。
5. 完成后在聊天回复中提供：
   - **两个可点击链接**：`[任务包.md](file:///...)` 与 `[空回传文件-reply.md](file:///...)`；
   - **所在文件夹路径**（方便用户直接复制粘贴到浏览器文件选择框地址栏上传）、最终文件大小与精确 Token（MCP 不可用时标注为粗估 Token）；
   - **简明使用提示**（全选复制或直接上传到 AI Studio Playground；按需开启联网或高思考档位；上传前复核隐私）；
   - **双通道回传指引**（直接点开上面的 `-reply.md` 粘贴保存后说「好了」，或直接把 Playground 回复粘贴进聊天框）。
   - 停止调用工具，等待用户带回结果。

---

## 四、阶段四：回收回复、本地核验与多轮续传

1. **接收回复**：用户直接粘贴在对话中时直接解析；若用户保存到本地 `reply.md` 并通知读取，使用 `read_file` 读取。
2. **本地核验**：
   - 将 Playground 输出视作外部子代理草稿，不盲信其中的代码、路径、API 名称或事实结论；
   - 对照本地工作区真实文件与工具输出逐项核验，明确向用户区分「已核验成立」「本地核验有冲突/不存在」「Playground 提出的待确认假设」。
3. **落地或续传**：
   - 经用户确认后，由当前对话在本地实施代码修改并运行验证命令；
   - 若需要多轮深入讨论，生成 `-r2.md`（仅打包增量上下文：上轮有效结论 + 本地核验结果 + 新问题），避免重复堆砌旧转录。
