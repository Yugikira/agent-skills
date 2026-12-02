---
name: evaluate-ai-session
description: Parse student AI process portfolios (.jsonl/.json from AGY, Claude Code, Codex, Pi, or web exports) with zero-token scripts, evaluate cognitive engagement and human-AI collaboration, and render validated bilingual (en/zh) reports or class summaries.
---

# evaluate-ai-session

Evaluate a student or group AI process portfolio (one or more session logs, plus optional assignment prompt, final deliverables, and reflection memo) strictly from human cognitive contribution, discernment, and agency.

## Workflow

### Step 1: Parse and Compact with Zero-Token Extraction

Never read raw `.jsonl` or `.json` logs directly into context before running [scripts/parse_session.py](scripts/parse_session.py). Raw agent logs contain hundreds of tool calls, tool-result payloads, and replayed prompts that waste context and distort turn counts.

```sh
python scripts/parse_session.py <log_or_dir>... --out-dir <out_dir> \
  [--deliverables <file_or_repo>...] \
  [--reflection <reflection_file>] \
  [--assignment <assignment_file>] \
  [--harness auto|agy|claude_code|codex|pi|workbuddy|dsh|chatgpt|claude_web|generic]
```

Passing multiple paths or a directory in one command stitches them into **one student or group portfolio**. For batch grading multiple students, run `parse_session.py` once per student or group. Done when each run exits `0`, prints `"status": "ok"`, and writes `<stem>_stats.json` and `<stem>_digest.md`.

Read `<stem>_digest.md` (and `<stem>_stats.json` if needed) for all evaluation steps. Whenever a turn looks pivotal (suspected AI hallucination, disputed calculation, or critical pushback), inspect it in full on demand without loading the whole raw log:

```sh
python scripts/parse_session.py <log_or_dir>... --expand-turn <TURN_ID>
```

### Step 2: Load the Rubric and Schema

Before assigning any label or score, read:

- [references/scoring-rubric.md](references/scoring-rubric.md): task profiles (`learning_inquiry` vs. `production_agentic`), 4+1 dimension anchors, 0.2-step calibration rules, ICAP/4D/StudyChat diagnostics, and `PROVISIONAL` gate criteria.
- [references/eval-schema.md](references/eval-schema.md): exact JSON contract for `<stem>_eval.json`.

### Step 3: Conduct Evidence-Backed Qualitative Evaluation

Evaluate strictly from **what the student contributed**, never from how polished the AI's responses look. Cite turn IDs (`U4`, `S1-U12`) and brief verbatim snippets from student messages for every dimension.

1. **Select Task Profile**: Confirm or override `suggested_task_profile` (`learning_inquiry` vs. `production_agentic`) based on the assignment prompt and actual student workflow.
2. **Isolate Off-Topic Turns**: Separate cross-course or unrelated turns into `off_topic_turns` so they neither inflate nor penalize the target assignment.
3. **Classify Every On-Task Turn**: Assign each remaining substantive turn to exactly one of the 6 StudyChat-adapted intents in `turn_intents`.
4. **Assign Standalone Diagnostics**: Assign thread-level `icap_level`, `collaboration_mode`, `icap_confidence`, and `overall_confidence`.
5. **Score Dimensions (1.0 to 5.0 in 0.2 steps)**:
   - Score `d1` through `d4` using the integer anchors and 0.2-step modifiers in [references/scoring-rubric.md](references/scoring-rubric.md).
   - Score `d5` only when final deliverables, verifiable edit trails (`files_edited_in_log` / `user_edited_files` / `git log`), or cross-checked reflection claims exist; otherwise set `d5.score` to `null` so weights re-normalize cleanly across `d1` to `d4`.
   - Never credit uncorroborated claims in a student reflection memo at face value; verify against logs/deliverables or convert into an oral-check question.
   - Respect the text-extraction caveat on `.pptx`/`.docx`: do not penalize or over-claim visual/layout polish that text extraction cannot see.
6. **Apply the `PROVISIONAL` Review Gate**: Set `incomplete_evidence: true` or `manual_review_required: true` (and supply 1 to 3 targeted `oral_check_questions`) whenever confidence is below `0.90`, an upstream thinking session appears missing, or critical turns are truncated. Frame all flags neutrally; never accuse a student of misconduct from log heuristics alone.

Write the structured result to `<out_dir>/<stem>_eval.json`.

### Step 4: Validate and Render the Report (No LLM Mental Math)

Never hand-calculate weighted totals, intent counts, or grade bands. Run [scripts/render_report.py](scripts/render_report.py) to validate 0.2-step scores, verify 1-to-1 turn coverage, compute exact totals, enforce the `PROVISIONAL` gate, and render the report using [assets/report-template-en.md](assets/report-template-en.md) or [assets/report-template-zh.md](assets/report-template-zh.md):

```sh
python scripts/render_report.py render \
  --stats <out_dir>/<stem>_stats.json \
  --eval <out_dir>/<stem>_eval.json \
  --out <out_dir>/<stem>_evaluation.md \
  --lang auto
```

Use `--lang en` or `--lang zh` to override auto-detected language. Done when the command exits `0` and prints `"status": "ok"`. If validation fails, fix `<stem>_eval.json` and re-run.

### Step 5: Aggregate Class Summaries (Batch Grading)

When grading multiple students or groups in one folder, run:

```sh
python scripts/render_report.py summarize <evals_dir> --out-dir <summary_dir>
```

Done when the command exits `0` and generates `class_summary.csv` and `class_summary.md`.

## Gotchas

- **Polished AI Output Illusion**: Elaborate AI outputs or high tool-call counts never imply high student cognition; score strictly from student prompts, pushback, and verified artifact changes.
- **Multi-Session Split Tasks**: Students often read and plan in one session and render code or slides in a second session. Always stitch all submitted logs for an assignment together; if only a downstream automation log was submitted with references to upstream files, mark `incomplete_evidence: true` (`PROVISIONAL`) instead of issuing a final failing letter grade.
- **Claude Code / Codex / AGY Noise**: Trust `parse_session.py`'s filtered substantive turn counts. Claude Code logs tool results under `type: "user"`, Codex injects environment/instruction blocks, and WorkBuddy replays identical prompts on resume.
