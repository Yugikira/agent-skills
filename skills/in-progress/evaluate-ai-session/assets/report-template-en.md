# Student AI Process Portfolio Evaluation Report

- **Student / Group**: {{student_or_group}}
- **Course & Assignment**: {{course_and_assignment}}
- **Task Profile**: `{{task_profile_label}}`
- **Analyzed Input**: `{{file_name}}` (mode: `{{portfolio_mode}}`, detected harness: `{{schema_detected}}`)
- **Evaluation Date**: {{evaluation_date}}
- **Review Status**: **{{review_status}}** (ICAP Confidence: `{{icap_confidence}}` | Overall Confidence: `{{overall_confidence}}`)

---

## Part A: Instructor Assessment & Verification

### 1. Executive Summary

- **Observed Process Score**: **{{observed_score}} / 100** ({{grade_display}})
- **Thread-Level ICAP Diagnostic**: **{{icap_level}}**
- **AI-Human Collaboration Mode**: **{{collaboration_mode}}**
- **Executive Summary**: {{executive_summary}}

### 2. Objective Interaction Metrics (Zero-Token Script Extraction)

| Metric | Value | Notes |
| :--- | :--- | :--- |
| Substantive Unique User Turns | {{unique_substantive_user_turns}} | Raw: {{raw_user_turns}}, duplicates removed: {{duplicate_user_turns}}, export commands removed: {{export_meta_turns}} |
| On-Task / Off-Topic Turns | {{on_task_turns_count}} / {{off_topic_turns_count}} | Off-topic turns excluded from cognitive scoring |
| Assistant Replies / Tool Calls | {{assistant_messages}} / {{total_tool_calls}} | {{tool_calls_per_substantive_turn}} tool calls/turn (test/check runs: {{total_test_runs}}, tool errors: {{total_tool_errors}}) |
| Human Input Chars / Share | {{user_chars_substantive}} ({{human_char_share_pct}}%) | Assistant output: {{assistant_chars}} chars |
| Prompt Length (min / median / max) | {{len_min}} / {{len_median}} / {{len_max}} chars | Information density across substantive prompts |
| Pacing & Active Sessions | {{pacing_summary}} | Sessions split by >30 min inactivity gap |
| Artifacts & Offline Signals | {{artifact_summary}} | Attached deliverables, log edits, or reflection memo |

{{off_topic_metrics_note}}

{{session_manifest_block}}

### 3. Turn-Level Intent Distribution (On-Task Substantive Turns Only)

| Intent Category (StudyChat-Adapted) | Turns | Share | Turn IDs |
| :--- | :--- | :--- | :--- |
| Task Framing & Constraints | {{cnt_framing}} | {{pct_framing}} | {{turns_framing}} |
| Conceptual / Principle Inquiry | {{cnt_concept}} | {{pct_concept}} | {{turns_concept}} |
| Drafting & Co-Creation | {{cnt_draft}} | {{pct_draft}} | {{turns_draft}} |
| Verification & Critique | {{cnt_verify}} | {{pct_verify}} | {{turns_verify}} |
| Direct Delegation / Generation | {{cnt_delegate}} | {{pct_delegate}} | {{turns_delegate}} |
| Mechanical Continuation | {{cnt_continue}} | {{pct_continue}} | {{turns_continue}} |
| **Total On-Task Turns** | **{{on_task_turns_count}}** | **100.0%** | - |

{{off_topic_note}}

### 4. Process Portfolio Scorecard (1.0 to 5.0 in 0.2 Steps)

{{d5_weight_note}}

| Dimension | Effective Weight | Score (1.0-5.0) | Weighted Points | Key Turn / Artifact Evidence |
| :--- | :--- | :--- | :--- | :--- |
| 1. Problem Framing & Specification | {{d1_weight_pct}} | {{d1_score}} | {{d1_weighted}} | {{d1_evidence}} |
| 2. Cognitive Contribution & Reasoning | {{d2_weight_pct}} | {{d2_score}} | {{d2_weighted}} | {{d2_evidence}} |
| 3. Critical Discernment & Verification | {{d3_weight_pct}} | {{d3_score}} | {{d3_weighted}} | {{d3_evidence}} |
| 4. Iterative Steering & Uptake | {{d4_weight_pct}} | {{d4_score}} | {{d4_weighted}} | {{d4_evidence}} |
| 5. Human Ownership & Artifact Synthesis | {{d5_weight_pct}} | {{d5_score}} | {{d5_weighted}} | {{d5_evidence}} |
| **Total** | **100.0%** | - | **{{observed_score}}** | **{{score_status_tag}}** |

#### Dimension-by-Dimension Evidence Commentary

- **Problem Framing & Specification ({{d1_score}}/5.0)**: {{d1_commentary}}
- **Cognitive Contribution & Reasoning ({{d2_score}}/5.0; ICAP: {{icap_level}})**: {{d2_commentary}}
- **Critical Discernment & Verification ({{d3_score}}/5.0)**: {{d3_commentary}}
- **Iterative Steering & Uptake ({{d4_score}}/5.0)**: {{d4_commentary}}
- **Human Ownership & Artifact Synthesis ({{d5_score_display}})**: {{d5_commentary}}

### 5. Advisory Signals & Instructor Verification Prompts

{{review_flags_block}}

#### Suggested Oral-Check Questions (3-Minute Verification)

{{oral_check_block}}

---

## Part B: Student-Facing Coaching Feedback

*(This section can be shared directly with the student or group.)*

### Strengths Observed

{{student_strengths_block}}

### Actionable Next Steps

{{coaching_tips_block}}
