#!/usr/bin/env python3
"""
Deterministic validator, score calculator, bilingual Markdown report renderer,
and batch class-summary aggregator for evaluate-ai-session.

Subcommands:
  1. render     Validate <stem>_eval.json against <stem>_stats.json, compute exact
                weighted totals and conditional D5 re-normalization, enforce the
                PROVISIONAL review gate, and render <stem>_evaluation.md (en or zh).
  2. summarize  Aggregate a directory of *_eval.json (and paired *_stats.json) files
                into class_summary.csv and class_summary.md.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import statistics
import sys
from collections import Counter
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


def round_half_up(val: float, digits: int = 1) -> float:
    q = Decimal("1" if digits == 0 else "0." + "0" * (digits - 1) + "1")
    return float(Decimal(str(val)).quantize(q, rounding=ROUND_HALF_UP))


SCRIPT_DIR = Path(__file__).resolve().parent
ASSETS_DIR = SCRIPT_DIR.parent / "assets"

VALID_PROFILES = ("learning_inquiry", "production_agentic")
VALID_ICAP = ("Off-task", "Passive", "Active", "Constructive", "Interactive")
VALID_COLLAB_MODES = ("Automation", "Augmentation", "Agency", "Hybrid")
VALID_INTENTS = (
    "task_framing",
    "conceptual_inquiry",
    "drafting_co_creation",
    "verification_critique",
    "direct_delegation",
    "mechanical_continuation",
)

BASE_WEIGHTS: Dict[str, Dict[str, float]] = {
    "learning_inquiry": {
        "d1": 0.20,
        "d2": 0.30,
        "d3": 0.25,
        "d4": 0.15,
        "d5": 0.10,
    },
    "production_agentic": {
        "d1": 0.25,
        "d2": 0.15,
        "d3": 0.30,
        "d4": 0.10,
        "d5": 0.20,
    },
}

CONFIDENCE_THRESHOLD = 0.90


def is_valid_step_score(val: Any) -> bool:
    """Validate score is a float/int in [1.0, 5.0] on a strict 0.2 increment."""
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        return False
    f = float(val)
    if f < 1.0 - 1e-9 or f > 5.0 + 1e-9:
        return False
    scaled = f * 5.0
    return abs(scaled - round(scaled)) < 1e-6


def compute_effective_weights(profile: str, include_d5: bool) -> Dict[str, float]:
    base = BASE_WEIGHTS[profile]
    if include_d5:
        return dict(base)
    active_sum = sum(base[k] for k in ("d1", "d2", "d3", "d4"))
    return {
        "d1": base["d1"] / active_sum,
        "d2": base["d2"] / active_sum,
        "d3": base["d3"] / active_sum,
        "d4": base["d4"] / active_sum,
        "d5": 0.0,
    }


def letter_grade(score_100: float) -> str:
    if score_100 >= 90.0:
        return "A"
    if score_100 >= 80.0:
        return "B"
    if score_100 >= 70.0:
        return "C"
    if score_100 >= 60.0:
        return "D"
    return "F"


def validate_and_compute(eval_data: Dict[str, Any], stats_data: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Validate eval.json strictly and compute deterministic totals and gate status."""
    errors: List[str] = []

    profile = eval_data.get("task_profile")
    if profile not in VALID_PROFILES:
        errors.append(f"task_profile must be one of {VALID_PROFILES}, got: {profile!r}")

    icap = eval_data.get("icap_level")
    if icap not in VALID_ICAP:
        errors.append(f"icap_level must be one of {VALID_ICAP}, got: {icap!r}")

    mode = eval_data.get("collaboration_mode")
    if mode not in VALID_COLLAB_MODES:
        errors.append(f"collaboration_mode must be one of {VALID_COLLAB_MODES}, got: {mode!r}")

    for ckey in ("icap_confidence", "overall_confidence"):
        cval = eval_data.get(ckey)
        if isinstance(cval, bool) or not isinstance(cval, (int, float)) or not (0.0 <= float(cval) <= 1.0):
            errors.append(f"{ckey} must be a float in [0.0, 1.0], got: {cval!r}")

    dims = eval_data.get("dimensions")
    if not isinstance(dims, dict):
        errors.append("dimensions must be an object containing d1..d5")
        dims = {}

    for dk in ("d1", "d2", "d3", "d4"):
        dobj = dims.get(dk)
        if not isinstance(dobj, dict):
            errors.append(f"dimensions.{dk} missing or not an object")
            continue
        if not is_valid_step_score(dobj.get("score")):
            errors.append(f"dimensions.{dk}.score must be in 1.0..5.0 with 0.2 steps, got: {dobj.get('score')!r}")
        for req_txt in ("evidence", "commentary"):
            if not str(dobj.get(req_txt) or "").strip():
                errors.append(f"dimensions.{dk}.{req_txt} must be non-empty")

    d5_obj = dims.get("d5")
    d5_present = False
    if not isinstance(d5_obj, dict):
        errors.append("dimensions.d5 missing or not an object")
    else:
        if d5_obj.get("score") is not None:
            if not is_valid_step_score(d5_obj.get("score")):
                errors.append(f"dimensions.d5.score must be null or in 1.0..5.0 with 0.2 steps, got: {d5_obj.get('score')!r}")
            else:
                d5_present = True
        if not str(d5_obj.get("commentary") or "").strip():
            errors.append("dimensions.d5.commentary must be non-empty (explain N/A reason if score is null)")

    # Validate 1-to-1 turn intent classification
    turn_intents = eval_data.get("turn_intents")
    if not isinstance(turn_intents, dict):
        errors.append("turn_intents must be an object mapping turn_id -> intent_key")
        turn_intents = {}

    off_topic_raw = eval_data.get("off_topic_turns") or []
    if not isinstance(off_topic_raw, list):
        errors.append("off_topic_turns must be a list of turn IDs")
        off_topic_raw = []
    off_topic_set = set(str(x) for x in off_topic_raw)

    overlap = set(turn_intents.keys()) & off_topic_set
    if overlap:
        errors.append(f"Turn(s) listed in both turn_intents and off_topic_turns: {sorted(overlap)}")

    for tid, ikey in turn_intents.items():
        if ikey not in VALID_INTENTS:
            errors.append(f"turn_intents[{tid!r}] has invalid intent {ikey!r}; expected one of {VALID_INTENTS}")

    if stats_data is not None:
        expected_sub = [
            t["turn_id"] for t in (stats_data.get("turns") or []) if t.get("is_substantive")
        ]
        expected_set = set(expected_sub)
        classified_set = set(turn_intents.keys()) | off_topic_set
        missing = [t for t in expected_sub if t not in classified_set]
        extra = sorted(classified_set - expected_set)
        if missing:
            errors.append(f"Substantive turn(s) missing from turn_intents/off_topic_turns: {missing}")
        if extra:
            errors.append(f"Unknown or non-substantive turn ID(s) in eval.json: {extra}")

    # Require executive_summary, student_strengths, coaching_tips
    if not str(eval_data.get("executive_summary") or "").strip():
        errors.append("executive_summary must be non-empty")
    if not isinstance(eval_data.get("coaching_tips"), list) or len(eval_data["coaching_tips"]) < 1:
        errors.append("coaching_tips must be a non-empty list")

    # Enforce provisional check requirements
    icap_conf = float(eval_data.get("icap_confidence", 0.0)) if isinstance(eval_data.get("icap_confidence"), (int, float)) else 0.0
    overall_conf = float(eval_data.get("overall_confidence", 0.0)) if isinstance(eval_data.get("overall_confidence"), (int, float)) else 0.0
    incomplete_ev = bool(eval_data.get("incomplete_evidence", False))
    manual_req = bool(eval_data.get("manual_review_required", False))
    provisional = (icap_conf < CONFIDENCE_THRESHOLD) or (overall_conf < CONFIDENCE_THRESHOLD) or incomplete_ev or manual_req

    oral_qs = eval_data.get("oral_check_questions") or []
    if provisional and (not isinstance(oral_qs, list) or len(oral_qs) < 1):
        errors.append("PROVISIONAL/manual-review evaluations must include at least 1 item in oral_check_questions")

    if errors:
        raise ValueError("Validation failed:\n  - " + "\n  - ".join(errors))

    # Deterministic score computation
    weights = compute_effective_weights(profile, d5_present)
    dim_weighted: Dict[str, Optional[float]] = {}
    total_raw = 0.0
    for dk in ("d1", "d2", "d3", "d4", "d5"):
        sc = dims[dk].get("score")
        if sc is None:
            dim_weighted[dk] = None
        else:
            w_pts = float(sc) * weights[dk] * 20.0
            dim_weighted[dk] = round_half_up(w_pts, 2)
            total_raw += w_pts
    observed_score = round_half_up(total_raw, 1)

    # Deterministic intent counts & ordering
    ordered_on_task = (
        [t["turn_id"] for t in (stats_data.get("turns") or []) if t.get("is_substantive") and t["turn_id"] in turn_intents]
        if stats_data is not None
        else list(turn_intents.keys())
    )
    intent_buckets: Dict[str, List[str]] = {k: [] for k in VALID_INTENTS}
    for tid in ordered_on_task:
        intent_buckets[turn_intents[tid]].append(tid)

    on_task_count = len(ordered_on_task)
    intent_stats: Dict[str, Dict[str, Any]] = {}
    for ik in VALID_INTENTS:
        tlist = intent_buckets[ik]
        pct = round((len(tlist) / on_task_count) * 100.0, 1) if on_task_count > 0 else 0.0
        intent_stats[ik] = {"count": len(tlist), "pct": pct, "turns": tlist}

    return {
        "task_profile": profile,
        "d5_present": d5_present,
        "weights": weights,
        "dim_weighted": dim_weighted,
        "observed_score": observed_score,
        "provisional": provisional,
        "final_grade": "PROVISIONAL" if provisional else letter_grade(observed_score),
        "on_task_count": on_task_count,
        "off_topic_turns": sorted(off_topic_set),
        "intent_stats": intent_stats,
        "icap_confidence": round(icap_conf, 2),
        "overall_confidence": round(overall_conf, 2),
    }


def _strip_em_dashes(text: str) -> str:
    return text.replace("\u2014", " - ")


def render_markdown(
    eval_data: Dict[str, Any],
    stats_data: Optional[Dict[str, Any]],
    computed: Dict[str, Any],
    lang: str,
) -> str:
    is_zh = lang == "zh"
    template_path = ASSETS_DIR / ("report-template-zh.md" if is_zh else "report-template-en.md")
    tpl = template_path.read_text(encoding="utf-8")

    meta = (stats_data or {}).get("metadata") or {}
    m = (stats_data or {}).get("objective_metrics") or {}
    p = (stats_data or {}).get("pacing") or {}
    manifest = (stats_data or {}).get("session_manifest") or []
    dims = eval_data["dimensions"]
    w = computed["weights"]
    dw = computed["dim_weighted"]
    ist = computed["intent_stats"]

    profile_labels = {
        "learning_inquiry": "Learning / Inquiry (学习与探究)" if is_zh else "Learning / Inquiry",
        "production_agentic": "Production / Agentic (成果产出与智能体协作)" if is_zh else "Production / Agentic",
    }

    if computed["provisional"]:
        is_incomplete = bool(eval_data.get("incomplete_evidence", False))
        if is_zh:
            review_status = "暂定：需教师人工复核与口头验真"
            grade_display = (
                "暂不核定最终等第，待补交上游日志或口头验真"
                if is_incomplete
                else "暂不核定最终等第，待教师人工复核与口头确认"
            )
            score_status_tag = "暂定观测分（待复核）"
        else:
            review_status = "PROVISIONAL: Manual Review Required"
            grade_display = (
                "PROVISIONAL (final letter grade withheld pending upstream logs or oral check)"
                if is_incomplete
                else "PROVISIONAL (final letter grade withheld pending instructor review)"
            )
            score_status_tag = "PROVISIONAL (Pending Review)"
    else:
        review_status = "高置信度通过（可选抽检成果物）" if is_zh else "Verified (High Confidence)"
        grade_display = f"建议等第：{computed['final_grade']}" if is_zh else f"Suggested Grade: {computed['final_grade']}"
        score_status_tag = f"等第 {computed['final_grade']}" if is_zh else f"Grade {computed['final_grade']}"

    # Pacing summary
    if p.get("has_timestamps"):
        if is_zh:
            pacing_summary = (
                f"总跨度 {p['total_span_minutes']} 分钟，{p['active_work_sessions_30m_gap']} 个活跃工作段，"
                f"段内中位间隔 {p['median_intra_session_gap_sec']} 秒，超短间隔(<15s) {p['ultra_fast_turns_under_15s']} 次"
            )
        else:
            pacing_summary = (
                f"Span {p['total_span_minutes']} min, {p['active_work_sessions_30m_gap']} active session(s), "
                f"median intra-session gap {p['median_intra_session_gap_sec']}s, ultra-fast (<15s): {p['ultra_fast_turns_under_15s']}"
            )
    else:
        pacing_summary = "原始日志缺少逐条时间戳" if is_zh else "No per-message timestamps in log"

    # Human / attached artifacts summary (strictly exclude AI tool-call file writes)
    art_parts: List[str] = []
    attached = meta.get("attached_deliverables") or []
    offline_ed = meta.get("user_edited_files") or []
    if attached:
        art_parts.append((f"附交成果 {len(attached)} 份" if is_zh else f"{len(attached)} attached deliverable(s)") + f" ({', '.join(attached[:4])})")
    if offline_ed:
        art_parts.append(f"离线修改件 {len(offline_ed)} 份" if is_zh else f"{len(offline_ed)} offline-edited file(s)")
    if meta.get("has_reflection_memo"):
        art_parts.append("含过程反思说明" if is_zh else "includes process reflection memo")
    artifact_summary = "; ".join(art_parts) if art_parts else ("无附交成果物或离线修改记录" if is_zh else "None attached")

    # Off-topic objective-metrics footnote (only when off-topic turns exist)
    if computed["off_topic_turns"]:
        off_topic_metrics_note = (
            "*(注：上表字数、时间节奏与工具调用统计均基于去重后的全量实质轮次，包含后续被隔离的跨课/离题轮次。)*"
            if is_zh
            else "*(Note: Character, pacing, and tool-call metrics above cover all substantive turns in the log prior to off-topic isolation.)*"
        )
    else:
        off_topic_metrics_note = ""

    # Multi-session manifest block
    manifest_block = ""
    if len(manifest) > 1:
        if is_zh:
            mlines = ["#### 多会话拼接清单", "", "| 会话 | 文件名 | 识别工具 | 模型 | 实质轮次 | 时间范围 (UTC) |", "| :--- | :--- | :--- | :--- | :--- | :--- |"]
        else:
            mlines = ["#### Multi-Session Portfolio Manifest", "", "| Session | File | Harness | Model | Substantive Turns | Time Span (UTC) |", "| :--- | :--- | :--- | :--- | :--- | :--- |"]
        for sm in manifest:
            mlines.append(
                f"| S{sm['session_index']} | `{sm['file_name']}` | `{sm['schema_detected']}` | {sm['model']} | "
                f"{sm['substantive_user_turns']} | {sm['first_ts_utc']} -> {sm['last_ts_utc']} |"
            )
        manifest_block = "\n".join(mlines)

    # Off-topic note
    if computed["off_topic_turns"]:
        reason = str(eval_data.get("off_topic_reason") or "").strip()
        ids_str = ", ".join(computed["off_topic_turns"])
        if is_zh:
            off_topic_note = f"*(跨课/离题轮次已剔除：`{ids_str}`" + (f"，原因：{reason}" if reason else "") + ")*"
        else:
            off_topic_note = f"*(Excluded off-topic turns: `{ids_str}`" + (f"; reason: {reason}" if reason else "") + ")*"
    else:
        off_topic_note = "*(无跨课或离题轮次。)*" if is_zh else "*(No off-topic turns detected.)*"

    # D5 weight re-normalization note
    if computed["d5_present"]:
        d5_weight_note = (
            "*(已纳入维度 5 人类归属与成果转化评分。)*"
            if is_zh
            else "*(Dimension 5 scored using attached deliverables, edit trails, or cross-checked reflection evidence.)*"
        )
        d5_score_str = f"{float(dims['d5']['score']):.1f}"
        d5_weighted_str = f"{dw['d5']:.2f}"
        d5_score_display = f"{d5_score_str}/5.0"
    else:
        d5_weight_note = (
            "*(未附交最终成果物、离线修改记录或反思说明，维度 5 标记为 N/A，权重已按比例重新归一化至维度 1-4。)*"
            if is_zh
            else "*(No final deliverable, offline edit trail, or reflection memo attached; Dimension 5 is N/A and weights are cleanly re-normalized across D1-D4.)*"
        )
        d5_score_str = "N/A"
        d5_weighted_str = "N/A"
        d5_score_display = "N/A (待成果物核验)" if is_zh else "N/A (Pending Artifact Check)"

    # Combine localized script review flags + evaluator flags (deduplicated)
    combined_flags: List[str] = []
    flag_items = (stats_data or {}).get("review_flag_items")
    if isinstance(flag_items, list) and flag_items:
        lang_key = "zh" if is_zh else "en"
        for item in flag_items:
            if isinstance(item, dict):
                txt = str(item.get(lang_key) or item.get("en") or "").strip()
                if txt and txt not in combined_flags:
                    combined_flags.append(txt)
    else:
        for fl in (stats_data or {}).get("review_flags") or []:
            if fl not in combined_flags:
                combined_flags.append(str(fl))
    for fl in eval_data.get("review_flags") or []:
        if fl not in combined_flags:
            combined_flags.append(str(fl))
    if combined_flags:
        review_flags_block = "\n".join(f"- {fl}" for fl in combined_flags)
    else:
        review_flags_block = "- 无异常复核信号。" if is_zh else "- No automated or qualitative review flags raised."

    oral_qs = eval_data.get("oral_check_questions") or []
    if oral_qs:
        oral_check_block = "\n".join(f"{i}. {q}" for i, q in enumerate(oral_qs, 1))
    else:
        oral_check_block = (
            "1. *(高置信度通过，如抽检可随机选取任一核心决策轮次请学生口头复述依据。)*"
            if is_zh
            else "1. *(High-confidence pass; optional spot-check on any core decision turn.)*"
        )

    strengths = eval_data.get("student_strengths") or []
    if strengths:
        strengths_block = "\n".join(f"- {s}" for s in strengths)
    else:
        strengths_block = "- 请参见上方评分证据。" if is_zh else "- See dimension evidence above."

    tips = eval_data.get("coaching_tips") or []
    tips_block = "\n".join(f"{i}. {t}" for i, t in enumerate(tips, 1))

    def fmt_turns(tlist: List[str]) -> str:
        return ", ".join(tlist) if tlist else ("无" if is_zh else "None")

    replacements = {
        "student_or_group": str(eval_data.get("student_or_group") or (", ".join(meta.get("presenters") or []) or "Anonymous")),
        "course_and_assignment": str(eval_data.get("course_and_assignment") or meta.get("course") or meta.get("title") or "N/A"),
        "task_profile_label": profile_labels[computed["task_profile"]],
        "file_name": str(meta.get("file_name") or eval_data.get("file_name") or "N/A"),
        "portfolio_mode": str(meta.get("portfolio_mode") or "single_session"),
        "schema_detected": str(meta.get("schema_detected") or "unknown"),
        "evaluation_date": str(eval_data.get("evaluation_date") or date.today().isoformat()),
        "review_status": review_status,
        "icap_confidence": f"{computed['icap_confidence']:.2f}",
        "overall_confidence": f"{computed['overall_confidence']:.2f}",
        "observed_score": f"{computed['observed_score']:.1f}",
        "grade_display": grade_display,
        "icap_level": str(eval_data["icap_level"]),
        "collaboration_mode": str(eval_data["collaboration_mode"]),
        "executive_summary": str(eval_data["executive_summary"]),
        "unique_substantive_user_turns": str(m.get("unique_substantive_user_turns", computed["on_task_count"] + len(computed["off_topic_turns"]))),
        "raw_user_turns": str(m.get("raw_user_turns", "N/A")),
        "duplicate_user_turns": str(m.get("duplicate_user_turns", 0)),
        "export_meta_turns": str(m.get("export_meta_turns", 0)),
        "on_task_turns_count": str(computed["on_task_count"]),
        "off_topic_turns_count": str(len(computed["off_topic_turns"])),
        "assistant_messages": str(m.get("assistant_messages", "N/A")),
        "total_tool_calls": str(m.get("total_tool_calls", 0)),
        "tool_calls_per_substantive_turn": str(m.get("tool_calls_per_substantive_turn", 0)),
        "total_test_runs": str(m.get("total_test_runs", 0)),
        "total_tool_errors": str(m.get("total_tool_errors", 0)),
        "user_chars_substantive": str(m.get("user_chars_substantive", "N/A")),
        "human_char_share_pct": str(round(float(m.get("human_char_share", 0.0)) * 100.0, 2)),
        "assistant_chars": str(m.get("assistant_chars", "N/A")),
        "len_min": str(m.get("user_prompt_len_min", "N/A")),
        "len_median": str(m.get("user_prompt_len_median", "N/A")),
        "len_max": str(m.get("user_prompt_len_max", "N/A")),
        "pacing_summary": pacing_summary,
        "artifact_summary": artifact_summary,
        "off_topic_metrics_note": off_topic_metrics_note,
        "session_manifest_block": manifest_block,
        "cnt_framing": str(ist["task_framing"]["count"]),
        "pct_framing": f"{ist['task_framing']['pct']:.1f}%",
        "turns_framing": fmt_turns(ist["task_framing"]["turns"]),
        "cnt_concept": str(ist["conceptual_inquiry"]["count"]),
        "pct_concept": f"{ist['conceptual_inquiry']['pct']:.1f}%",
        "turns_concept": fmt_turns(ist["conceptual_inquiry"]["turns"]),
        "cnt_draft": str(ist["drafting_co_creation"]["count"]),
        "pct_draft": f"{ist['drafting_co_creation']['pct']:.1f}%",
        "turns_draft": fmt_turns(ist["drafting_co_creation"]["turns"]),
        "cnt_verify": str(ist["verification_critique"]["count"]),
        "pct_verify": f"{ist['verification_critique']['pct']:.1f}%",
        "turns_verify": fmt_turns(ist["verification_critique"]["turns"]),
        "cnt_delegate": str(ist["direct_delegation"]["count"]),
        "pct_delegate": f"{ist['direct_delegation']['pct']:.1f}%",
        "turns_delegate": fmt_turns(ist["direct_delegation"]["turns"]),
        "cnt_continue": str(ist["mechanical_continuation"]["count"]),
        "pct_continue": f"{ist['mechanical_continuation']['pct']:.1f}%",
        "turns_continue": fmt_turns(ist["mechanical_continuation"]["turns"]),
        "off_topic_note": off_topic_note,
        "d5_weight_note": d5_weight_note,
        "d1_weight_pct": f"{round_half_up(w['d1'] * 100.0, 1):.1f}%",
        "d2_weight_pct": f"{round_half_up(w['d2'] * 100.0, 1):.1f}%",
        "d3_weight_pct": f"{round_half_up(w['d3'] * 100.0, 1):.1f}%",
        "d4_weight_pct": f"{round_half_up(w['d4'] * 100.0, 1):.1f}%",
        "d5_weight_pct": f"{round_half_up(w['d5'] * 100.0, 1):.1f}%" if computed["d5_present"] else "N/A",
        "d1_score": f"{float(dims['d1']['score']):.1f}",
        "d2_score": f"{float(dims['d2']['score']):.1f}",
        "d3_score": f"{float(dims['d3']['score']):.1f}",
        "d4_score": f"{float(dims['d4']['score']):.1f}",
        "d5_score": d5_score_str,
        "d5_score_display": d5_score_display,
        "d1_weighted": f"{dw['d1']:.2f}",
        "d2_weighted": f"{dw['d2']:.2f}",
        "d3_weighted": f"{dw['d3']:.2f}",
        "d4_weighted": f"{dw['d4']:.2f}",
        "d5_weighted": d5_weighted_str,
        "d1_evidence": str(dims["d1"]["evidence"]),
        "d2_evidence": str(dims["d2"]["evidence"]),
        "d3_evidence": str(dims["d3"]["evidence"]),
        "d4_evidence": str(dims["d4"]["evidence"]),
        "d5_evidence": str(dims["d5"].get("evidence") or ("N/A" if not computed["d5_present"] else "")),
        "d1_commentary": str(dims["d1"]["commentary"]),
        "d2_commentary": str(dims["d2"]["commentary"]),
        "d3_commentary": str(dims["d3"]["commentary"]),
        "d4_commentary": str(dims["d4"]["commentary"]),
        "d5_commentary": str(dims["d5"]["commentary"]),
        "score_status_tag": score_status_tag,
        "review_flags_block": review_flags_block,
        "oral_check_block": oral_check_block,
        "student_strengths_block": strengths_block,
        "coaching_tips_block": tips_block,
    }

    rendered = tpl
    for k, v in replacements.items():
        rendered = rendered.replace("{{" + k + "}}", _strip_em_dashes(v))
    # Collapse triple blank lines left by optional empty blocks
    while "\n\n\n" in rendered:
        rendered = rendered.replace("\n\n\n", "\n\n")
    return rendered


def cmd_render(args: argparse.Namespace) -> None:
    eval_path = Path(args.eval).resolve()
    eval_data = json.loads(eval_path.read_text(encoding="utf-8"))
    stats_data = None
    if args.stats:
        stats_path = Path(args.stats).resolve()
        stats_data = json.loads(stats_path.read_text(encoding="utf-8"))

    computed = validate_and_compute(eval_data, stats_data)

    lang = args.lang
    if lang == "auto":
        lang = (stats_data or {}).get("metadata", {}).get("detected_language") or eval_data.get("report_language") or "en"
    if lang not in ("en", "zh"):
        lang = "en"

    md = render_markdown(eval_data, stats_data, computed, lang)
    out_path = Path(args.out).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(md, encoding="utf-8")

    print(
        json.dumps(
            {
                "status": "ok",
                "output_md": str(out_path),
                "language": lang,
                "observed_score": computed["observed_score"],
                "final_grade": computed["final_grade"],
                "provisional": computed["provisional"],
                "d5_present": computed["d5_present"],
                "on_task_turns": computed["on_task_count"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )


def cmd_summarize(args: argparse.Namespace) -> None:
    src_dir = Path(args.input_dir).resolve()
    eval_files = sorted(src_dir.rglob("*_eval.json"))
    if not eval_files:
        print(f"Error: no *_eval.json files found under {src_dir}", file=sys.stderr)
        sys.exit(1)

    rows: List[Dict[str, Any]] = []
    detected_langs: List[str] = []
    for ef in eval_files:
        eval_data = json.loads(ef.read_text(encoding="utf-8"))
        stem = ef.name[: -len("_eval.json")]
        sf = ef.parent / f"{stem}_stats.json"
        stats_data = json.loads(sf.read_text(encoding="utf-8")) if sf.is_file() else None
        if stats_data and stats_data.get("metadata", {}).get("detected_language"):
            detected_langs.append(str(stats_data["metadata"]["detected_language"]))
        elif eval_data.get("report_language"):
            detected_langs.append(str(eval_data["report_language"]))
        computed = validate_and_compute(eval_data, stats_data)
        dims = eval_data["dimensions"]
        m = (stats_data or {}).get("objective_metrics") or {}
        rows.append({
            "stem": stem,
            "student_or_group": eval_data.get("student_or_group") or stem,
            "course_and_assignment": eval_data.get("course_and_assignment") or "",
            "task_profile": computed["task_profile"],
            "observed_score": computed["observed_score"],
            "final_grade": computed["final_grade"],
            "provisional": computed["provisional"],
            "icap_level": eval_data["icap_level"],
            "collaboration_mode": eval_data["collaboration_mode"],
            "d1": dims["d1"]["score"],
            "d2": dims["d2"]["score"],
            "d3": dims["d3"]["score"],
            "d4": dims["d4"]["score"],
            "d5": dims["d5"]["score"] if computed["d5_present"] else "N/A",
            "icap_confidence": computed["icap_confidence"],
            "overall_confidence": computed["overall_confidence"],
            "on_task_turns": computed["on_task_count"],
            "total_tool_calls": m.get("total_tool_calls", 0),
        })

    out_dir = Path(args.out_dir).resolve() if args.out_dir else src_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    csv_path = out_dir / "class_summary.csv"
    md_path = out_dir / "class_summary.md"

    fieldnames = list(rows[0].keys())
    with open(csv_path, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    scores = [float(r["observed_score"]) for r in rows]
    icap_dist = Counter(r["icap_level"] for r in rows)
    mode_dist = Counter(r["collaboration_mode"] for r in rows)
    flagged = [r for r in rows if r["provisional"]]

    lang = getattr(args, "lang", "auto")
    if lang == "auto":
        lang = Counter(detected_langs).most_common(1)[0][0] if detected_langs else "en"
    is_zh = lang == "zh"

    mean_sc = round_half_up(statistics.mean(scores), 1)
    med_sc = round_half_up(statistics.median(scores), 1)

    if is_zh:
        md_lines = [
            "# 班级 AI 协作过程档案汇总",
            "",
            f"- **评估份数**：{len(rows)}",
            f"- **过程观测分（均值 / 中位数 / 最低 / 最高）**：{mean_sc:.1f} / {med_sc:.1f} / {min(scores):.1f} / {max(scores):.1f}",
            f"- **待教师复核（PROVISIONAL）**：{len(flagged)} / {len(rows)}",
            f"- **ICAP 分布**：{', '.join(f'{k}: {v}' for k, v in icap_dist.most_common())}",
            f"- **协作模式分布**：{', '.join(f'{k}: {v}' for k, v in mode_dist.most_common())}",
            "",
            "## 学生 / 小组总览",
            "",
            "| 学生 / 小组 | 模式 | 观测分 | 等第 / 状态 | ICAP | 协作模式 | D1 | D2 | D3 | D4 | D5 | 有效轮次 |",
            "| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |",
        ]
    else:
        md_lines = [
            "# Class AI Process Portfolio Summary",
            "",
            f"- **Total Portfolios**: {len(rows)}",
            f"- **Observed Score (Mean / Median / Min / Max)**: {mean_sc:.1f} / {med_sc:.1f} / {min(scores):.1f} / {max(scores):.1f}",
            f"- **Flagged for Manual Review (PROVISIONAL)**: {len(flagged)} / {len(rows)}",
            f"- **ICAP Distribution**: {', '.join(f'{k}: {v}' for k, v in icap_dist.most_common())}",
            f"- **Collaboration Mode Distribution**: {', '.join(f'{k}: {v}' for k, v in mode_dist.most_common())}",
            "",
            "## Student Roster",
            "",
            "| Student / Group | Profile | Observed | Grade / Status | ICAP | Mode | D1 | D2 | D3 | D4 | D5 | Turns |",
            "| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |",
        ]
    for r in sorted(rows, key=lambda x: (-float(x["observed_score"]), str(x["student_or_group"]))):
        md_lines.append(
            f"| {r['student_or_group']} | `{r['task_profile']}` | {r['observed_score']:.1f} | {r['final_grade']} | "
            f"{r['icap_level']} | {r['collaboration_mode']} | {r['d1']} | {r['d2']} | {r['d3']} | {r['d4']} | {r['d5']} | {r['on_task_turns']} |"
        )

    if flagged:
        md_lines.extend(["", "## 重点复核队列（人工复核 / 口头验真）" if is_zh else "## Priority Queue: Manual Review / Oral Check", ""])
        for r in flagged:
            if is_zh:
                md_lines.append(
                    f"- **{r['student_or_group']}**（观测分：{r['observed_score']:.1f}，ICAP 置信度：{r['icap_confidence']:.2f}，总评置信度：{r['overall_confidence']:.2f}）"
                )
            else:
                md_lines.append(
                    f"- **{r['student_or_group']}** (Observed: {r['observed_score']:.1f}, ICAP conf: {r['icap_confidence']:.2f}, Overall conf: {r['overall_confidence']:.2f})"
                )

    md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    print(
        json.dumps(
            {
                "status": "ok",
                "language": "zh" if is_zh else "en",
                "portfolios": len(rows),
                "provisional_count": len(flagged),
                "class_summary_csv": str(csv_path),
                "class_summary_md": str(md_path),
            },
            ensure_ascii=False,
            indent=2,
        )
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate eval.json, render bilingual reports, and aggregate class summaries.")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_ren = sub.add_parser("render", help="Validate one eval.json and render Markdown report.")
    p_ren.add_argument("--eval", required=True, help="Path to <stem>_eval.json")
    p_ren.add_argument("--stats", default=None, help="Path to <stem>_stats.json for 1-to-1 turn validation and objective metrics")
    p_ren.add_argument("--out", required=True, help="Output Markdown path (<stem>_evaluation.md)")
    p_ren.add_argument("--lang", default="auto", choices=["auto", "en", "zh"], help="Report language (default: auto)")
    p_ren.set_defaults(func=cmd_render)

    p_sum = sub.add_parser("summarize", help="Aggregate all *_eval.json files in a directory into class_summary.csv and .md.")
    p_sum.add_argument("input_dir", help="Directory containing *_eval.json files")
    p_sum.add_argument("--out-dir", default=None, help="Output directory (default: input_dir)")
    p_sum.add_argument("--lang", default="auto", choices=["auto", "en", "zh"], help="Summary report language (default: auto)")
    p_sum.set_defaults(func=cmd_summarize)

    args = parser.parse_args()
    try:
        args.func(args)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
