## What it does

`evaluate-ai-session` grades student or group AI process portfolios strictly from human cognitive contribution, critical discernment, and agency rather than AI output polish. It pairs two zero-token Python stdlib scripts (`scripts/parse_session.py` for multi-harness `.jsonl`/`.json` parsing, multi-session stitching, and `.pptx`/`.docx`/code deliverable extraction; `scripts/render_report.py` for deterministic 0.2-step scoring, conditional D5 re-normalization, `PROVISIONAL` review gating, bilingual `en`/`zh` rendering, and batch class summaries) with an evidence-backed 4+1 rubric integrating Conversational ICAP, Anthropic 4D AI Fluency, and StudyChat intent coding.

## When to reach for it

Reach for it automatically (model-invoked) or with `/evaluate-ai-session` when grading coursework AI collaboration logs from AGY, Claude Code, Codex, Pi, WorkBuddy, or web chat exports, especially when you want to separate genuine student reasoning and verification from passive cognitive offloading or unverified mega-prompts.

## Common questions

**Why does it require running `parse_session.py` before reading logs?**
Raw agent `.jsonl` and `.json` logs contain hundreds of tool calls, tool results logged under `type: "user"`, and replayed prompts that burn context and inflate turn counts. Zero-token compaction preserves 100% of unique substantive student prompts while letting you inspect pivotal turns in full via `--expand-turn <TURN_ID>`.

**How does it handle missing deliverables or short downstream logs?**
When no final deliverable, edit trail, or reflection memo is attached, Dimension 5 (`Human Ownership`) is set to `null` and weights re-normalize deterministically across D1 to D4. When confidence drops below `0.90` or upstream thinking sessions appear missing, the report withholds a final letter grade (`PROVISIONAL`) and generates targeted oral-check questions.

**How do I deploy it to a grading workspace?**
Run `python3 scripts/install_skills.py install --skills evaluate-ai-session --workspace <grading-dir>` (use `python` on Windows).

## It's working if

- Every raw `.jsonl`/`.json` log is compacted through `scripts/parse_session.py` before qualitative evaluation, with off-topic turns cleanly isolated.
- Every dimension judgment cites specific turn IDs and brief verbatim student quotes, and uncorroborated reflection claims become oral-check questions rather than automatic points.
- `scripts/render_report.py` validates 0.2-step scores and 1-to-1 turn coverage with zero mental-math discrepancies and renders clean `en` or `zh` reports plus `class_summary.md` and `class_summary.csv`.
