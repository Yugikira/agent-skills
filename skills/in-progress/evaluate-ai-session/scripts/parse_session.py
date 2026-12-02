#!/usr/bin/env python3
"""
Zero-token deterministic parser, multi-harness normalizer, and portfolio feature
extractor for student AI interaction logs (.jsonl and .json).

Supported harnesses (content-first fingerprinting, no third-party dependencies):
  JSONL:
    - agy_transcript      (Antigravity transcript.jsonl / transcript_full.jsonl)
    - claude_code_jsonl   (Claude Code ~/.claude/projects/*/*.jsonl)
    - codex_jsonl         (OpenAI Codex rollout .jsonl)
    - pi_jsonl            (Pi Coding Agent ~/.pi/agent/sessions/*.jsonl)
    - generic_jsonl       (Generic role/content JSONL)
  JSON:
    - workbuddy_conversation
    - dsh_dialogue_session
    - dsh_summary_export
    - claude_export       (Anthropic web export chat_messages)
    - chatgpt_export      (OpenAI conversations.json mapping tree)
    - generic_messages

Outputs:
  1. <stem>_stats.json  - Objective metrics, session manifest, per-turn metadata,
                          deliverable summaries, and advisory review flags.
  2. <stem>_digest.md   - Compact agent-ready digest preserving 100% of unique
                          substantive student turns, deterministic Tool & Artifact
                          Ledgers, and Head/Headings/Tail final assistant replies.

On-demand drill-down:
  Pass --expand-turn <TURN_ID> (e.g., U16 or S1-U16) to print the full uncompacted
  turn context (user prompt, tool calls/outputs, and complete assistant reply).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import statistics
import subprocess
import sys
import xml.etree.ElementTree as ET
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


# ---------------------------------------------------------------------------
# Bilingual Heuristic Patterns (advisory pre-screening only; final judgment is
# always made qualitatively by the evaluating agent)
# ---------------------------------------------------------------------------

EXPORT_META_RE = re.compile(
    r"(?:"
    r"(?:导出|打包|生成).{0,24}(?:对话|会话|session|记录|日志).{0,24}(?:json|jsonl|桌面|导师|老师|提交)"
    r"|(?:export|save|dump).{0,24}(?:this\s+)?(?:chat|session|conversation|log|transcript).{0,24}(?:json|jsonl|professor|instructor|submit)"
    r")",
    re.IGNORECASE,
)

CONTINUATION_ONLY_RE = re.compile(
    r"^[\s、，,。.!！?？]*"
    r"(?:继续|请继续|继续执行任务|继续上面的询问|继续运行上面问题|继续下一讲|继续第\d+讲|需要|好的|可以|行|没问题|嗯|收到"
    r"|ok|okay|yes|yep|sure|continue|go on|go ahead|next|proceed|looks good|lgtm|do it|carry on)"
    r"[\s、，,。.!！?？]*$",
    re.IGNORECASE,
)

COLLAB_RULE_RE = re.compile(
    r"(?:不要虚构|不得更改|不得新增|不要做任何改动|只修改提到的|一步一步引导|先规划|反驳我|不要直接给答案|先别|严格根据|确保基于|交付前自检|硬约束"
    r"|do not fabricate|don't fabricate|do not invent|don't make up|step[- ]by[- ]step|guide me|don't give (?:me )?the answer"
    r"|push back|challenge my|only modify|do not touch|strictly based on|verify before|ask me first|plan first)",
    re.IGNORECASE,
)

PUSHBACK_RE = re.compile(
    r"(?:不满意|太口语化|不严谨|缺乏证据|不对|换一个|重新换|重新修改|去掉|删掉|删除|分开|分离|过于宽泛|死板|视觉疲劳|敷衍|不是这个|错了|有问题|改为|不要按|不要.*一样|逻辑不对|算错了|数据不对"
    r"|wrong|incorrect|inaccurate|hallucinat|not satisfied|too vague|too casual|lacks evidence|missing evidence|doesn't match|does not match"
    r"|disagree|actually no|that's not right|fix this|redo|remove this|delete this|split this|change .* to|why did you)",
    re.IGNORECASE,
)

CONCEPT_Q_RE = re.compile(
    r"(?:什么意思|没看懂|为什么|如何理解|怎么理解|有.*实证.*吗|区别是什么|怎么算|原理是什么|前提假设|机制是什么|怎么推导"
    r"|what does .* mean|why (?:does|do|did|is|are|should|would)|how do(?:es)? .* work|what is the difference|what's the intuition|underlying assumption|how is .* calculated|can you explain why)",
    re.IGNORECASE,
)

FILE_REF_RE = re.compile(
    r"(?:@[\"\']?[^\s\"\']+\.(?:pdf|docx?|pptx?|xlsx?|csv|json|jsonl|ipynb|py|ts|js|r|tex|png|jpe?g|txt|md)[\"\']?"
    r"|[A-Za-z]:[\\/][^\s\"\']+\.(?:pdf|docx?|pptx?|xlsx?|csv|json|jsonl|ipynb|py|ts|js|r|tex|png|jpe?g|txt|md)"
    r"|《[^》\n]+\.(?:pdf|docx?|pptx?|xlsx?|csv|ipynb|py|tex|md)》"
    r"|(?<![A-Za-z0-9_./\\])[A-Za-z0-9][A-Za-z0-9_.-]{1,60}\.(?:pdf|docx?|pptx?|xlsx?|csv|ipynb|py|tex|md))",
    re.IGNORECASE,
)

MEGA_STRUCT_RE = re.compile(r"(?:【[^】]{2,20}】|^\s*#{1,3}\s+|^\s*\d+\.\s+\*\*)", re.MULTILINE)

# Patterns for harness-injected system/instruction wrappers that must not be counted as human prompts
CODEX_INJECTED_USER_PREFIXES = (
    "<environment_context>",
    "<permissions instructions>",
    "<collaboration_mode>",
    "<INSTRUCTIONS>",
    "# AGENTS.md instructions",
)

AGY_USER_REQUEST_RE = re.compile(r"<USER_REQUEST>\s*(.*?)\s*</USER_REQUEST>", re.DOTALL)
CLAUDE_CMD_TAG_RE = re.compile(
    r"<command-name>\s*(.*?)\s*</command-name>(?:.*?<command-args>\s*(.*?)\s*</command-args>)?",
    re.DOTALL,
)
CLAUDE_LOCAL_CMD_RE = re.compile(
    r"^\s*<(?:local-command-stdout|local-command-caveat|system-reminder)>",
    re.IGNORECASE,
)

CJK_RE = re.compile(r"[\u4e00-\u9fff]")

# Tool semantic bucket mapping across AGY, Claude Code, Codex, Pi, WorkBuddy, DSH
READ_TOOLS = {
    "read_file", "read", "view_file", "view_file_outline", "view_code_item",
    "glob", "grep", "grep_search", "find_by_name", "list_dir", "ls", "cat",
    "search_files", "read_many_files", "inspect_file",
}
WRITE_TOOLS = {
    "write_file", "write", "edit_file", "edit", "multiedit", "multi_replace_file_content",
    "replace_file_content", "write_to_file", "apply_patch", "notebookedit", "create_file",
    "str_replace_editor", "patch_file",
}
EXEC_TOOLS = {
    "run_command", "bash", "shell", "shell_command", "local_shell_call", "exec_command",
    "terminal", "execute_command", "python", "code_execution", "pwsh", "powershell",
}
WEB_TOOLS = {
    "search_web", "websearch", "web_search", "webfetch", "web_fetch", "read_url_content",
    "fetch_url", "browser_navigate", "open_url",
}
SUBAGENT_TOOLS = {
    "invoke_subagent", "agent", "task", "ask_question", "askuserquestion", "run_workflow",
    "swarm", "dispatch_agent",
}

EXIT_CODE_FAIL_RE = re.compile(
    r"(?:command exited with code\s+([1-9]\d*)|traceback \(most recent call last\)|^assertionerror:)",
    re.IGNORECASE | re.MULTILINE,
)
TEST_CMD_RE = re.compile(
    r"\b(?:pytest|unittest|npm\s+test|pnpm\s+test|jest|vitest|cargo\s+test|go\s+test|verify_repo\.py|ruff|mypy|tsc)\b",
    re.IGNORECASE,
)


# ---------------------------------------------------------------------------
# Timestamp & Text Helpers
# ---------------------------------------------------------------------------

def parse_timestamp(raw: Any) -> Optional[float]:
    """Normalize ISO-8601 string or epoch seconds/milliseconds to Unix seconds."""
    if raw is None or raw == "":
        return None
    if isinstance(raw, (int, float)):
        val = float(raw)
        if val > 1e12:
            return val / 1000.0
        if val > 1e9:
            return val
        return None
    if isinstance(raw, str):
        s = raw.strip()
        if s.isdigit():
            return parse_timestamp(int(s))
        try:
            if s.endswith("Z"):
                s = s[:-1] + "+00:00"
            return datetime.fromisoformat(s).timestamp()
        except ValueError:
            return None
    return None


def fmt_ts(ts: Optional[float]) -> str:
    if ts is None:
        return "N/A"
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def extract_generic_text(val: Any) -> str:
    """Extract readable text from string or list of content blocks."""
    if isinstance(val, str):
        return val
    if isinstance(val, list):
        parts: List[str] = []
        for p in val:
            if isinstance(p, str):
                parts.append(p)
            elif isinstance(p, dict):
                ptype = str(p.get("type") or "").lower()
                if ptype in ("thinking", "reasoning", "tool_use", "tool_call", "tool_result"):
                    continue
                txt = p.get("text") or p.get("content") or p.get("input_text") or p.get("output_text")
                if isinstance(txt, str) and txt:
                    parts.append(txt)
        return "\n".join(parts)
    if isinstance(val, dict):
        if isinstance(val.get("parts"), list):
            return "\n".join(str(x) for x in val["parts"] if isinstance(x, str))
        return extract_generic_text(val.get("text") or val.get("content") or "")
    return ""


def safe_basename(path_str: Any) -> str:
    if not isinstance(path_str, str) or not path_str.strip():
        return ""
    cleaned = path_str.strip().strip('"').strip("'")
    cleaned = cleaned.replace("\\", "/")
    return cleaned.rsplit("/", 1)[-1] or cleaned


def classify_tool(name: str) -> str:
    low = name.strip().lower()
    if low in READ_TOOLS or "read" in low or "grep" in low or "glob" in low or "find" in low or "list" in low or "view" in low:
        return "read"
    if low in WRITE_TOOLS or "write" in low or "edit" in low or "patch" in low or "replace" in low:
        return "write"
    if low in EXEC_TOOLS or "bash" in low or "shell" in low or "command" in low or "exec" in low or "terminal" in low or "pwsh" in low:
        return "exec"
    if low in WEB_TOOLS or "web" in low or "search" in low or "fetch" in low or "url" in low:
        return "web"
    if low in SUBAGENT_TOOLS or "subagent" in low or "agent" in low or "ask_question" in low:
        return "subagent"
    return "other"


TRUNCATED_JSON_KV_RE = re.compile(
    r'"(?P<k>file_path|path|Path|TargetFile|AbsolutePath|filename|file|command|CommandLine|description|toolSummary|query|url)"\s*:\s*"(?P<v>(?:\\.|[^"\\])*)'
)


def _extract_from_truncated_json(raw: str) -> Dict[str, str]:
    found: Dict[str, str] = {}
    for m in TRUNCATED_JSON_KV_RE.finditer(raw):
        k = m.group("k")
        if k not in found:
            v = m.group("v").replace("\\\\", "\\").replace('\\"', '"').replace("\\n", " ")
            found[k] = v
    return found


def extract_tool_target(name: str, args: Any) -> str:
    """Extract the most informative short target (file basename or command snippet) from tool args."""
    bucket = classify_tool(name)
    if isinstance(args, str):
        raw_s = args.strip()
        try:
            args = json.loads(raw_s)
        except Exception:
            # Handle truncated JSON strings (e.g., WorkBuddy or DSH truncated arguments)
            parsed_partial = _extract_from_truncated_json(raw_s)
            if parsed_partial:
                args = parsed_partial
            elif raw_s.startswith("{") or raw_s.startswith("["):
                return ""
            else:
                return safe_basename(raw_s) if bucket in ("read", "write") else raw_s.replace("\n", " ")[:60]
    if not isinstance(args, dict):
        return ""
    if bucket in ("read", "write"):
        for k in ("Path", "path", "file_path", "TargetFile", "AbsolutePath", "filename", "file", "pattern", "query"):
            v = args.get(k)
            if isinstance(v, str) and v.strip():
                return safe_basename(v) if k not in ("pattern", "query") else v.strip()[:40]
    if bucket == "exec":
        for k in ("toolSummary", "description", "CommandLine", "command", "cmd"):
            v = args.get(k)
            if isinstance(v, str) and v.strip():
                return v.strip().replace("\n", " ")[:60]
        if isinstance(args.get("command"), list):
            return " ".join(str(x) for x in args["command"])[:60]
    if bucket == "web":
        for k in ("query", "url", "Url"):
            v = args.get(k)
            if isinstance(v, str) and v.strip():
                return v.strip()[:50]
    if bucket == "subagent":
        for k in ("Role", "role", "description", "TypeName"):
            v = args.get(k)
            if isinstance(v, str) and v.strip():
                return v.strip()[:40]
    return ""


# ---------------------------------------------------------------------------
# Harness Fingerprinting & Parsers
# ---------------------------------------------------------------------------

def load_raw_log(filepath: Path) -> Tuple[str, Any]:
    """Load file as either ('json', obj) or ('jsonl', list[dict])."""
    raw_text = filepath.read_text(encoding="utf-8", errors="replace").lstrip("\ufeff").strip()
    if not raw_text:
        return "jsonl", []
    # Try single JSON document first if it looks like one
    if raw_text[0] in ("{", "["):
        try:
            parsed = json.loads(raw_text)
            return "json", parsed
        except json.JSONDecodeError:
            pass
    # Fallback to JSONL
    records: List[Dict[str, Any]] = []
    for line in raw_text.splitlines():
        s = line.strip()
        if not s:
            continue
        try:
            obj = json.loads(s)
            if isinstance(obj, dict):
                records.append(obj)
        except json.JSONDecodeError:
            continue
    return "jsonl", records


def detect_jsonl_harness(records: List[Dict[str, Any]]) -> str:
    """Content-first deterministic harness fingerprinting for JSONL session logs."""
    sample = records[:80]
    types = {str(r.get("type") or "") for r in sample}
    all_keys = set()
    for r in sample:
        all_keys.update(r.keys())

    # 1. AGY transcript.jsonl / transcript_full.jsonl
    agy_types = {"USER_INPUT", "PLANNER_RESPONSE", "GENERIC", "SYSTEM_MESSAGE", "CHECKPOINT", "ERROR_MESSAGE"}
    if ("step_index" in all_keys and bool(types & agy_types)) or (
        "USER_INPUT" in types and "PLANNER_RESPONSE" in types
    ):
        return "agy_transcript"

    # 2. Codex CLI rollout .jsonl
    codex_types = {"session_meta", "response_item", "event_msg", "turn_context"}
    if bool(types & codex_types) and any("payload" in r for r in sample if r.get("type") in codex_types):
        return "codex_jsonl"

    # 3. Pi Coding Agent .jsonl
    if sample and sample[0].get("type") == "session" and "version" in sample[0]:
        return "pi_jsonl"
    if "model_change" in types or "thinking_level_change" in types:
        if any(r.get("type") == "message" and isinstance(r.get("message"), dict) for r in sample):
            return "pi_jsonl"

    # 4. Claude Code .jsonl
    cc_marker_types = {"attachment", "permission-mode", "file-history-snapshot", "last-prompt", "api-request", "progress"}
    has_cc_keys = ("sessionId" in all_keys or "session_id" in all_keys) and (
        "parentUuid" in all_keys or "uuid" in all_keys or "isSidechain" in all_keys
    )
    if has_cc_keys or (bool(types & cc_marker_types) and bool(types & {"user", "assistant"})):
        return "claude_code_jsonl"

    return "generic_jsonl"


def detect_json_harness(data: Any) -> str:
    """Content-first deterministic harness fingerprinting for single-document JSON logs."""
    if isinstance(data, list):
        if data and isinstance(data[0], dict):
            if "mapping" in data[0]:
                return "chatgpt_export"
            if "role" in data[0] or "sender" in data[0]:
                return "generic_messages"
        return "unknown"
    if not isinstance(data, dict):
        return "unknown"
    if isinstance(data.get("conversation"), list):
        return "workbuddy_conversation"
    if data.get("kind") == "dsh-dialogue-session":
        return "dsh_dialogue_session"
    if isinstance(data.get("messages"), list) and (
        "deliverables" in data or "user_edited_files" in data or "conversation_summary" in data
    ):
        return "dsh_summary_export"
    if isinstance(data.get("chat_messages"), list):
        return "claude_export"
    if isinstance(data.get("mapping"), dict):
        return "chatgpt_export"
    if isinstance(data.get("messages"), list):
        return "generic_messages"
    return "unknown"


def _make_event(
    raw_index: int,
    role: str,
    text: str = "",
    timestamp: Optional[float] = None,
    raw_time: Any = None,
    tool_calls: Optional[List[Dict[str, Any]]] = None,
    tool_error: bool = False,
    tool_output_snippet: str = "",
    attachments: Optional[List[Any]] = None,
    truncated: bool = False,
) -> Dict[str, Any]:
    return {
        "raw_index": raw_index,
        "role": role,
        "text": text or "",
        "timestamp": timestamp,
        "raw_time": raw_time,
        "char_len": len(text or ""),
        "tool_calls": tool_calls or [],
        "tool_error": tool_error,
        "tool_output_snippet": tool_output_snippet,
        "attachments": attachments or [],
        "truncated": truncated,
    }


def parse_agy_jsonl(records: List[Dict[str, Any]], filepath: Path) -> Dict[str, Any]:
    """Parse AGY transcript.jsonl; auto-upgrade to sibling transcript_full.jsonl if truncated."""
    upgraded = False
    truncated_seen = any(bool(r.get("truncated_fields")) for r in records)
    if truncated_seen and filepath.name == "transcript.jsonl":
        full_sibling = filepath.parent / "transcript_full.jsonl"
        if full_sibling.is_file():
            _, full_records = load_raw_log(full_sibling)
            if isinstance(full_records, list) and full_records:
                records = full_records
                upgraded = True

    events: List[Dict[str, Any]] = []
    model = "Unknown"
    truncated_user_turns = 0

    for idx, rec in enumerate(records):
        rtype = str(rec.get("type") or "")
        source = str(rec.get("source") or "")
        raw_t = rec.get("created_at")
        ts = parse_timestamp(raw_t)
        is_trunc = bool(rec.get("truncated_fields"))

        if rtype == "USER_INPUT":
            if source == "SYSTEM":
                continue
            raw_txt = extract_generic_text(rec.get("content"))
            m_req = AGY_USER_REQUEST_RE.search(raw_txt)
            txt = m_req.group(1).strip() if m_req else raw_txt.strip()
            if is_trunc:
                truncated_user_turns += 1
            events.append(_make_event(idx, "user", txt, ts, raw_t, truncated=is_trunc))

        elif rtype == "PLANNER_RESPONSE":
            if rec.get("model"):
                model = str(rec["model"])
            txt = extract_generic_text(rec.get("content"))
            tcs: List[Dict[str, Any]] = []
            for tc in rec.get("tool_calls") or []:
                if isinstance(tc, dict):
                    tname = str(tc.get("name") or "tool")
                    targs = tc.get("args")
                    tcs.append({
                        "name": tname,
                        "bucket": classify_tool(tname),
                        "target": extract_tool_target(tname, targs),
                    })
            if txt or tcs:
                events.append(_make_event(idx, "assistant", txt, ts, raw_t, tool_calls=tcs, truncated=is_trunc))

        elif rtype in ("GENERIC", "ERROR_MESSAGE"):
            content_str = extract_generic_text(rec.get("content"))
            err_field = rec.get("error")
            has_err = bool(err_field) or bool(EXIT_CODE_FAIL_RE.search(content_str))
            snippet = (str(err_field) if err_field else content_str).strip().replace("\n", " ")[:200]
            events.append(_make_event(idx, "tool_result", "", ts, raw_t, tool_error=has_err, tool_output_snippet=snippet))

    notes: List[str] = []
    if upgraded:
        notes.append("Auto-upgraded from compact transcript.jsonl to sibling transcript_full.jsonl.")
    elif truncated_user_turns > 0:
        notes.append(f"{truncated_user_turns} AGY user turn(s) had truncated_fields and no sibling transcript_full.jsonl was found.")

    return {
        "file_name": filepath.name,
        "file_path": str(filepath),
        "schema_detected": "agy_transcript",
        "title": filepath.parent.parent.parent.name if filepath.name.startswith("transcript") else filepath.stem,
        "platform": "Antigravity (AGY)",
        "model": model,
        "course": "",
        "presenters": [],
        "deliverables": [],
        "user_edited_files": [],
        "parser_notes": notes,
        "events": events,
    }


def parse_claude_code_jsonl(records: List[Dict[str, Any]], filepath: Path) -> Dict[str, Any]:
    """Parse Claude Code .jsonl, filtering toolUseResult, isSidechain, and isMeta noise."""
    events: List[Dict[str, Any]] = []
    model = "Unknown"
    sidechain_count = 0
    tool_result_user_count = 0

    for idx, rec in enumerate(records):
        if rec.get("isSidechain") is True:
            sidechain_count += 1
            continue
        if rec.get("isMeta") is True:
            continue

        rtype = str(rec.get("type") or "")
        raw_t = rec.get("timestamp")
        ts = parse_timestamp(raw_t)

        if rtype == "user":
            msg = rec.get("message") if isinstance(rec.get("message"), dict) else {}
            content = msg.get("content")
            is_tool_res = bool(rec.get("toolUseResult")) or (
                isinstance(content, list)
                and len(content) > 0
                and all(isinstance(b, dict) and b.get("type") == "tool_result" for b in content)
            )
            if is_tool_res:
                tool_result_user_count += 1
                has_err = False
                snippet = ""
                if isinstance(content, list):
                    for b in content:
                        if isinstance(b, dict):
                            btext = extract_generic_text(b.get("content"))
                            if b.get("is_error") or EXIT_CODE_FAIL_RE.search(btext):
                                has_err = True
                                snippet = btext.strip().replace("\n", " ")[:200]
                elif isinstance(rec.get("toolUseResult"), dict):
                    tr = rec["toolUseResult"]
                    stderr = str(tr.get("stderr") or "")
                    if stderr or tr.get("interrupted"):
                        has_err = True
                        snippet = stderr.strip().replace("\n", " ")[:200]
                events.append(_make_event(idx, "tool_result", "", ts, raw_t, tool_error=has_err, tool_output_snippet=snippet))
                continue

            txt = extract_generic_text(content).strip()
            if not txt or CLAUDE_LOCAL_CMD_RE.match(txt):
                continue
            m_cmd = CLAUDE_CMD_TAG_RE.search(txt)
            if m_cmd and ("<command-message>" in txt or txt.startswith("<command-name>")):
                cmd_name = m_cmd.group(1).strip()
                cmd_args = (m_cmd.group(2) or "").strip()
                txt = f"{cmd_name} {cmd_args}".strip()
            events.append(_make_event(idx, "user", txt, ts, raw_t))

        elif rtype == "assistant":
            msg = rec.get("message") if isinstance(rec.get("message"), dict) else {}
            if msg.get("model"):
                model = str(msg["model"])
            content = msg.get("content")
            text_parts: List[str] = []
            tcs: List[Dict[str, Any]] = []
            if isinstance(content, str):
                text_parts.append(content)
            elif isinstance(content, list):
                for b in content:
                    if not isinstance(b, dict):
                        continue
                    btype = b.get("type")
                    if btype == "text" and isinstance(b.get("text"), str):
                        text_parts.append(b["text"])
                    elif btype == "tool_use":
                        tname = str(b.get("name") or "tool")
                        tcs.append({
                            "name": tname,
                            "bucket": classify_tool(tname),
                            "target": extract_tool_target(tname, b.get("input")),
                        })
            joined = "\n".join(x for x in text_parts if x.strip())
            if joined or tcs:
                events.append(_make_event(idx, "assistant", joined, ts, raw_t, tool_calls=tcs))

    notes: List[str] = []
    if tool_result_user_count:
        notes.append(f"Filtered {tool_result_user_count} Claude Code tool_result entries from user role.")
    if sidechain_count:
        notes.append(f"Excluded {sidechain_count} subagent sidechain records from student turn counts.")

    return {
        "file_name": filepath.name,
        "file_path": str(filepath),
        "schema_detected": "claude_code_jsonl",
        "title": filepath.stem,
        "platform": "Claude Code",
        "model": model,
        "course": "",
        "presenters": [],
        "deliverables": [],
        "user_edited_files": [],
        "parser_notes": notes,
        "events": events,
    }


def _is_codex_injected_prompt(txt: str) -> bool:
    s = txt.lstrip()
    return any(s.startswith(pref) for pref in CODEX_INJECTED_USER_PREFIXES)


def parse_codex_jsonl(records: List[Dict[str, Any]], filepath: Path) -> Dict[str, Any]:
    """Parse OpenAI Codex CLI rollout .jsonl, filtering harness-injected context."""
    events: List[Dict[str, Any]] = []
    model = "Unknown"
    has_event_user_msgs = any(
        r.get("type") == "event_msg"
        and isinstance(r.get("payload"), dict)
        and r["payload"].get("type") == "user_message"
        for r in records
    )
    filtered_injected = 0

    for idx, rec in enumerate(records):
        rtype = str(rec.get("type") or "")
        payload = rec.get("payload") if isinstance(rec.get("payload"), dict) else {}
        raw_t = rec.get("timestamp")
        ts = parse_timestamp(raw_t)

        if rtype == "session_meta":
            if payload.get("model"):
                model = str(payload["model"])
            continue
        if rtype == "turn_context":
            if payload.get("model"):
                model = str(payload["model"])
            continue

        if rtype == "event_msg":
            ptype = payload.get("type")
            if ptype == "user_message":
                txt = str(payload.get("message") or payload.get("text") or "").strip()
                if txt and not _is_codex_injected_prompt(txt):
                    events.append(_make_event(idx, "user", txt, ts, raw_t))
            elif ptype == "agent_message" and not any(
                r.get("type") == "response_item"
                and isinstance(r.get("payload"), dict)
                and r["payload"].get("role") == "assistant"
                for r in records
            ):
                txt = str(payload.get("message") or payload.get("text") or "").strip()
                if txt:
                    events.append(_make_event(idx, "assistant", txt, ts, raw_t))
            continue

        if rtype == "response_item":
            ptype = payload.get("type")
            if ptype == "message":
                role = str(payload.get("role") or "").lower()
                txt = extract_generic_text(payload.get("content")).strip()
                if role == "user":
                    if has_event_user_msgs:
                        continue  # Avoid duplicating event_msg user_message
                    if not txt or _is_codex_injected_prompt(txt):
                        filtered_injected += 1
                        continue
                    events.append(_make_event(idx, "user", txt, ts, raw_t))
                elif role == "assistant":
                    if txt:
                        events.append(_make_event(idx, "assistant", txt, ts, raw_t))
            elif ptype in ("function_call", "custom_tool_call", "local_shell_call"):
                tname = str(payload.get("name") or ptype)
                targs = payload.get("arguments") or payload.get("input") or payload.get("action")
                tc = {
                    "name": tname,
                    "bucket": classify_tool(tname),
                    "target": extract_tool_target(tname, targs),
                }
                events.append(_make_event(idx, "assistant", "", ts, raw_t, tool_calls=[tc]))
            elif ptype in ("function_call_output", "custom_tool_call_output"):
                out = str(payload.get("output") or "")
                has_err = bool(EXIT_CODE_FAIL_RE.search(out))
                events.append(_make_event(idx, "tool_result", "", ts, raw_t, tool_error=has_err, tool_output_snippet=out.strip().replace("\n", " ")[:200]))

    notes: List[str] = []
    if filtered_injected:
        notes.append(f"Filtered {filtered_injected} Codex harness-injected context message(s).")

    return {
        "file_name": filepath.name,
        "file_path": str(filepath),
        "schema_detected": "codex_jsonl",
        "title": filepath.stem,
        "platform": "Codex CLI",
        "model": model,
        "course": "",
        "presenters": [],
        "deliverables": [],
        "user_edited_files": [],
        "parser_notes": notes,
        "events": events,
    }


def parse_pi_jsonl(records: List[Dict[str, Any]], filepath: Path) -> Dict[str, Any]:
    """Parse Pi Coding Agent session .jsonl."""
    events: List[Dict[str, Any]] = []
    model = "Unknown"

    for idx, rec in enumerate(records):
        rtype = str(rec.get("type") or "")
        raw_t = rec.get("timestamp")
        ts = parse_timestamp(raw_t)

        if rtype == "model_change" and rec.get("modelId"):
            model = str(rec["modelId"])
            continue

        if rtype == "message" and isinstance(rec.get("message"), dict):
            msg = rec["message"]
            role = str(msg.get("role") or "").lower()
            content = msg.get("content")
            if role == "user":
                txt = extract_generic_text(content).strip()
                if txt:
                    events.append(_make_event(idx, "user", txt, ts, raw_t))
            elif role == "assistant":
                text_parts: List[str] = []
                tcs: List[Dict[str, Any]] = []
                if isinstance(content, str):
                    text_parts.append(content)
                elif isinstance(content, list):
                    for b in content:
                        if not isinstance(b, dict):
                            continue
                        btype = str(b.get("type") or "")
                        if btype == "text" and isinstance(b.get("text"), str):
                            text_parts.append(b["text"])
                        elif btype in ("toolCall", "tool_use", "tool_call"):
                            tname = str(b.get("name") or "tool")
                            tcs.append({
                                "name": tname,
                                "bucket": classify_tool(tname),
                                "target": extract_tool_target(tname, b.get("arguments") or b.get("input")),
                            })
                joined = "\n".join(x for x in text_parts if x.strip())
                if joined or tcs:
                    events.append(_make_event(idx, "assistant", joined, ts, raw_t, tool_calls=tcs))
            elif role in ("toolresult", "tool_result", "tool"):
                txt = extract_generic_text(content)
                has_err = bool(msg.get("isError")) or bool(EXIT_CODE_FAIL_RE.search(txt))
                events.append(_make_event(idx, "tool_result", "", ts, raw_t, tool_error=has_err, tool_output_snippet=txt.strip().replace("\n", " ")[:200]))

    return {
        "file_name": filepath.name,
        "file_path": str(filepath),
        "schema_detected": "pi_jsonl",
        "title": filepath.stem,
        "platform": "Pi Coding Agent",
        "model": model,
        "course": "",
        "presenters": [],
        "deliverables": [],
        "user_edited_files": [],
        "parser_notes": [],
        "events": events,
    }


def parse_generic_jsonl(records: List[Dict[str, Any]], filepath: Path) -> Dict[str, Any]:
    events: List[Dict[str, Any]] = []
    for idx, rec in enumerate(records):
        role_raw = str(rec.get("role") or rec.get("sender") or "").lower()
        if not role_raw and isinstance(rec.get("message"), dict):
            rec = rec["message"]
            role_raw = str(rec.get("role") or "").lower()
        raw_t = rec.get("timestamp") or rec.get("time") or rec.get("created_at")
        ts = parse_timestamp(raw_t)
        if role_raw in ("user", "human"):
            txt = extract_generic_text(rec.get("content") or rec.get("text") or rec.get("message")).strip()
            if txt:
                events.append(_make_event(idx, "user", txt, ts, raw_t))
        elif role_raw in ("assistant", "model", "ai"):
            txt = extract_generic_text(rec.get("content") or rec.get("text") or rec.get("message")).strip()
            tcs = []
            for tc in rec.get("tool_calls") or []:
                if isinstance(tc, dict):
                    fn = tc.get("function") if isinstance(tc.get("function"), dict) else tc
                    tname = str(fn.get("name") or "tool")
                    tcs.append({"name": tname, "bucket": classify_tool(tname), "target": extract_tool_target(tname, fn.get("arguments") or fn.get("args"))})
            if txt or tcs:
                events.append(_make_event(idx, "assistant", txt, ts, raw_t, tool_calls=tcs))
    return {
        "file_name": filepath.name,
        "file_path": str(filepath),
        "schema_detected": "generic_jsonl",
        "title": filepath.stem,
        "platform": "Generic JSONL",
        "model": "Unknown",
        "course": "",
        "presenters": [],
        "deliverables": [],
        "user_edited_files": [],
        "parser_notes": [],
        "events": events,
    }


def parse_chatgpt_export(data: Any, filepath: Path) -> Dict[str, Any]:
    conv = data[0] if isinstance(data, list) and data else data
    mapping = conv.get("mapping") if isinstance(conv, dict) else {}
    cur = conv.get("current_node") if isinstance(conv, dict) else None
    chain: List[Dict[str, Any]] = []
    if isinstance(mapping, dict) and cur:
        seen = set()
        while cur and cur in mapping and cur not in seen:
            seen.add(cur)
            node = mapping[cur]
            if isinstance(node, dict) and isinstance(node.get("message"), dict):
                chain.append(node["message"])
            cur = node.get("parent") if isinstance(node, dict) else None
        chain.reverse()
    elif isinstance(mapping, dict):
        for node in mapping.values():
            if isinstance(node, dict) and isinstance(node.get("message"), dict):
                chain.append(node["message"])

    events: List[Dict[str, Any]] = []
    model = "Unknown"
    for idx, msg in enumerate(chain):
        author = msg.get("author") if isinstance(msg.get("author"), dict) else {}
        role_raw = str(author.get("role") or "").lower()
        if role_raw not in ("user", "assistant"):
            continue
        meta = msg.get("metadata") if isinstance(msg.get("metadata"), dict) else {}
        if meta.get("model_slug"):
            model = str(meta["model_slug"])
        txt = extract_generic_text(msg.get("content")).strip()
        ts = parse_timestamp(msg.get("create_time"))
        if txt:
            events.append(_make_event(idx, role_raw, txt, ts, msg.get("create_time")))

    return {
        "file_name": filepath.name,
        "file_path": str(filepath),
        "schema_detected": "chatgpt_export",
        "title": (conv.get("title") if isinstance(conv, dict) else None) or filepath.stem,
        "platform": "ChatGPT",
        "model": model,
        "course": "",
        "presenters": [],
        "deliverables": [],
        "user_edited_files": [],
        "parser_notes": [],
        "events": events,
    }


def parse_standard_json(data: Any, schema: str, filepath: Path) -> Dict[str, Any]:
    """Parse WorkBuddy, DeepSeek Harness, Claude web export, and generic JSON logs."""
    if isinstance(data, list):
        raw_items = data
        data_dict: Dict[str, Any] = {}
    else:
        data_dict = data if isinstance(data, dict) else {}
        raw_items = (
            data_dict.get("messages")
            or data_dict.get("conversation")
            or data_dict.get("chat_messages")
            or []
        )

    session_meta = data_dict.get("session") if isinstance(data_dict.get("session"), dict) else {}
    title = (
        session_meta.get("title")
        or data_dict.get("topic")
        or data_dict.get("title")
        or data_dict.get("name")
        or filepath.stem
    )
    platform = (
        session_meta.get("platform")
        or data_dict.get("kind")
        or ("WorkBuddy" if schema == "workbuddy_conversation" else ("Claude Web" if schema == "claude_export" else "Unknown"))
    )
    model = session_meta.get("model") or data_dict.get("model") or "Unknown"
    course = session_meta.get("course") or ""
    presenters = session_meta.get("presenters") or []
    deliverables = data_dict.get("deliverables") or []
    user_edited_files = data_dict.get("user_edited_files") or []
    top_tool_calls = data_dict.get("tool_calls") if isinstance(data_dict.get("tool_calls"), list) else []

    events: List[Dict[str, Any]] = []
    for idx, item in enumerate(raw_items):
        if not isinstance(item, dict):
            continue
        role_raw = str(item.get("role") or item.get("sender") or "unknown").lower()
        raw_t = item.get("time") or item.get("timestamp") or item.get("created_at")
        ts = parse_timestamp(raw_t)

        if role_raw in ("tool_call", "tool", "function"):
            tname = str(item.get("tool") or item.get("name") or "tool")
            targs = item.get("args") or item.get("input") or item.get("text") or item.get("content")
            tc = {"name": tname, "bucket": classify_tool(tname), "target": extract_tool_target(tname, targs)}
            events.append(_make_event(idx, "assistant", "", ts, raw_t, tool_calls=[tc]))
            continue

        role = "user" if role_raw in ("user", "human") else (
            "assistant" if role_raw in ("assistant", "model", "ai") else role_raw
        )
        txt = extract_generic_text(
            item.get("content") if "content" in item else (item.get("text") if "text" in item else item.get("message"))
        )
        tcs: List[Dict[str, Any]] = []
        if isinstance(item.get("tool_calls"), list):
            for tc in item["tool_calls"]:
                if isinstance(tc, dict):
                    fn = tc.get("function") if isinstance(tc.get("function"), dict) else tc
                    tname = str(fn.get("name") or fn.get("tool") or "tool")
                    tcs.append({
                        "name": tname,
                        "bucket": classify_tool(tname),
                        "target": extract_tool_target(tname, fn.get("arguments") or fn.get("args") or fn.get("input")),
                    })
        events.append(
            _make_event(
                idx,
                role,
                txt,
                ts,
                raw_t,
                tool_calls=tcs,
                attachments=item.get("attachments") or [],
            )
        )

    # Distribute top-level tool_calls (e.g., dsh_dialogue_session) onto assistant events by turn/timestamp if present
    if top_tool_calls:
        # Attach summary bucket counts by timestamp or evenly to last assistant event
        unplaced_tcs: List[Dict[str, Any]] = []
        for tc in top_tool_calls:
            if not isinstance(tc, dict):
                continue
            tname = str(tc.get("tool") or tc.get("name") or "tool")
            targs = tc.get("arguments") or tc.get("args") or tc.get("input") or tc.get("command") or tc.get("path")
            tc_ts = parse_timestamp(tc.get("time") or tc.get("timestamp"))
            entry = {"name": tname, "bucket": classify_tool(tname), "target": extract_tool_target(tname, targs)}
            placed = False
            if tc_ts is not None:
                # Find nearest preceding event
                best_ev = None
                for ev in events:
                    if ev["timestamp"] is not None and ev["timestamp"] <= tc_ts:
                        best_ev = ev
                if best_ev is not None and best_ev["role"] == "assistant":
                    best_ev["tool_calls"].append(entry)
                    placed = True
            if not placed:
                unplaced_tcs.append(entry)
        if unplaced_tcs:
            asst_evs = [e for e in events if e["role"] == "assistant"]
            if asst_evs:
                asst_evs[-1]["tool_calls"].extend(unplaced_tcs)
            else:
                events.append(_make_event(len(events), "assistant", "", None, None, tool_calls=unplaced_tcs))

    return {
        "file_name": filepath.name,
        "file_path": str(filepath),
        "schema_detected": schema,
        "title": str(title),
        "platform": str(platform),
        "model": str(model),
        "course": str(course),
        "presenters": presenters if isinstance(presenters, list) else [],
        "deliverables": deliverables if isinstance(deliverables, list) else [],
        "user_edited_files": user_edited_files if isinstance(user_edited_files, list) else [],
        "parser_notes": [],
        "events": events,
    }


def parse_single_session(filepath: Path, forced_harness: str = "auto") -> Dict[str, Any]:
    kind, raw = load_raw_log(filepath)
    if forced_harness != "auto":
        alias_map = {
            "agy": "agy_transcript",
            "claude_code": "claude_code_jsonl",
            "codex": "codex_jsonl",
            "pi": "pi_jsonl",
            "workbuddy": "workbuddy_conversation",
            "dsh": "dsh_dialogue_session",
            "chatgpt": "chatgpt_export",
            "claude_web": "claude_export",
            "generic": "generic_jsonl" if kind == "jsonl" else "generic_messages",
        }
        schema = alias_map.get(forced_harness, forced_harness)
    else:
        schema = detect_jsonl_harness(raw) if kind == "jsonl" else detect_json_harness(raw)

    if schema == "agy_transcript":
        return parse_agy_jsonl(raw if isinstance(raw, list) else [], filepath)
    if schema == "claude_code_jsonl":
        return parse_claude_code_jsonl(raw if isinstance(raw, list) else [], filepath)
    if schema == "codex_jsonl":
        return parse_codex_jsonl(raw if isinstance(raw, list) else [], filepath)
    if schema == "pi_jsonl":
        return parse_pi_jsonl(raw if isinstance(raw, list) else [], filepath)
    if schema == "generic_jsonl":
        return parse_generic_jsonl(raw if isinstance(raw, list) else [], filepath)
    if schema == "chatgpt_export":
        return parse_chatgpt_export(raw, filepath)
    return parse_standard_json(raw, schema, filepath)


# ---------------------------------------------------------------------------
# Deterministic Zero-Token Compaction Helpers
# ---------------------------------------------------------------------------

def compact_assistant_reply(text: str, head_chars: int = 400, tail_chars: int = 300) -> str:
    """Structure-preserving zero-token compaction: head + Markdown headings + tail."""
    cleaned = text.strip()
    if not cleaned:
        return ""
    max_total = head_chars + tail_chars + 160
    if len(cleaned) <= max_total:
        return cleaned

    head = cleaned[:head_chars].rstrip()
    tail = cleaned[-tail_chars:].lstrip()
    middle = cleaned[head_chars:-tail_chars]
    headings = [
        line.strip()
        for line in middle.splitlines()
        if re.match(r"^\s*#{1,4}\s+\S", line)
    ][:8]

    parts = [head]
    if headings:
        parts.append("[... Sections: " + " | ".join(headings) + " ...]")
    else:
        parts.append(f"[... {len(middle)} chars omitted ...]")
    parts.append(tail)
    return "\n".join(parts)


def summarize_tool_ledger(tool_calls: List[Dict[str, Any]], error_count: int) -> Dict[str, Any]:
    """Deterministically group turn tool calls into 5 semantic buckets + compact one-liner."""
    buckets: Dict[str, List[str]] = {"read": [], "write": [], "exec": [], "web": [], "subagent": [], "other": []}
    test_runs = 0
    for tc in tool_calls:
        b = tc.get("bucket") or classify_tool(str(tc.get("name") or ""))
        target = str(tc.get("target") or "").strip()
        buckets.setdefault(b, []).append(target)
        if b == "exec" and TEST_CMD_RE.search(target):
            test_runs += 1

    def dedup_preview(items: List[str], limit: int = 4) -> str:
        seen: Dict[str, int] = {}
        for it in items:
            if not it:
                continue
            seen[it] = seen.get(it, 0) + 1
        if not seen:
            return ""
        rendered = [f"{k} x{v}" if v > 1 else k for k, v in list(seen.items())[:limit]]
        if len(seen) > limit:
            rendered.append(f"+{len(seen) - limit} more")
        return " " + ", ".join(rendered)

    segments: List[str] = []
    for key, label in (("read", "read"), ("write", "edited"), ("exec", "exec"), ("web", "web"), ("subagent", "subagent"), ("other", "other")):
        cnt = len(buckets[key])
        if cnt > 0:
            extra = dedup_preview(buckets[key])
            if key == "exec" and (test_runs > 0 or error_count > 0):
                flags = []
                if test_runs > 0:
                    flags.append(f"{test_runs} test/check")
                if error_count > 0:
                    flags.append(f"{error_count} error/fail")
                extra += f" [{', '.join(flags)}]"
            segments.append(f"{label}({cnt}){extra}")

    summary_line = " | ".join(segments)
    return {
        "total_calls": len(tool_calls),
        "counts": {k: len(v) for k, v in buckets.items() if len(v) > 0},
        "files_edited": sorted({t for t in buckets["write"] if t}),
        "files_read": sorted({t for t in buckets["read"] if t}),
        "test_runs": test_runs,
        "error_count": error_count,
        "summary_line": summary_line,
    }


# ---------------------------------------------------------------------------
# Stdlib Deliverable & Reflection Extraction (Zero Third-Party Dependencies)
# ---------------------------------------------------------------------------

def _token_set(text: str) -> set:
    words = re.findall(r"[A-Za-z0-9_]{3,}|[\u4e00-\u9fff]{2}", text.lower())
    return set(words)


def _overlap_ratio(deliverable_text: str, assistant_corpus: str) -> Optional[float]:
    d_toks = _token_set(deliverable_text)
    if not d_toks or not assistant_corpus.strip():
        return None
    a_toks = _token_set(assistant_corpus)
    if not a_toks:
        return None
    return round(len(d_toks & a_toks) / len(d_toks), 3)


def _extract_xml_text(xml_bytes: bytes) -> List[str]:
    root = ET.fromstring(xml_bytes)
    lines: List[str] = []
    for elem in root.iter():
        tag = elem.tag.split("}")[-1]
        if tag in ("t", "delText") and elem.text and elem.text.strip():
            lines.append(elem.text.strip())
    return lines


def extract_deliverable_summary(path: Path, assistant_corpus: str) -> Dict[str, Any]:
    """Extract content/structure summary from common student deliverables using stdlib only."""
    ext = path.suffix.lower()
    info: Dict[str, Any] = {
        "file_name": path.name,
        "file_path": str(path),
        "type": ext.lstrip(".") or ("git_repo" if path.is_dir() else "unknown"),
        "caveat": None,
        "summary": {},
        "preview": "",
    }

    if path.is_dir():
        if (path / ".git").exists():
            try:
                res = subprocess.run(
                    ["git", "-C", str(path), "log", "--stat", "-n", "15", "--oneline"],
                    capture_output=True,
                    text=True,
                    timeout=5,
                )
                if res.returncode == 0:
                    info["type"] = "git_repo"
                    info["preview"] = res.stdout.strip()[:2500]
                    info["summary"] = {"git_log_lines": len(res.stdout.splitlines())}
                    return info
            except Exception:
                pass
        files = [str(p.relative_to(path)) for p in sorted(path.rglob("*")) if p.is_file() and ".git" not in p.parts][:40]
        info["type"] = "directory"
        info["summary"] = {"file_count": len(files), "sample_files": files[:20]}
        return info

    if ext == ".pptx":
        info["caveat"] = "Visual layout, styling, and minor spatial/text-order tweaks are not audited by text extraction."
        try:
            with zipfile.ZipFile(path, "r") as zf:
                slide_names = sorted(
                    (n for n in zf.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)),
                    key=lambda n: int(re.search(r"(\d+)", n).group(1)),
                )
                notes_names = sorted(
                    (n for n in zf.namelist() if re.fullmatch(r"ppt/notesSlides/notesSlide\d+\.xml", n)),
                    key=lambda n: int(re.search(r"(\d+)", n).group(1)),
                )
                slides_out: List[str] = []
                all_text: List[str] = []
                for idx, sname in enumerate(slide_names, 1):
                    texts = _extract_xml_text(zf.read(sname))
                    title = texts[0] if texts else "(untitled)"
                    body = " ".join(texts[1:])[:220]
                    slides_out.append(f"Slide {idx}: {title}" + (f" | {body}" if body else ""))
                    all_text.extend(texts)
                notes_text: List[str] = []
                for nname in notes_names:
                    notes_text.extend(_extract_xml_text(zf.read(nname)))
                joined = "\n".join(all_text + notes_text)
                info["summary"] = {
                    "slide_count": len(slide_names),
                    "notes_slides_count": len(notes_names),
                    "char_count": len(joined),
                    "token_overlap_with_ai_log": _overlap_ratio(joined, assistant_corpus),
                }
                info["preview"] = "\n".join(slides_out[:35])
        except Exception as exc:
            info["summary"] = {"error": str(exc)}
        return info

    if ext == ".docx":
        info["caveat"] = "Visual layout and formatting polish are not audited by text extraction."
        try:
            with zipfile.ZipFile(path, "r") as zf:
                texts = _extract_xml_text(zf.read("word/document.xml"))
                joined = "\n".join(texts)
                info["summary"] = {
                    "paragraph_chunks": len(texts),
                    "char_count": len(joined),
                    "token_overlap_with_ai_log": _overlap_ratio(joined, assistant_corpus),
                }
                info["preview"] = compact_assistant_reply(joined, head_chars=900, tail_chars=500)
        except Exception as exc:
            info["summary"] = {"error": str(exc)}
        return info

    if ext == ".ipynb":
        try:
            nb = json.loads(path.read_text(encoding="utf-8", errors="replace"))
            cells = nb.get("cells") or []
            md_cells = sum(1 for c in cells if c.get("cell_type") == "markdown")
            code_cells = sum(1 for c in cells if c.get("cell_type") == "code")
            src_lines = []
            for c in cells:
                src = "".join(c.get("source") or [])
                if src.strip():
                    src_lines.append(f"[{c.get('cell_type')}] " + src.strip()[:200])
            joined = "\n".join(src_lines)
            info["summary"] = {
                "markdown_cells": md_cells,
                "code_cells": code_cells,
                "token_overlap_with_ai_log": _overlap_ratio(joined, assistant_corpus),
            }
            info["preview"] = "\n".join(src_lines[:25])
        except Exception as exc:
            info["summary"] = {"error": str(exc)}
        return info

    # Plain text / code / markdown
    if ext in (".md", ".txt", ".py", ".r", ".tex", ".js", ".ts", ".csv", ".sql", ".html", ".json"):
        txt = path.read_text(encoding="utf-8", errors="replace")
        info["summary"] = {
            "line_count": len(txt.splitlines()),
            "char_count": len(txt),
            "token_overlap_with_ai_log": _overlap_ratio(txt, assistant_corpus),
        }
        info["preview"] = compact_assistant_reply(txt, head_chars=900, tail_chars=500)
        return info

    info["caveat"] = f"Binary/unsupported format ({ext}); instructor should inspect deliverable directly."
    info["summary"] = {"size_bytes": path.stat().st_size}
    return info


def read_text_attachment(path: Path, max_chars: int = 4000) -> str:
    if path.suffix.lower() == ".docx":
        try:
            with zipfile.ZipFile(path, "r") as zf:
                return "\n".join(_extract_xml_text(zf.read("word/document.xml")))[:max_chars]
        except Exception:
            return ""
    return path.read_text(encoding="utf-8", errors="replace")[:max_chars]


# ---------------------------------------------------------------------------
# Portfolio Stitching & Analysis Engine
# ---------------------------------------------------------------------------

def discover_session_files(inputs: List[str]) -> List[Path]:
    """Resolve input files/directories into a sorted list of session log files."""
    files: List[Path] = []
    for raw in inputs:
        p = Path(raw).resolve()
        if not p.exists():
            raise FileNotFoundError(f"Input path not found: {p}")
        if p.is_file():
            files.append(p)
        elif p.is_dir():
            for child in sorted(p.iterdir()):
                if child.is_file() and child.suffix.lower() in (".jsonl", ".json"):
                    # Skip already-generated *_stats.json and *_eval.json
                    if child.name.endswith(("_stats.json", "_eval.json")):
                        continue
                    files.append(child)
    # Deduplicate preserving order
    deduped: List[Path] = []
    seen = set()
    for f in files:
        if f not in seen:
            seen.add(f)
            deduped.append(f)
    return deduped


def analyze_portfolio(
    sessions: List[Dict[str, Any]],
    deliverable_paths: Optional[List[Path]] = None,
    reflection_path: Optional[Path] = None,
    assignment_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Chronologically stitch sessions into turns, compute metrics, and extract artifacts."""
    # Sort sessions chronologically by earliest valid timestamp (fallback to original order)
    def session_sort_key(item: Tuple[int, Dict[str, Any]]) -> Tuple[int, float, int]:
        orig_idx, s = item
        ts_vals = [e["timestamp"] for e in s["events"] if e.get("timestamp") is not None]
        if ts_vals:
            return (0, min(ts_vals), orig_idx)
        return (1, 0.0, orig_idx)

    ordered_sessions = [s for _, s in sorted(enumerate(sessions), key=session_sort_key)]
    multi_session = len(ordered_sessions) > 1

    seen_hashes: Dict[str, str] = {}
    turns: List[Dict[str, Any]] = []
    substantive_turns: List[Dict[str, Any]] = []
    duplicate_turn_ids: List[str] = []
    export_meta_turn_ids: List[str] = []
    file_refs_all: List[str] = []
    all_files_edited: set = set()
    all_parser_notes: List[str] = []
    all_deliverables_meta: List[Any] = []
    all_user_edited_files: List[Any] = []
    session_manifest: List[Dict[str, Any]] = []

    markers_summary: Dict[str, List[str]] = {
        "collaboration_rules": [],
        "pushback_or_critique": [],
        "conceptual_question": [],
        "continuation_only": [],
        "mega_prompt_candidate": [],
    }

    total_assistant_msgs = 0
    total_assistant_chars = 0
    total_tool_calls = 0
    total_tool_errors = 0
    total_test_runs = 0
    assistant_corpus_parts: List[str] = []

    for s_idx, sess in enumerate(ordered_sessions, start=1):
        all_parser_notes.extend(sess.get("parser_notes") or [])
        all_deliverables_meta.extend(sess.get("deliverables") or [])
        all_user_edited_files.extend(sess.get("user_edited_files") or [])

        # Group events into user-initiated turns: each user event starts a turn, collecting
        # all subsequent assistant & tool_result events until the next user event.
        sess_user_count = 0
        sess_sub_count = 0
        sess_timestamps: List[float] = []
        current_turn: Optional[Dict[str, Any]] = None

        for ev in sess["events"]:
            if ev.get("timestamp") is not None:
                sess_timestamps.append(ev["timestamp"])
            if ev["role"] == "user":
                sess_user_count += 1
                tid = f"S{s_idx}-U{sess_user_count}" if multi_session else f"U{sess_user_count}"
                txt = ev["text"].strip()
                h = hashlib.sha256(txt.encode("utf-8")).hexdigest()[:12]
                is_dup = h in seen_hashes
                dup_of = seen_hashes.get(h)
                if not is_dup:
                    seen_hashes[h] = tid

                is_export = bool(EXPORT_META_RE.search(txt)) and len(txt) < 240
                refs = FILE_REF_RE.findall(txt)
                for att in ev.get("attachments") or []:
                    if isinstance(att, dict) and att.get("name"):
                        refs.append(str(att["name"]))
                file_refs_all.extend(refs)

                turn_flags: List[str] = []
                if is_export:
                    turn_flags.append("export_meta_turn")
                    export_meta_turn_ids.append(tid)
                if is_dup:
                    turn_flags.append(f"duplicate_of_{dup_of}")
                    duplicate_turn_ids.append(tid)
                if ev.get("truncated"):
                    turn_flags.append("truncated_input")

                is_substantive = (not is_export) and (not is_dup) and bool(txt)
                if is_substantive:
                    sess_sub_count += 1
                    if CONTINUATION_ONLY_RE.match(txt):
                        turn_flags.append("continuation_only")
                        markers_summary["continuation_only"].append(tid)
                    if COLLAB_RULE_RE.search(txt):
                        turn_flags.append("collaboration_rules")
                        markers_summary["collaboration_rules"].append(tid)
                    if PUSHBACK_RE.search(txt):
                        turn_flags.append("pushback_or_critique")
                        markers_summary["pushback_or_critique"].append(tid)
                    if CONCEPT_Q_RE.search(txt):
                        turn_flags.append("conceptual_question")
                        markers_summary["conceptual_question"].append(tid)
                    if len(txt) >= 800 and len(MEGA_STRUCT_RE.findall(txt)) >= 3:
                        turn_flags.append("mega_prompt_candidate")
                        markers_summary["mega_prompt_candidate"].append(tid)

                current_turn = {
                    "turn_id": tid,
                    "session_index": s_idx,
                    "session_file": sess["file_name"],
                    "raw_index": ev["raw_index"],
                    "timestamp": ev["timestamp"],
                    "raw_time": ev["raw_time"],
                    "char_len": len(txt),
                    "is_substantive": is_substantive,
                    "flags": turn_flags,
                    "file_refs": sorted(set(refs)),
                    "user_text": txt,
                    "assistant_replies": [],
                    "tool_calls": [],
                    "tool_errors": 0,
                    "tool_error_snippets": [],
                }
                turns.append(current_turn)
                if is_substantive:
                    substantive_turns.append(current_turn)

            elif ev["role"] == "assistant":
                total_assistant_msgs += 1
                total_assistant_chars += ev["char_len"]
                if ev["text"]:
                    assistant_corpus_parts.append(ev["text"])
                if current_turn is not None:
                    if ev["text"].strip():
                        current_turn["assistant_replies"].append(ev["text"].strip())
                    if ev["tool_calls"]:
                        current_turn["tool_calls"].extend(ev["tool_calls"])

            elif ev["role"] == "tool_result":
                if current_turn is not None and ev.get("tool_error"):
                    current_turn["tool_errors"] += 1
                    if ev.get("tool_output_snippet"):
                        current_turn["tool_error_snippets"].append(ev["tool_output_snippet"])

        session_manifest.append({
            "session_index": s_idx,
            "file_name": sess["file_name"],
            "schema_detected": sess["schema_detected"],
            "platform": sess["platform"],
            "model": sess["model"],
            "raw_user_turns": sess_user_count,
            "substantive_user_turns": sess_sub_count,
            "first_ts_utc": fmt_ts(min(sess_timestamps)) if sess_timestamps else "N/A",
            "last_ts_utc": fmt_ts(max(sess_timestamps)) if sess_timestamps else "N/A",
        })

    # Finalize per-turn tool ledgers and compacted assistant replies
    for t in turns:
        ledger = summarize_tool_ledger(t["tool_calls"], t["tool_errors"])
        t["tool_ledger"] = ledger
        total_tool_calls += ledger["total_calls"]
        total_tool_errors += ledger["error_count"]
        total_test_runs += ledger["test_runs"]
        all_files_edited.update(ledger["files_edited"])

        # Final substantive assistant reply (prefer the last non-empty reply; fall back to joined replies)
        replies = t["assistant_replies"]
        final_reply = replies[-1] if replies else ""
        if len(replies) > 1 and len(final_reply) < 120:
            final_reply = "\n\n".join(replies[-2:])
        t["assistant_reply_chars"] = sum(len(r) for r in replies)
        t["assistant_reply_count"] = len(replies)
        t["assistant_final_reply"] = final_reply
        t["assistant_compacted"] = compact_assistant_reply(final_reply)
        if t["is_substantive"] and t["assistant_reply_count"] == 0 and ledger["total_calls"] == 0:
            t["flags"].append("no_assistant_reply")

    # Objective character & language stats
    sub_lens = [t["char_len"] for t in substantive_turns]
    user_chars_sub = sum(sub_lens)
    user_chars_raw = sum(t["char_len"] for t in turns)
    total_chars = user_chars_sub + total_assistant_chars
    human_char_share = round(user_chars_sub / total_chars, 4) if total_chars > 0 else 0.0

    all_user_text = "\n".join(t["user_text"] for t in substantive_turns)
    cjk_count = len(CJK_RE.findall(all_user_text))
    detected_language = "zh" if (len(all_user_text) > 0 and (cjk_count / max(1, len(all_user_text))) >= 0.12) else "en"

    # Pacing stats
    ts_list = sorted(t["timestamp"] for t in substantive_turns if t["timestamp"] is not None)
    pacing: Dict[str, Any] = {"has_timestamps": len(ts_list) >= 2}
    if len(ts_list) >= 2:
        gaps = [ts_list[i] - ts_list[i - 1] for i in range(1, len(ts_list))]
        sessions_count = 1 + sum(1 for g in gaps if g > 1800)
        intra_gaps = [g for g in gaps if g <= 1800]
        ultra_fast = sum(1 for g in gaps if g < 15)
        pacing.update({
            "first_ts_utc": fmt_ts(ts_list[0]),
            "last_ts_utc": fmt_ts(ts_list[-1]),
            "total_span_minutes": round((ts_list[-1] - ts_list[0]) / 60.0, 1),
            "active_work_sessions_30m_gap": sessions_count,
            "median_intra_session_gap_sec": round(statistics.median(intra_gaps), 1) if intra_gaps else None,
            "ultra_fast_turns_under_15s": ultra_fast,
        })

    # External artifacts: deliverables, reflection, assignment prompt
    assistant_corpus = "\n".join(assistant_corpus_parts)
    deliverable_summaries = [
        extract_deliverable_summary(dp, assistant_corpus)
        for dp in (deliverable_paths or [])
        if dp.exists()
    ]
    reflection_info = None
    if reflection_path and reflection_path.exists():
        reflection_info = {
            "file_name": reflection_path.name,
            "text": read_text_attachment(reflection_path),
        }
    assignment_info = None
    if assignment_path and assignment_path.exists():
        assignment_info = {
            "file_name": assignment_path.name,
            "text": read_text_attachment(assignment_path),
        }

    # Suggest task profile heuristically (advisory only)
    has_heavy_tools = total_tool_calls >= 10 or len(all_files_edited) >= 1 or bool(deliverable_summaries)
    suggested_profile = "production_agentic" if has_heavy_tools else "learning_inquiry"
    has_d5_evidence = bool(deliverable_summaries or all_user_edited_files or reflection_info)

    # Advisory review flags (neutral; bilingual structured items for localized rendering)
    review_flag_items: List[Dict[str, str]] = []

    def add_flag(code: str, en_text: str, zh_text: str) -> None:
        review_flag_items.append({"code": code, "en": en_text, "zh": zh_text})

    if duplicate_turn_ids:
        dup_str = ", ".join(duplicate_turn_ids)
        add_flag(
            "duplicates_removed",
            f"Deduplicated {len(duplicate_turn_ids)} replayed user message(s) ({dup_str}).",
            f"已自动去重 {len(duplicate_turn_ids)} 条平台重放的用户消息（{dup_str}）。",
        )
    if export_meta_turn_ids:
        exp_str = ", ".join(export_meta_turn_ids)
        add_flag(
            "export_meta_excluded",
            f"Excluded {len(export_meta_turn_ids)} export meta-command(s) ({exp_str}).",
            f"已剔除 {len(export_meta_turn_ids)} 条会话导出指令（{exp_str}）。",
        )
    if not pacing["has_timestamps"]:
        add_flag(
            "missing_timestamps",
            "Missing per-message timestamps; pacing and session gaps cannot be computed.",
            "原始日志缺少逐条时间戳，无法计算作答节奏与工作段间隔。",
        )
    if markers_summary["mega_prompt_candidate"] and len(substantive_turns) <= 5:
        mp_str = ", ".join(markers_summary["mega_prompt_candidate"])
        add_flag(
            "mega_prompt_low_turns",
            f"Highly structured long prompt(s) ({mp_str}) with only {len(substantive_turns)} substantive turn(s); "
            "check for missing upstream session logs or verify understanding orally.",
            f"检测到高结构化超长提示词（{mp_str}）且实质有效轮次仅 {len(substantive_turns)} 轮，请核查是否缺少上游思考会话或安排口头验真。",
        )
    if substantive_turns:
        cont_ratio = len(markers_summary["continuation_only"]) / len(substantive_turns)
        if cont_ratio >= 0.4:
            pct_str = f"{round(cont_ratio * 100, 1)}%"
            add_flag(
                "high_continuation_ratio",
                f"High ratio of continuation-only turns ({pct_str}); check cognitive engagement depth.",
                f"纯继续/确认指令占比偏高（{pct_str}），建议核查认知投入深度。",
            )
    if all_user_edited_files:
        add_flag(
            "offline_user_edits",
            f"Positive ownership signal: log records {len(all_user_edited_files)} offline user-edited file(s).",
            f"正向归属信号：日志记录了 {len(all_user_edited_files)} 份学生离线手工修改文件。",
        )
    if not has_d5_evidence:
        add_flag(
            "no_d5_artifacts",
            "No final deliverable, offline edit log, or reflection memo attached; evaluate Dimension 5 as N/A (re-normalized).",
            "未附交最终成果物、离线修改记录或过程反思说明，维度 5 建议按 N/A（权重重归一化）处理。",
        )
    for note in all_parser_notes:
        add_flag("parser_note", note, note)

    review_flags = [item["en"] for item in review_flag_items]

    primary = ordered_sessions[0]
    return {
        "metadata": {
            "portfolio_mode": "multi_session" if multi_session else "single_session",
            "session_count": len(ordered_sessions),
            "file_name": primary["file_name"] if not multi_session else f"{len(ordered_sessions)} sessions",
            "schema_detected": primary["schema_detected"] if not multi_session else ",".join(
                sorted({s["schema_detected"] for s in ordered_sessions})
            ),
            "title": primary["title"],
            "platform": primary["platform"] if not multi_session else ", ".join(
                sorted({s["platform"] for s in ordered_sessions})
            ),
            "model": primary["model"] if not multi_session else ", ".join(
                sorted({s["model"] for s in ordered_sessions if s["model"] != "Unknown"}) or ["Unknown"]
            ),
            "course": primary["course"],
            "presenters": primary["presenters"],
            "detected_language": detected_language,
            "suggested_task_profile": suggested_profile,
            "has_d5_evidence": has_d5_evidence,
            "deliverables_in_log": all_deliverables_meta,
            "user_edited_files": all_user_edited_files,
            "attached_deliverables": [d["file_name"] for d in deliverable_summaries],
            "has_reflection_memo": reflection_info is not None,
            "has_assignment_prompt": assignment_info is not None,
        },
        "session_manifest": session_manifest,
        "objective_metrics": {
            "raw_user_turns": len(turns),
            "duplicate_user_turns": len(duplicate_turn_ids),
            "export_meta_turns": len(export_meta_turn_ids),
            "unique_substantive_user_turns": len(substantive_turns),
            "assistant_messages": total_assistant_msgs,
            "total_tool_calls": total_tool_calls,
            "tool_calls_per_substantive_turn": round(total_tool_calls / max(1, len(substantive_turns)), 2),
            "total_tool_errors": total_tool_errors,
            "total_test_runs": total_test_runs,
            "files_edited_in_log": sorted(all_files_edited),
            "user_chars_substantive": user_chars_sub,
            "user_chars_raw": user_chars_raw,
            "assistant_chars": total_assistant_chars,
            "human_char_share": human_char_share,
            "user_prompt_len_min": min(sub_lens) if sub_lens else 0,
            "user_prompt_len_median": round(statistics.median(sub_lens), 1) if sub_lens else 0,
            "user_prompt_len_max": max(sub_lens) if sub_lens else 0,
            "unique_referenced_files": sorted(set(file_refs_all)),
        },
        "pacing": pacing,
        "heuristic_markers": {k: {"count": len(v), "turns": v} for k, v in markers_summary.items()},
        "review_flags": review_flags,
        "review_flag_items": review_flag_items,
        "deliverable_summaries": deliverable_summaries,
        "reflection_memo": reflection_info,
        "assignment_prompt": assignment_info,
        "turns": turns,
    }


# ---------------------------------------------------------------------------
# Rendering Digest & On-Demand Turn Expansion
# ---------------------------------------------------------------------------

def render_digest_md(analysis: Dict[str, Any]) -> str:
    meta = analysis["metadata"]
    m = analysis["objective_metrics"]
    p = analysis["pacing"]
    hm = analysis["heuristic_markers"]

    sec = 0

    def next_sec(title: str) -> str:
        nonlocal sec
        sec += 1
        return f"## {sec}. {title}"

    lines = [
        f"# Session Portfolio Digest: {meta['title']}",
        "",
        next_sec("Metadata & Objective Metrics (Zero-Token Script Extraction)"),
        "",
        f"- **Input**: `{meta['file_name']}` (mode: `{meta['portfolio_mode']}`, detected schema: `{meta['schema_detected']}`)",
        f"- **Platform / Model**: {meta['platform']} / {meta['model']}",
        f"- **Detected Language / Suggested Profile**: `{meta['detected_language']}` / `{meta['suggested_task_profile']}`",
    ]
    if meta["course"] or meta["presenters"]:
        lines.append(f"- **Course / Presenters**: {meta['course'] or 'N/A'} / {', '.join(meta['presenters']) if meta['presenters'] else 'N/A'}")

    lines.extend([
        f"- **Substantive Unique User Turns**: {m['unique_substantive_user_turns']} "
        f"(raw: {m['raw_user_turns']}, duplicates removed: {m['duplicate_user_turns']}, export commands removed: {m['export_meta_turns']})",
        f"- **Assistant Messages / Tool Calls**: {m['assistant_messages']} replies / {m['total_tool_calls']} tool calls "
        f"({m['tool_calls_per_substantive_turn']}/turn, test/check runs: {m['total_test_runs']}, tool errors observed: {m['total_tool_errors']})",
        f"- **Character Volume & Human Share**: {m['user_chars_substantive']} human chars vs. {m['assistant_chars']} assistant chars "
        f"({round(m['human_char_share'] * 100, 2)}%)",
        f"- **Prompt Length (min / median / max)**: {m['user_prompt_len_min']} / {m['user_prompt_len_median']} / {m['user_prompt_len_max']} chars",
    ])

    if p["has_timestamps"]:
        lines.append(
            f"- **Pacing**: span {p['total_span_minutes']} min, {p['active_work_sessions_30m_gap']} active session(s) (>30m gap), "
            f"median intra-session gap {p['median_intra_session_gap_sec']}s, ultra-fast (<15s) turns: {p['ultra_fast_turns_under_15s']}"
        )
    else:
        lines.append("- **Pacing**: No per-message timestamps in log")

    if m["files_edited_in_log"]:
        lines.append(f"- **AI-Edited Workspace Files (Tool Calls)**: {', '.join(m['files_edited_in_log'][:15])}")
    if meta["user_edited_files"]:
        names = [x.get("name", str(x)) if isinstance(x, dict) else str(x) for x in meta["user_edited_files"]]
        lines.append(f"- **Offline User-Edited Files (Log Metadata)**: {', '.join(names)}")
    if m["unique_referenced_files"]:
        lines.append(f"- **Referenced External Files**: {len(m['unique_referenced_files'])} ({', '.join(m['unique_referenced_files'][:10])})")

    if len(analysis["session_manifest"]) > 1:
        lines.extend(["", next_sec("Session Manifest (Chronologically Stitched)"), ""])
        lines.append("| Session | File | Harness | Model | Substantive Turns | Time Span (UTC) |")
        lines.append("| :--- | :--- | :--- | :--- | :--- | :--- |")
        for sm in analysis["session_manifest"]:
            lines.append(
                f"| S{sm['session_index']} | `{sm['file_name']}` | `{sm['schema_detected']}` | {sm['model']} | "
                f"{sm['substantive_user_turns']} (raw {sm['raw_user_turns']}) | {sm['first_ts_utc']} -> {sm['last_ts_utc']} |"
            )

    lines.extend(["", next_sec("Heuristic Pre-Screening Signals (Advisory Only)"), ""])
    for k, info in hm.items():
        turns_str = ", ".join(info["turns"]) if info["turns"] else "none"
        lines.append(f"- **{k}**: {info['count']} ({turns_str})")

    if analysis["review_flags"]:
        lines.extend(["", next_sec("Automated Advisory & Review Flags"), ""])
        for fl in analysis["review_flags"]:
            lines.append(f"- {fl}")

    if analysis["assignment_prompt"]:
        lines.extend([
            "",
            next_sec(f"Assignment Prompt (`{analysis['assignment_prompt']['file_name']}`)"),
            "",
            analysis["assignment_prompt"]["text"],
        ])

    if analysis["deliverable_summaries"]:
        lines.extend(["", next_sec("Attached Final Deliverables (Zero-Token Stdlib Extraction)"), ""])
        for d in analysis["deliverable_summaries"]:
            lines.append(f"### Deliverable: `{d['file_name']}` ({d['type']})")
            lines.append(f"- Summary: `{json.dumps(d['summary'], ensure_ascii=False)}`")
            if d["caveat"]:
                lines.append(f"- Caveat: {d['caveat']}")
            if d["preview"]:
                lines.extend(["", "```text", d["preview"], "```", ""])

    if analysis["reflection_memo"]:
        lines.extend([
            "",
            next_sec(f"Student Process / Teamwork Reflection Memo (`{analysis['reflection_memo']['file_name']}`)"),
            "*(Self-reported claims: cross-check against session logs and deliverables before awarding credit.)*",
            "",
            analysis["reflection_memo"]["text"],
        ])

    lines.extend(["", next_sec("Substantive Turn-by-Turn Transcript"), ""])
    lines.append("*(100% of unique substantive student prompts preserved; intermediate agent actions compacted into Tool Ledgers and Head/Headings/Tail final replies. Use `--expand-turn <TURN_ID>` to inspect any turn in full.)*")
    lines.append("")

    for t in analysis["turns"]:
        tid = t["turn_id"]
        if not t["is_substantive"]:
            resumed_note = ""
            if any(f.startswith("duplicate_of_") for f in t["flags"]) and (
                t["assistant_reply_chars"] > 0 or t["tool_ledger"]["total_calls"] > 0
            ):
                resumed_note = (
                    f"; note: contains resumed assistant output ({t['assistant_reply_chars']} chars, "
                    f"{t['tool_ledger']['total_calls']} tool call(s)) - inspect via `--expand-turn {tid}`"
                )
            lines.append(f"### [{tid}] *(Excluded: {', '.join(t['flags']) or 'empty'}{resumed_note})*")
            lines.append("")
            continue
        flag_str = f" | signals: {', '.join(t['flags'])}" if t["flags"] else ""
        ts_str = f" | {t['raw_time']}" if t["raw_time"] else ""
        lines.append(f"### [{tid}] Student ({t['char_len']} chars{ts_str}{flag_str})")
        lines.append("")
        lines.append(t["user_text"])
        lines.append("")

        ledger = t["tool_ledger"]
        if ledger["summary_line"]:
            lines.append(f"> **Tools**: {ledger['summary_line']}")
        if t["tool_error_snippets"]:
            lines.append(f"> **Tool Error Sample**: {t['tool_error_snippets'][0]}")
        if t["assistant_compacted"]:
            reply_note = f"{t['assistant_reply_chars']} chars across {t['assistant_reply_count']} msg(s)"
            lines.append(f"> **Assistant Final Reply ({reply_note})**:")
            for rline in t["assistant_compacted"].splitlines():
                lines.append(f"> {rline}")
        lines.append("")

    return "\n".join(lines)


def render_expanded_turn(analysis: Dict[str, Any], turn_id: str) -> str:
    """Return full uncompacted details for a single turn ID."""
    target = next((t for t in analysis["turns"] if t["turn_id"].lower() == turn_id.strip().lower()), None)
    if target is None:
        available = [t["turn_id"] for t in analysis["turns"] if t["is_substantive"]]
        raise ValueError(f"Turn ID '{turn_id}' not found. Available substantive turns: {', '.join(available)}")

    lines = [
        f"# Expanded Turn: {target['turn_id']} (Session: {target['session_file']})",
        f"- Timestamp: {target['raw_time'] or 'N/A'}",
        f"- Flags: {', '.join(target['flags']) or 'none'}",
        "",
        "## Student Prompt (Verbatim)",
        "",
        target["user_text"],
        "",
        f"## Tool Calls ({len(target['tool_calls'])})",
        "",
    ]
    if target["tool_calls"]:
        for i, tc in enumerate(target["tool_calls"], 1):
            lines.append(f"{i}. `{tc['name']}` ({tc['bucket']}): {tc['target']}")
    else:
        lines.append("(none)")

    if target["tool_error_snippets"]:
        lines.extend(["", "## Tool Error Outputs", ""])
        for err in target["tool_error_snippets"]:
            lines.append(f"- {err}")

    lines.extend(["", f"## Full Assistant Replies ({len(target['assistant_replies'])})", ""])
    for i, rep in enumerate(target["assistant_replies"], 1):
        lines.append(f"### Reply {i}")
        lines.append("")
        lines.append(rep)
        lines.append("")

    return "\n".join(lines)


# ---------------------------------------------------------------------------
# CLI Entrypoint
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(
        description="Zero-token multi-harness parser for student AI session logs (.jsonl and .json)."
    )
    parser.add_argument(
        "inputs",
        nargs="+",
        help="One or more session log files (.jsonl/.json) or directories containing session logs.",
    )
    parser.add_argument("--out-dir", default=None, help="Output directory for <stem>_stats.json and <stem>_digest.md")
    parser.add_argument("--stem", default=None, help="Custom output filename stem (default: first input stem)")
    parser.add_argument(
        "--harness",
        default="auto",
        choices=["auto", "agy", "claude_code", "codex", "pi", "workbuddy", "dsh", "chatgpt", "claude_web", "generic"],
        help="Override automatic content-first harness detection (default: auto)",
    )
    parser.add_argument("--deliverables", nargs="*", default=[], help="Optional final deliverable file(s) or git repo dir")
    parser.add_argument("--reflection", default=None, help="Optional student process/teamwork reflection memo file")
    parser.add_argument("--assignment", default=None, help="Optional assignment instructions file")
    parser.add_argument(
        "--expand-turn",
        default=None,
        help="Print full uncompacted details for a single turn ID (e.g., U16 or S1-U16) to stdout and exit.",
    )
    args = parser.parse_args()

    try:
        session_files = discover_session_files(args.inputs)
    except FileNotFoundError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(1)

    if not session_files:
        print("Error: no .jsonl or .json session files found.", file=sys.stderr)
        sys.exit(1)

    parsed_sessions = [parse_single_session(fp, forced_harness=args.harness) for fp in session_files]
    deliv_paths = [Path(d).resolve() for d in args.deliverables]
    refl_path = Path(args.reflection).resolve() if args.reflection else None
    assign_path = Path(args.assignment).resolve() if args.assignment else None

    analysis = analyze_portfolio(
        parsed_sessions,
        deliverable_paths=deliv_paths,
        reflection_path=refl_path,
        assignment_path=assign_path,
    )

    if args.expand_turn:
        try:
            print(render_expanded_turn(analysis, args.expand_turn))
        except ValueError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            sys.exit(1)
        return

    first_input = Path(args.inputs[0]).resolve()
    stem = args.stem or (first_input.name if first_input.is_dir() else first_input.stem)
    out_dir = Path(args.out_dir).resolve() if args.out_dir else (first_input if first_input.is_dir() else first_input.parent)
    out_dir.mkdir(parents=True, exist_ok=True)

    stats_path = out_dir / f"{stem}_stats.json"
    digest_path = out_dir / f"{stem}_digest.md"

    # Save compact stats JSON (omit verbose assistant reply bodies; keep turn metadata + user texts)
    compact_turns = []
    for t in analysis["turns"]:
        compact_turns.append({
            "turn_id": t["turn_id"],
            "session_index": t["session_index"],
            "session_file": t["session_file"],
            "timestamp": t["timestamp"],
            "raw_time": t["raw_time"],
            "char_len": t["char_len"],
            "is_substantive": t["is_substantive"],
            "flags": t["flags"],
            "file_refs": t["file_refs"],
            "tool_ledger": t["tool_ledger"],
            "assistant_reply_chars": t["assistant_reply_chars"],
            "assistant_reply_count": t["assistant_reply_count"],
        })
    stats_out = {
        "metadata": analysis["metadata"],
        "session_manifest": analysis["session_manifest"],
        "objective_metrics": analysis["objective_metrics"],
        "pacing": analysis["pacing"],
        "heuristic_markers": analysis["heuristic_markers"],
        "review_flags": analysis["review_flags"],
        "review_flag_items": analysis["review_flag_items"],
        "deliverable_summaries": [
            {k: v for k, v in d.items() if k != "preview"} for d in analysis["deliverable_summaries"]
        ],
        "turns": compact_turns,
    }
    stats_path.write_text(json.dumps(stats_out, ensure_ascii=False, indent=2), encoding="utf-8")

    digest_md = render_digest_md(analysis)
    digest_path.write_text(digest_md, encoding="utf-8")

    orig_kb = sum(f.stat().st_size for f in session_files) / 1024.0
    digest_kb = digest_path.stat().st_size / 1024.0
    reduction = round((1.0 - digest_kb / max(orig_kb, 0.01)) * 100, 1)

    print(
        json.dumps(
            {
                "status": "ok",
                "session_count": len(session_files),
                "schema_detected": analysis["metadata"]["schema_detected"],
                "detected_language": analysis["metadata"]["detected_language"],
                "suggested_task_profile": analysis["metadata"]["suggested_task_profile"],
                "stats_json": str(stats_path),
                "digest_md": str(digest_path),
                "orig_kb": round(orig_kb, 1),
                "digest_kb": round(digest_kb, 1),
                "size_reduction_pct": reduction,
                "unique_substantive_user_turns": analysis["objective_metrics"]["unique_substantive_user_turns"],
                "review_flags": analysis["review_flags"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
