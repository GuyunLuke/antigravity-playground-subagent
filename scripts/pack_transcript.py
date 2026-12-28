#!/usr/bin/env python3
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Profile, slim, and inject Antigravity transcript_full.jsonl for AI Studio Playground.

Read-only with respect to Antigravity's own conversation stores; refuses to write
into .system_generated/, conversations/, conversation_summaries.db, or outside
<base>/brain/<uuid>/scratch/ when targeting an Antigravity data directory.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import unicodedata
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

HOME = Path(os.environ.get("USERPROFILE") or Path.home())
BASES = {
    "gui": Path(os.environ.get("AGY_GUI_DIR") or (HOME / ".gemini" / "antigravity")),
    "cli": Path(os.environ.get("AGY_CLI_DIR") or (HOME / ".gemini" / "antigravity-cli")),
}

CJK_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]")
DEFAULT_PLACEHOLDER = "<!-- PACK_TRANSCRIPT_HERE -->"


def disp_width(text: str) -> int:
    w = 0
    for ch in text:
        w += 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1
    return w


def truncate_disp(text: str, width: int) -> str:
    if disp_width(text) <= width:
        return text
    out, w = [], 0
    for ch in text:
        cw = 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1
        if w + cw > width - 1:
            break
        out.append(ch)
        w += cw
    return "".join(out) + "…"


def est_tokens(text: str) -> int:
    """Rough token estimate: CJK ~0.95 token/char, other ~0.30 token/char."""
    cjk = len(CJK_RE.findall(text))
    return int(cjk * 0.95 + (len(text) - cjk) * 0.30)


def load_jsonl(path: Path, last_steps: int | None = None) -> tuple[list[dict], dict]:
    records, bad, total_chars, cjk = [], 0, 0, 0
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            total_chars += len(line)
            cjk += len(CJK_RE.findall(line))
            s = line.strip()
            if not s:
                continue
            if not s.startswith("{"):
                bad += 1
                continue
            try:
                records.append(json.loads(s))
            except json.JSONDecodeError:
                bad += 1
    total_rows = len(records)
    if last_steps is not None and last_steps > 0 and len(records) > last_steps:
        records = records[-last_steps:]
    return records, {
        "total_chars": total_chars,
        "cjk": cjk,
        "bad": bad,
        "total_rows": total_rows,
        "kept_rows": len(records),
    }


def analyze_transcript(path: Path, last_steps: int | None = None) -> dict:
    records, base = load_jsonl(path, last_steps=last_steps)
    types: dict[str, dict] = {}
    tools: dict[str, dict] = {}
    thinking_chars = thinking_steps = 0
    tc_chars = tc_total = 0
    plans, task_results, sender_reports = [], [], []
    user_meta_ok = 0

    for o in records:
        typ = o.get("type") or "?"
        content = o.get("content") or ""
        t = types.setdefault(typ, {"rows": 0, "content_chars": 0})
        t["rows"] += 1
        t["content_chars"] += len(content)
        if typ == "USER_INPUT" and "<ADDITIONAL_METADATA>" in content:
            user_meta_ok += 1
        if o.get("thinking"):
            thinking_steps += 1
            thinking_chars += len(json.dumps(o["thinking"], ensure_ascii=False))
        for tc in o.get("tool_calls") or []:
            tc_total += 1
            tc_chars += len(json.dumps(tc, ensure_ascii=False))
            name = tc.get("name") or "?"
            args = tc.get("args") or {}
            d = tools.setdefault(name, {"calls": 0, "args_chars": 0})
            d["calls"] += 1
            d["args_chars"] += len(json.dumps(args, ensure_ascii=False))
            if name == "exit_plan_mode":
                plan = (args.get("plan") or "").strip()
                if plan:
                    plans.append((o.get("step_index"), plan))
        if typ == "SYSTEM_MESSAGE":
            if 'Task id "' in content:
                task_results.append((o.get("step_index"), len(content)))
            elif "sender=" in content:
                sender_reports.append((o.get("step_index"), len(content)))

    content_chars = sum(t["content_chars"] for t in types.values())
    if last_steps is not None and last_steps > 0 and base["total_rows"] > base["kept_rows"]:
        scope_chars = sum(len(json.dumps(o, ensure_ascii=False)) for o in records)
        scope_cjk = sum(len(CJK_RE.findall(json.dumps(o, ensure_ascii=False))) for o in records)
    else:
        scope_chars = base["total_chars"]
        scope_cjk = base["cjk"]

    return {
        "path": str(path),
        "bytes": path.stat().st_size,
        "lines": base["total_rows"] + base["bad"],
        "rows": base["total_rows"],
        "kept_rows": base["kept_rows"],
        "last_steps": last_steps,
        "bad_json": base["bad"],
        "total_chars": base["total_chars"],
        "cjk": base["cjk"],
        "scope_chars": scope_chars,
        "scope_cjk": scope_cjk,
        "types": types,
        "tools": tools,
        "tc_total": tc_total,
        "tc_chars": tc_chars,
        "thinking_steps": thinking_steps,
        "thinking_chars": thinking_chars,
        "plans": plans,
        "task_results": task_results,
        "sender_reports": sender_reports,
        "user_meta_ok": user_meta_ok,
        "content_chars": content_chars,
        "overhead_chars": max(0, scope_chars - content_chars - tc_chars - thinking_chars),
        "records": records,
    }


def _strip_user_text(content: str) -> str:
    return content.split("<ADDITIONAL_METADATA>")[0].strip()


def _answer_body(content: str) -> str:
    lines = content.splitlines()
    for i, ln in enumerate(lines):
        if re.match(r"^A\d+\s*[:：]", ln.strip()):
            return "\n".join(lines[i:]).strip()
    return content.strip()


def _task_result_body(content: str) -> str:
    m = re.search(r"finished with result:\s*", content)
    body = content[m.end():] if m else content
    body = re.sub(r"</SYSTEM_MESSAGE>\s*$", "", body.strip()).strip()
    if len(body) > 2000:
        body = body[:1400] + "\n...[truncated]...\n" + body[-400:]
    return body


def slim_records(records: list[dict], mode: str, max_subagent_chars: int = 12000) -> tuple[str, dict]:
    """Build a plain-text digest of a transcript."""
    final_plan = None
    if mode == "debug":
        for o in records:
            for tc in o.get("tool_calls") or []:
                if tc.get("name") == "exit_plan_mode":
                    plan = ((tc.get("args") or {}).get("plan") or "").strip()
                    if plan:
                        final_plan = (o.get("step_index"), plan)

    out: list[str] = []
    stats = {
        "user": 0,
        "answer": 0,
        "model": 0,
        "subagent": 0,
        "plan": 0,
        "task": 0,
        "truncated_subagent": 0,
    }
    expect_ask_answer = False
    for o in records:
        idx = o.get("step_index", "?")
        typ = o.get("type", "")
        content = o.get("content") or ""
        tcalls = o.get("tool_calls") or []

        if typ == "USER_INPUT":
            clean = _strip_user_text(content)
            if clean:
                out.append(f"\n=== [Step {idx}] USER ===\n{clean}\n")
                stats["user"] += 1
            expect_ask_answer = False
            continue

        if expect_ask_answer and typ == "GENERIC" and ("\nA1:" in content or content.strip().startswith("A1:")):
            out.append(f"\n=== [Step {idx}] USER_ANSWER ===\n{_answer_body(content)}\n")
            stats["answer"] += 1
            expect_ask_answer = False
            continue

        if typ == "PLANNER_RESPONSE":
            parts: list[str] = []
            if content.strip():
                parts.append(content.strip())
            for tc in tcalls:
                name = tc.get("name", "")
                args = tc.get("args") or {}
                if name == "ask_question":
                    qs = [q.get("question", "") for q in args.get("questions", [])]
                    parts.append("[ASK_QUESTION]\n" + "\n".join(f"- {q}" for q in qs))
                    expect_ask_answer = True
                elif mode != "dialog" and name in ("write_file", "edit_file"):
                    parts.append(f"[{name}: {args.get('Path', '')}]")
                elif mode != "dialog" and name == "invoke_subagent":
                    parts.append(f"[invoke_subagent: {args.get('Role', '')}]")
                elif mode == "debug" and name == "run_command":
                    summary = (args.get("toolSummary") or "").strip()
                    if not summary:
                        first = (args.get("CommandLine") or "").strip().splitlines()
                        summary = truncate_disp(first[0], 120) if first else ""
                    if summary:
                        parts.append(f"[run_command: {summary}]")
            if parts:
                out.append(f"\n--- [Step {idx}] MODEL ---\n" + "\n".join(parts) + "\n")
                stats["model"] += 1
            continue

        if typ == "SYSTEM_MESSAGE":
            if "Plan mode is off:" in content or "[plan review" in content:
                continue
            if 'Task id "' in content:
                if mode == "debug":
                    out.append(f"\n--- [Step {idx}] TASK_RESULT ---\n{_task_result_body(content)}\n")
                    stats["task"] += 1
                continue
            if "sender=" in content:
                if mode == "dialog":
                    continue
                if len(content) > max_subagent_chars:
                    stats["truncated_subagent"] += 1
                    body = content[:max_subagent_chars] + "\n...[truncated]"
                else:
                    body = content
                out.append(f"\n--- [Step {idx}] SUBAGENT ---\n{body}\n")
                stats["subagent"] += 1
            continue

    if final_plan:
        out.append(f"\n--- [Step {final_plan[0]}] PLAN (final) ---\n{final_plan[1]}\n")
        stats["plan"] = 1

    return "".join(out).strip() + "\n", stats


def _verdict(tokens: int, size_bytes: int) -> str:
    parts = []
    if tokens <= 60000 and size_bytes <= 7 * 1024 * 1024:
        parts.append("可直接发给 Playground，不必强制清洗（想降噪可选 dialog）")
    elif tokens <= 150000:
        parts.append("偏重但通常可发；建议视需求选 dialog / standard 降噪")
    elif tokens <= 1000000:
        parts.append("建议先清洗再发；原样会占用大量上下文并拖慢响应")
    else:
        parts.append("必须清洗：粗估已超出 1M 上下文窗口，原样大概率被拒或截断")
    if size_bytes > 7 * 1024 * 1024:
        parts.append("原文件超过 7 MiB，直接上传也可能超限")
    return "；".join(parts)


def _check_safe_output(out_path: Path, src_path: Path) -> str | None:
    """Block writes to Antigravity internal data dirs except brain/<uuid>/scratch/."""
    try:
        out_res = out_path.resolve()
    except OSError:
        out_res = out_path.absolute()
    try:
        src_res = src_path.resolve()
    except OSError:
        src_res = src_path.absolute()

    if out_res == src_res:
        return f"拒绝写入：输出路径与源转录相同，会破坏源文件: {out_path}"

    parts_lower = [p.lower() for p in out_res.parts]
    if ".system_generated" in parts_lower or "conversations" in parts_lower:
        return f"拒绝写入：禁止写入 Antigravity 只读内部目录 (.system_generated / conversations): {out_path}"
    if out_res.name.lower().startswith("conversation_summaries.db"):
        return f"拒绝写入：禁止写入 Antigravity 摘要库路径: {out_path}"

    for base in BASES.values():
        try:
            base_res = base.resolve()
        except OSError:
            base_res = base.absolute()
        if out_res == base_res:
            return f"拒绝写入：禁止直接写入 Antigravity 根目录: {out_path}"
        if base_res in out_res.parents:
            rel = out_res.relative_to(base_res).parts
            if not (len(rel) >= 4 and rel[0].lower() == "brain" and rel[2].lower() == "scratch"):
                return (
                    "拒绝写入：位于 Antigravity 数据目录内时，仅允许写入 "
                    f"brain/<uuid>/scratch/ 下: {out_path}"
                )
    return None


def print_profile(st: dict) -> None:
    raw_est = int(st["cjk"] * 0.95 + (st["total_chars"] - st["cjk"]) * 0.30)
    print(f"文件      : {st['path']}")
    print(
        f"原始大小  : {st['bytes']:,} 字节 ({st['bytes'] / 1024 / 1024:.2f} MiB)，"
        f"{st['lines']:,} 行（有效 {st['rows']:,}，坏行 {st['bad_json']}）"
    )
    if st["last_steps"]:
        print(f"统计范围  : 最近 {st['kept_rows']:,} / {st['rows']:,} 条有效记录 (--last-steps {st['last_steps']})")
    print(f"字符      : {st['total_chars']:,}（中文 {st['cjk']:,}）")
    print(f"粗估Token : 约 {raw_est:,}")
    print(f"判断      : {_verdict(raw_est, st['bytes'])}")
    print()
    print("== 结构分布（按 type）==")
    print(f"{'type':<18}{'行数':>6}{'content字符':>14}{'占比':>8}")
    ct = max(1, st["content_chars"])
    for typ, t in sorted(st["types"].items(), key=lambda kv: -kv[1]["content_chars"]):
        print(f"{typ:<18}{t['rows']:>6,}{t['content_chars']:>14,}{t['content_chars'] / ct * 100:>7.1f}%")
    print(
        f"正文合计 {st['content_chars']:,} 字符；tool_calls {st['tc_chars']:,} 字符（{st['tc_total']} 次）；"
        f"thinking {st['thinking_chars']:,} 字符（{st['thinking_steps']} 步）；"
        f"JSON 框架/元数据约 {st['overhead_chars']:,} 字符"
    )
    if st["tools"]:
        print("\n== 工具调用（前 10，按参数体积）==")
        for name, d in sorted(st["tools"].items(), key=lambda kv: -kv[1]["args_chars"])[:10]:
            print(f"  {name:<18}{d['calls']:>4} 次   参数约 {d['args_chars']:,} 字符")

    print("\n== 清洗方案预估（只读试算）==")
    print(f"{'档位':<10}{'输出字符':>10}{'粗估Token':>10}{'压缩率':>8}   保留内容")
    desc = {
        "dialog": "仅用户输入 + 提问回答 + 模型可见回复",
        "standard": "dialog + write/edit/ask/subagent 一行标记 + 子代理报告",
        "debug": "standard + run_command 一行摘要 + 最终计划 + 后台任务结果摘要",
    }
    denom = max(st["scope_chars"], 1)
    for mode in ("dialog", "standard", "debug"):
        txt, stats = slim_records(st["records"], mode)
        tok = est_tokens(txt)
        ratio = (1 - len(txt) / denom) * 100
        print(f"{mode:<10}{len(txt):>10,}{tok:>10,}{ratio:>7.1f}%   {desc[mode]}")
        print(
            f"{'':<10}块: USER={stats['user']} MODEL={stats['model']} ANSWER={stats['answer']} "
            f"SUBAGENT={stats['subagent']} PLAN={stats['plan']} TASK={stats['task']}"
        )

    print("\n== 清洗会丢弃的内容（请向用户说明并确认）==")
    print(f"  thinking: {st['thinking_chars']:,} 字符 / {st['thinking_steps']} 步（三档都丢）")
    print(
        f"  exit_plan_mode 计划: {len(st['plans'])} 份，共 {sum(len(p[1]) for p in st['plans']):,} 字符"
        "（dialog/standard 全丢，debug 只留最后一份）"
    )
    rc = st["tools"].get("run_command")
    if rc:
        print(
            f"  run_command: {rc['calls']} 次，参数共 {rc['args_chars']:,} 字符"
            "（dialog/standard 不显示，debug 仅一行摘要）"
        )
    if st["task_results"]:
        print(
            f"  后台任务结果(Task id): {len(st['task_results'])} 条，"
            f"共 {sum(x[1] for x in st['task_results']):,} 字符（仅 debug 保留首尾摘要）"
        )
    if st["sender_reports"]:
        trunc = sum(1 for _, n in st["sender_reports"] if n > 12000)
        print(
            f"  sender= 系统消息（子代理回报等）: {len(st['sender_reports'])} 条，"
            f"其中 {trunc} 条超 12000 字符只留开头（dialog 全丢）"
        )


def _format_size(nbytes: int) -> str:
    if nbytes < 1024:
        return f"{nbytes} B"
    if nbytes < 1024 * 1024:
        return f"{nbytes / 1024:.1f} KiB"
    return f"{nbytes / 1024 / 1024:.2f} MiB"


def cmd_profile(args) -> int:
    src = Path(args.file).expanduser()
    if not src.is_file():
        print(f"文件不存在: {src}", file=sys.stderr)
        return 1
    st = analyze_transcript(src, last_steps=args.last_steps)
    if args.json:
        out = {k: v for k, v in st.items() if k != "records"}
        print(json.dumps(out, ensure_ascii=False, indent=2, default=str))
        return 0
    print_profile(st)
    return 0


def cmd_slim(args) -> int:
    src = Path(args.file).expanduser()
    if not src.is_file():
        print(f"文件不存在: {src}", file=sys.stderr)
        return 1
    st = analyze_transcript(src, last_steps=args.last_steps)
    txt, stats = slim_records(st["records"], args.mode, max_subagent_chars=args.max_subagent_chars)

    if not args.out:
        sys.stdout.write(txt)
        return 0

    out = Path(args.out).expanduser()
    err = _check_safe_output(out, src)
    if err:
        print(err, file=sys.stderr)
        return 1
    if out.exists() and not args.force:
        print(f"输出文件已存在: {out}（确认覆盖请加 --force）", file=sys.stderr)
        return 1

    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(txt, encoding="utf-8", newline="\n")
    nbytes = out.stat().st_size
    print(f"档位      : {args.mode}")
    print(f"输出文件  : {out}")
    print(f"文件大小  : {nbytes:,} 字节 ({_format_size(nbytes)})，{len(txt):,} 字符")
    print(f"粗估Token : 约 {est_tokens(txt):,}")
    print(
        f"块统计    : USER={stats['user']} MODEL={stats['model']} ANSWER={stats['answer']} "
        f"SUBAGENT={stats['subagent']} PLAN={stats['plan']} TASK={stats['task']}"
    )
    return 0


def cmd_inject(args) -> int:
    src = Path(args.file).expanduser()
    if not src.is_file():
        print(f"源转录文件不存在: {src}", file=sys.stderr)
        return 1
    target = Path(args.target).expanduser()
    if not target.is_file():
        print(f"目标任务包不存在: {target}", file=sys.stderr)
        return 1
    err = _check_safe_output(target, src)
    if err:
        print(err, file=sys.stderr)
        return 1

    content = target.read_text(encoding="utf-8", errors="replace")
    if args.placeholder not in content:
        print(f"目标任务包中未找到占位符 {args.placeholder!r}: {target}", file=sys.stderr)
        return 1

    st = analyze_transcript(src, last_steps=args.last_steps)
    slim_txt, stats = slim_records(st["records"], args.mode, max_subagent_chars=args.max_subagent_chars)
    scope_note = (
        f"最近 {st['kept_rows']}/{st['rows']} 步"
        if args.last_steps and st["rows"] > st["kept_rows"]
        else f"全部 {st['rows']} 步"
    )
    replacement = (
        f"## 清洗后的对话记录（档位: `{args.mode}`，范围: {scope_note}）\n\n"
        f"{slim_txt.rstrip()}"
    )
    new_content = content.replace(args.placeholder, replacement, 1)
    target.write_text(new_content, encoding="utf-8", newline="\n")

    nbytes = target.stat().st_size
    print(f"已注入    : {target}")
    print(f"清洗档位  : {args.mode}（{scope_note}）")
    print(f"最终大小  : {nbytes:,} 字节 ({_format_size(nbytes)})，{len(new_content):,} 字符")
    print(f"粗估Token : 约 {est_tokens(new_content):,}")
    print(
        f"转录块统计: USER={stats['user']} MODEL={stats['model']} ANSWER={stats['answer']} "
        f"SUBAGENT={stats['subagent']} PLAN={stats['plan']} TASK={stats['task']}"
    )
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Profile, slim, and inject Antigravity transcripts.")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_prof = sub.add_parser("profile", help="profile transcript size and simulate cleaning modes")
    p_prof.add_argument("--file", required=True, help="path to transcript_full.jsonl")
    p_prof.add_argument("--last-steps", type=int, default=None, help="only inspect the last N records")
    p_prof.add_argument("--json", action="store_true", help="output JSON summary")

    p_slim = sub.add_parser("slim", help="write cleaned transcript digest to file or stdout")
    p_slim.add_argument("--file", required=True, help="path to transcript_full.jsonl")
    p_slim.add_argument("--mode", required=True, choices=["dialog", "standard", "debug"])
    p_slim.add_argument("--out", default=None, help="output file path (default: stdout)")
    p_slim.add_argument("--last-steps", type=int, default=None, help="only keep the last N records")
    p_slim.add_argument("--max-subagent-chars", type=int, default=12000)
    p_slim.add_argument("--force", action="store_true", help="overwrite existing output")

    p_inj = sub.add_parser("inject", help="inject cleaned transcript into a handoff .md placeholder")
    p_inj.add_argument("--file", required=True, help="path to transcript_full.jsonl")
    p_inj.add_argument("--mode", required=True, choices=["dialog", "standard", "debug"])
    p_inj.add_argument("--target", required=True, help="target handoff .md containing placeholder")
    p_inj.add_argument("--placeholder", default=DEFAULT_PLACEHOLDER)
    p_inj.add_argument("--last-steps", type=int, default=None, help="only keep the last N records")
    p_inj.add_argument("--max-subagent-chars", type=int, default=12000)

    args = ap.parse_args()
    if args.cmd == "profile":
        return cmd_profile(args)
    if args.cmd == "slim":
        return cmd_slim(args)
    if args.cmd == "inject":
        return cmd_inject(args)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
