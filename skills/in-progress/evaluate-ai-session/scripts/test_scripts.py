#!/usr/bin/env python3
"""Unit tests for parse_session.py and render_report.py using synthetic fixtures."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS_DIR))

import parse_session as ps  # noqa: E402
import render_report as rr  # noqa: E402


def write_jsonl(path: Path, records: list[dict]) -> None:
    path.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in records) + "\n", encoding="utf-8")


def make_minimal_pptx(path: Path) -> None:
    slide1 = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<p:sld xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
        'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
        '<p:cSld><p:spTree><p:sp><p:txBody>'
        '<a:p><a:r><a:t>Materiality Principle Extension</a:t></a:r></a:p>'
        '<a:p><a:r><a:t>Fine ratio is below 0.5 percent of net income.</a:t></a:r></a:p>'
        '</p:txBody></p:sp></p:spTree></p:cSld></p:sld>'
    )
    notes1 = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<p:notes xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
        'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
        '<p:cSld><p:spTree><p:sp><p:txBody>'
        '<a:p><a:r><a:t>Explain why investors ignore immaterial fines.</a:t></a:r></a:p>'
        '</p:txBody></p:sp></p:spTree></p:cSld></p:notes>'
    )
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("ppt/slides/slide1.xml", slide1)
        zf.writestr("ppt/notesSlides/notesSlide1.xml", notes1)


def make_minimal_docx(path: Path) -> None:
    doc_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        '<w:body><w:p><w:r><w:t>Event study methodology requires market efficiency.</w:t></w:r></w:p></w:body>'
        '</w:document>'
    )
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("word/document.xml", doc_xml)


class TestParseSessionHarnesses(unittest.TestCase):
    def test_agy_transcript_auto_upgrades_to_full(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            compact = d / "transcript.jsonl"
            full = d / "transcript_full.jsonl"
            write_jsonl(
                compact,
                [
                    {
                        "step_index": 0,
                        "type": "USER_INPUT",
                        "source": "USER_EXPLICIT",
                        "created_at": "2026-12-01T10:00:00Z",
                        "content": "Truncated...",
                        "truncated_fields": ["content"],
                    },
                    {
                        "step_index": 1,
                        "type": "PLANNER_RESPONSE",
                        "source": "MODEL",
                        "created_at": "2026-12-01T10:00:05Z",
                        "model": "gemini-4",
                        "tool_calls": [
                            {"name": "read_file", "args": {"Path": "/repo/analysis.py"}},
                            {"name": "run_command", "args": {"CommandLine": "pytest -q"}},
                        ],
                    },
                    {
                        "step_index": 2,
                        "type": "GENERIC",
                        "source": "MODEL",
                        "created_at": "2026-12-01T10:00:08Z",
                        "content": "Command exited with code 1\nAssertionError: beta mismatch",
                    },
                    {
                        "step_index": 3,
                        "type": "PLANNER_RESPONSE",
                        "source": "MODEL",
                        "created_at": "2026-12-01T10:00:12Z",
                        "model": "gemini-4",
                        "content": "Tests failed on beta calculation. I will wait for your check.",
                    },
                ],
            )
            write_jsonl(
                full,
                [
                    {
                        "step_index": 0,
                        "type": "USER_INPUT",
                        "source": "USER_EXPLICIT",
                        "created_at": "2026-12-01T10:00:00Z",
                        "content": "<USER_REQUEST>\nWhy does the CAPM beta regression fail when we drop financial firms? Check analysis.py and run pytest.\n</USER_REQUEST>\n<ADDITIONAL_METADATA>\nThe current local time is: 2026-12-01T18:00:00+08:00.\n</ADDITIONAL_METADATA>",
                    },
                    {
                        "step_index": 1,
                        "type": "PLANNER_RESPONSE",
                        "source": "MODEL",
                        "created_at": "2026-12-01T10:00:05Z",
                        "model": "gemini-4",
                        "tool_calls": [
                            {"name": "read_file", "args": {"Path": "/repo/analysis.py"}},
                            {"name": "run_command", "args": {"CommandLine": "pytest -q"}},
                        ],
                    },
                    {
                        "step_index": 2,
                        "type": "GENERIC",
                        "source": "MODEL",
                        "created_at": "2026-12-01T10:00:08Z",
                        "content": "Command exited with code 1\nAssertionError: beta mismatch",
                    },
                    {
                        "step_index": 3,
                        "type": "PLANNER_RESPONSE",
                        "source": "MODEL",
                        "created_at": "2026-12-01T10:00:12Z",
                        "model": "gemini-4",
                        "content": "Tests failed on beta calculation. I will wait for your check.",
                    },
                ],
            )

            sess = ps.parse_single_session(compact)
            self.assertEqual(sess["schema_detected"], "agy_transcript")
            self.assertEqual(sess["model"], "gemini-4")
            analysis = ps.analyze_portfolio([sess])
            self.assertEqual(analysis["objective_metrics"]["unique_substantive_user_turns"], 1)
            self.assertIn("CAPM beta regression", analysis["turns"][0]["user_text"])
            self.assertNotIn("<ADDITIONAL_METADATA>", analysis["turns"][0]["user_text"])
            self.assertEqual(analysis["objective_metrics"]["total_tool_calls"], 2)
            self.assertEqual(analysis["objective_metrics"]["total_test_runs"], 1)
            self.assertEqual(analysis["objective_metrics"]["total_tool_errors"], 1)
            self.assertIn("Auto-upgraded", " ".join(analysis["review_flags"]))

    def test_claude_code_filters_tool_results_sidechain_and_meta(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "cc_session.jsonl"
            write_jsonl(
                p,
                [
                    {"type": "permission-mode", "sessionId": "s1", "permissionMode": "default"},
                    {
                        "type": "user",
                        "sessionId": "s1",
                        "uuid": "u1",
                        "parentUuid": None,
                        "isSidechain": False,
                        "timestamp": "2026-12-01T10:00:00Z",
                        "message": {"role": "user", "content": "Review model.py and do not fabricate data."},
                    },
                    {
                        "type": "assistant",
                        "sessionId": "s1",
                        "uuid": "a1",
                        "parentUuid": "u1",
                        "isSidechain": False,
                        "timestamp": "2026-12-01T10:00:03Z",
                        "message": {
                            "role": "assistant",
                            "model": "claude-sonnet-4",
                            "content": [
                                {"type": "thinking", "thinking": "Internal reasoning hidden"},
                                {"type": "tool_use", "name": "Edit", "input": {"file_path": "/src/model.py"}},
                            ],
                        },
                    },
                    # Tool result logged under type="user" -> must NOT count as student turn!
                    {
                        "type": "user",
                        "sessionId": "s1",
                        "uuid": "tr1",
                        "parentUuid": "a1",
                        "isSidechain": False,
                        "toolUseResult": {"stderr": ""},
                        "timestamp": "2026-12-01T10:00:04Z",
                        "message": {"role": "user", "content": [{"type": "tool_result", "content": "OK"}]},
                    },
                    # Sidechain user prompt -> must NOT count!
                    {
                        "type": "user",
                        "sessionId": "s1",
                        "uuid": "sc1",
                        "parentUuid": "a1",
                        "isSidechain": True,
                        "timestamp": "2026-12-01T10:00:05Z",
                        "message": {"role": "user", "content": "Subagent internal prompt"},
                    },
                    # Meta expansion -> must NOT count!
                    {
                        "type": "user",
                        "sessionId": "s1",
                        "uuid": "m1",
                        "parentUuid": "a1",
                        "isMeta": True,
                        "timestamp": "2026-12-01T10:00:06Z",
                        "message": {"role": "user", "content": "Slash command boilerplate"},
                    },
                    {
                        "type": "assistant",
                        "sessionId": "s1",
                        "uuid": "a2",
                        "parentUuid": "tr1",
                        "isSidechain": False,
                        "timestamp": "2026-12-01T10:00:10Z",
                        "message": {
                            "role": "assistant",
                            "model": "claude-sonnet-4",
                            "content": [{"type": "text", "text": "Updated model.py with clean validation."}],
                        },
                    },
                    {
                        "type": "user",
                        "sessionId": "s1",
                        "uuid": "u2",
                        "parentUuid": "a2",
                        "isSidechain": False,
                        "timestamp": "2026-12-01T10:02:10Z",
                        "message": {"role": "user", "content": "Wait, your standard error formula is wrong; why did you omit clustering?"},
                    },
                ],
            )
            sess = ps.parse_single_session(p)
            self.assertEqual(sess["schema_detected"], "claude_code_jsonl")
            analysis = ps.analyze_portfolio([sess])
            self.assertEqual(analysis["objective_metrics"]["unique_substantive_user_turns"], 2)
            self.assertEqual(analysis["objective_metrics"]["files_edited_in_log"], ["model.py"])
            self.assertIn("U2", analysis["heuristic_markers"]["pushback_or_critique"]["turns"])
            self.assertIn("U2", analysis["heuristic_markers"]["conceptual_question"]["turns"])

    def test_codex_filters_injected_context(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "rollout-2026.jsonl"
            write_jsonl(
                p,
                [
                    {"type": "session_meta", "timestamp": "2026-12-01T11:00:00Z", "payload": {"id": "c1", "model": "gpt-5-codex"}},
                    {
                        "type": "response_item",
                        "timestamp": "2026-12-01T11:00:01Z",
                        "payload": {
                            "type": "message",
                            "role": "user",
                            "content": [{"type": "input_text", "text": "<environment_context>\nOS: win\n</environment_context>"}],
                        },
                    },
                    {
                        "type": "event_msg",
                        "timestamp": "2026-12-01T11:00:05Z",
                        "payload": {"type": "user_message", "message": "Help me verify the DID regression in did.py."},
                    },
                    {
                        "type": "response_item",
                        "timestamp": "2026-12-01T11:00:07Z",
                        "payload": {"type": "function_call", "name": "shell_command", "arguments": "{\"command\": \"pytest\"}"},
                    },
                    {
                        "type": "response_item",
                        "timestamp": "2026-12-01T11:00:09Z",
                        "payload": {"type": "function_call_output", "output": "2 passed in 0.4s"},
                    },
                    {
                        "type": "response_item",
                        "timestamp": "2026-12-01T11:00:12Z",
                        "payload": {
                            "type": "message",
                            "role": "assistant",
                            "content": [{"type": "output_text", "text": "All 2 tests in did.py passed."}],
                        },
                    },
                ],
            )
            sess = ps.parse_single_session(p)
            self.assertEqual(sess["schema_detected"], "codex_jsonl")
            self.assertEqual(sess["model"], "gpt-5-codex")
            analysis = ps.analyze_portfolio([sess])
            self.assertEqual(analysis["objective_metrics"]["unique_substantive_user_turns"], 1)
            self.assertEqual(analysis["objective_metrics"]["total_test_runs"], 1)

    def test_pi_jsonl_and_multi_session_stitching_with_deliverables(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            s1_path = d / "pi_early.jsonl"
            s2_path = d / "wb_later.json"
            pptx_path = d / "final_slides.pptx"
            docx_path = d / "memo.docx"
            refl_path = d / "reflection.md"

            write_jsonl(
                s1_path,
                [
                    {"type": "session", "version": 3, "id": "p1", "timestamp": "2026-12-01T08:00:00Z", "cwd": "/work"},
                    {"type": "model_change", "modelId": "claude-opus-4", "timestamp": "2026-12-01T08:00:01Z"},
                    {
                        "type": "message",
                        "timestamp": "2026-12-01T08:01:00Z",
                        "message": {"role": "user", "content": "Explain why market efficiency matters in event studies."},
                    },
                    {
                        "type": "message",
                        "timestamp": "2026-12-01T08:01:20Z",
                        "message": {
                            "role": "assistant",
                            "content": [
                                {"type": "text", "text": "Event study methodology requires market efficiency so abnormal returns reflect new information."}
                            ],
                        },
                    },
                ],
            )
            s2_path.write_text(
                json.dumps(
                    {
                        "topic": "Slide Build",
                        "conversation": [
                            {"time": "2026-12-01T14:00:00Z", "role": "user", "text": "Build slides using my outline."},
                            {"time": "2026-12-01T14:00:00Z", "role": "user", "text": "Build slides using my outline."},
                            {"time": "2026-12-01T14:01:00Z", "role": "assistant", "text": "Slides built."},
                            {"time": "2026-12-01T14:05:00Z", "role": "user", "text": "Export this session as json for my professor"},
                        ],
                    }
                ),
                encoding="utf-8",
            )
            make_minimal_pptx(pptx_path)
            make_minimal_docx(docx_path)
            refl_path.write_text("Member A verified Table 3; Member B redesigned slide 4 layout.", encoding="utf-8")

            # Pass in reverse order to verify chronological stitching
            s_later = ps.parse_single_session(s2_path)
            s_early = ps.parse_single_session(s1_path)
            analysis = ps.analyze_portfolio([s_later, s_early], deliverable_paths=[pptx_path, docx_path], reflection_path=refl_path)
            self.assertEqual(analysis["metadata"]["portfolio_mode"], "multi_session")
            self.assertEqual(analysis["session_manifest"][0]["schema_detected"], "pi_jsonl")
            self.assertEqual(analysis["session_manifest"][1]["schema_detected"], "workbuddy_conversation")
            self.assertEqual(analysis["objective_metrics"]["unique_substantive_user_turns"], 2)
            self.assertEqual(analysis["objective_metrics"]["duplicate_user_turns"], 1)
            self.assertEqual(analysis["objective_metrics"]["export_meta_turns"], 1)
            self.assertEqual(analysis["turns"][0]["turn_id"], "S1-U1")
            self.assertEqual(len(analysis["deliverable_summaries"]), 2)
            self.assertIn("not audited by text extraction", analysis["deliverable_summaries"][0]["caveat"])
            # Expand turn check
            expanded = ps.render_expanded_turn(analysis, "S1-U1")
            self.assertIn("market efficiency", expanded)

    def test_workbuddy_truncated_json_args_resumed_replay_and_dsh_pwsh(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            wb = d / "wb.json"
            wb.write_text(
                json.dumps(
                    {
                        "topic": "Deck",
                        "conversation": [
                            {"time": "2026-12-01T10:00:00Z", "role": "user", "text": "Build slides"},
                            {
                                "time": "2026-12-01T10:00:05Z",
                                "role": "tool_call",
                                "tool": "Write",
                                "args": '{"file_path": "C:/work/build_deck.py", "content": "# truncated without closing brace',
                            },
                            {"time": "2026-12-01T10:00:10Z", "role": "assistant", "text": "Interrupted by user"},
                            # Duplicate replay that actually carries the completed delivery
                            {"time": "2026-12-01T10:05:00Z", "role": "user", "text": "Build slides"},
                            {"time": "2026-12-01T10:06:00Z", "role": "assistant", "text": "Finished 33-slide deck cleanly."},
                            # Unanswered user turn
                            {"time": "2026-12-01T10:07:00Z", "role": "user", "text": "Wait one more question"},
                        ],
                    }
                ),
                encoding="utf-8",
            )
            sess_wb = ps.parse_single_session(wb)
            an_wb = ps.analyze_portfolio([sess_wb])
            self.assertEqual(an_wb["objective_metrics"]["files_edited_in_log"], ["build_deck.py"])
            self.assertFalse(an_wb["metadata"]["has_d5_evidence"])
            digest_wb = ps.render_digest_md(an_wb)
            self.assertIn("--expand-turn U2", digest_wb)
            self.assertIn("no_assistant_reply", an_wb["turns"][2]["flags"])
            # Contiguous section headings (1, 2, 3, 4 - no jump to 8)
            self.assertIn("## 1. ", digest_wb)
            self.assertIn("## 2. ", digest_wb)
            self.assertIn("## 3. ", digest_wb)
            self.assertIn("## 4. ", digest_wb)
            self.assertNotIn("## 8. ", digest_wb)

            dsh = d / "dsh.json"
            dsh.write_text(
                json.dumps(
                    {
                        "kind": "dsh-dialogue-session",
                        "messages": [
                            {"time": "2026-12-01T11:00:00Z", "role": "user", "content": "Check files"},
                            {"time": "2026-12-01T11:00:10Z", "role": "assistant", "content": "Checked."},
                        ],
                        "tool_calls": [
                            {"time": "2026-12-01T11:00:12Z", "name": "pwsh", "arguments": '{"command": "pytest -q"}'},
                            {"time": "2026-12-01T11:00:15Z", "name": "write", "arguments": '{"file_path": "C:/work/notes.md"}'},
                        ],
                    }
                ),
                encoding="utf-8",
            )
            sess_dsh = ps.parse_single_session(dsh)
            an_dsh = ps.analyze_portfolio([sess_dsh])
            self.assertEqual(an_dsh["objective_metrics"]["files_edited_in_log"], ["notes.md"])
            self.assertEqual(an_dsh["objective_metrics"]["total_test_runs"], 1)
            self.assertIn("exec(1)", an_dsh["turns"][0]["tool_ledger"]["summary_line"])


class TestRenderReportValidationAndBatch(unittest.TestCase):
    def _sample_stats(self) -> dict:
        return {
            "metadata": {
                "portfolio_mode": "single_session",
                "file_name": "demo.jsonl",
                "schema_detected": "claude_code_jsonl",
                "detected_language": "en",
                "attached_deliverables": [],
                "user_edited_files": [],
                "has_reflection_memo": False,
            },
            "session_manifest": [],
            "objective_metrics": {
                "raw_user_turns": 2,
                "duplicate_user_turns": 0,
                "export_meta_turns": 0,
                "unique_substantive_user_turns": 2,
                "assistant_messages": 2,
                "total_tool_calls": 4,
                "tool_calls_per_substantive_turn": 2.0,
                "total_tool_errors": 0,
                "total_test_runs": 1,
                "files_edited_in_log": ["analysis.py"],
                "user_chars_substantive": 180,
                "assistant_chars": 900,
                "human_char_share": 0.1667,
                "user_prompt_len_min": 80,
                "user_prompt_len_median": 90.0,
                "user_prompt_len_max": 100,
            },
            "pacing": {"has_timestamps": False},
            "review_flags": [],
            "turns": [
                {"turn_id": "U1", "is_substantive": True},
                {"turn_id": "U2", "is_substantive": True},
            ],
        }

    def _sample_eval(self, **overrides: object) -> dict:
        base = {
            "student_or_group": "Student 01",
            "course_and_assignment": "Empirical Finance HW1",
            "task_profile": "production_agentic",
            "icap_level": "Constructive",
            "collaboration_mode": "Agency",
            "icap_confidence": 0.92,
            "overall_confidence": 0.91,
            "incomplete_evidence": False,
            "manual_review_required": False,
            "executive_summary": "Clear framing and verification.",
            "off_topic_turns": [],
            "turn_intents": {"U1": "task_framing", "U2": "verification_critique"},
            "dimensions": {
                "d1": {"score": 4.4, "evidence": "U1 spec", "commentary": "Clear U1 spec."},
                "d2": {"score": 4.0, "evidence": "U2 reasoning", "commentary": "Solid U2 reasoning."},
                "d3": {"score": 4.6, "evidence": "U2 bug catch", "commentary": "Caught regression bug."},
                "d4": {"score": 4.2, "evidence": "2-turn loop", "commentary": "Focused steering."},
                "d5": {"score": None, "evidence": "N/A", "commentary": "No deliverable attached; re-normalized."},
            },
            "review_flags": [],
            "oral_check_questions": [],
            "student_strengths": ["Caught regression bug in U2."],
            "coaching_tips": ["Attach final report next time."],
        }
        base.update(overrides)
        return base

    def test_step_score_validation_and_renormalization(self) -> None:
        stats = self._sample_stats()
        ev = self._sample_eval()
        comp = rr.validate_and_compute(ev, stats)
        # production_agentic without D5: weights 0.3125, 0.1875, 0.375, 0.125
        expected = round((4.4 * 0.3125 + 4.0 * 0.1875 + 4.6 * 0.375 + 4.2 * 0.125) * 20.0, 1)
        self.assertEqual(comp["observed_score"], expected)
        self.assertEqual(comp["final_grade"], "B")
        self.assertFalse(comp["d5_present"])

        # Reject non-0.2 step score (4.3)
        bad_ev = self._sample_eval()
        bad_ev["dimensions"]["d1"]["score"] = 4.3
        with self.assertRaises(ValueError):
            rr.validate_and_compute(bad_ev, stats)

        # Reject missing substantive turn
        missing_turn_ev = self._sample_eval(turn_intents={"U1": "task_framing"})
        with self.assertRaises(ValueError):
            rr.validate_and_compute(missing_turn_ev, stats)

    def test_provisional_gate_and_bilingual_rendering_no_em_dash(self) -> None:
        stats = self._sample_stats()
        stats["review_flag_items"] = [
            {
                "code": "export_meta_excluded",
                "en": "Excluded 1 export meta-command(s) (U3).",
                "zh": "已剔除 1 条会话导出指令（U3）。",
            }
        ]
        ev = self._sample_eval(
            icap_confidence=0.72,
            overall_confidence=0.70,
            incomplete_evidence=False,
            manual_review_required=True,
            off_topic_turns=["U2"],
            off_topic_reason="Unrelated course.",
            turn_intents={"U1": "task_framing"},
            oral_check_questions=["Explain why you clustered standard errors by firm in U1."],
        )
        comp = rr.validate_and_compute(ev, stats)
        self.assertTrue(comp["provisional"])
        self.assertEqual(comp["final_grade"], "PROVISIONAL")

        md_en = rr.render_markdown(ev, stats, comp, "en")
        md_zh = rr.render_markdown(ev, stats, comp, "zh")
        for md in (md_en, md_zh):
            self.assertNotIn("\u2014", md)
            self.assertNotIn("{{", md)
        # Half-up weight check (31.25% -> 31.3%) and 2-decimal weighted points
        self.assertIn("31.3%", md_en)
        self.assertIn("31.3%", md_zh)
        # Localized zh flag without English leakage
        self.assertIn("已剔除 1 条会话导出指令", md_zh)
        self.assertNotIn("Excluded 1 export", md_zh)
        # Off-topic footnote present & AI file writes excluded from human artifacts row
        self.assertIn("prior to off-topic isolation", md_en)
        self.assertIn("跨课/离题轮次", md_zh)
        self.assertIn("None attached", md_en)
        # Non-incomplete PROVISIONAL subtitle does not claim missing upstream logs
        self.assertNotIn("补交上游日志", md_zh)

    def test_batch_summarize_cli(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            stats = self._sample_stats()
            ev1 = self._sample_eval(student_or_group="Alice")
            ev2 = self._sample_eval(
                student_or_group="Bob",
                icap_confidence=0.65,
                incomplete_evidence=True,
                oral_check_questions=["Walk me through U1."],
            )
            (d / "alice_stats.json").write_text(json.dumps(stats), encoding="utf-8")
            (d / "alice_eval.json").write_text(json.dumps(ev1), encoding="utf-8")
            (d / "bob_stats.json").write_text(json.dumps(stats), encoding="utf-8")
            (d / "bob_eval.json").write_text(json.dumps(ev2), encoding="utf-8")

            res = subprocess.run(
                [sys.executable, str(SCRIPTS_DIR / "render_report.py"), "summarize", str(d)],
                capture_output=True,
                text=True,
                check=True,
            )
            out = json.loads(res.stdout)
            self.assertEqual(out["status"], "ok")
            self.assertEqual(out["portfolios"], 2)
            self.assertEqual(out["provisional_count"], 1)
            self.assertTrue((d / "class_summary.csv").is_file())
            self.assertTrue((d / "class_summary.md").is_file())


if __name__ == "__main__":
    unittest.main()
