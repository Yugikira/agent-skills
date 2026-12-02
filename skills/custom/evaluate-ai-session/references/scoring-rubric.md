# Student AI Process Portfolio Scoring Rubric

This rubric integrates three empirical frameworks to evaluate human cognitive contribution, critical discernment, and agency in AI-assisted coursework:

- **Conversational ICAP Framework** (Zhuang, Bakharia, Gasevic, & Khosravi, 2026): thread-level cognitive engagement coding grounded strictly in student contributions and cross-turn uptake, paired with a `0.90` confidence human-review gate.
- **Anthropic 4D AI Fluency & AI Fluency Index** (2025-2026): Delegation, Description, Discernment, and Diligence, including the empirical **Artifact Effect** (when AI produces polished artifacts, human fact-checking, reasoning critique, and missing-context detection drop sharply) and the distinction between **Automation**, **Augmentation**, and **Agency**.
- **StudyChat Dialogue Act Taxonomy** (McNichols, Ikram, & Lan, LAK 2026) and **AI Prompt Writing Rubric** (Inan, Cengizhan, & Kenan, TOJET 2026): turn-level intent breakdown linking conceptual inquiry and verification to independent exam performance, while flagging unverified delegation.

---

## 1. Core Assessment Principles

1. **Strip AI Polish; Judge Strictly by Human Contribution**: Never credit the AI's fluency, length, or tool execution count to the student. Evaluate from the student's prompts, questions, critiques, tests, and verified artifact edits.
2. **Task-Aware Fairness (Learning vs. Agentic Production)**: An expert student orchestrating Claude Code, Codex, or AGY with tight specs, test gates, and diff reviews demonstrates real **Agency**, even with fewer Socratic Q&A turns. Choose the task profile that fits the assignment.
3. **Separate Incomplete Evidence from Low Cognition**: A short downstream log with an engineering-grade mega-prompt referencing external docs may mean an unattached upstream session rather than passive cheating. Mark `PROVISIONAL` (`incomplete_evidence: true`) and withhold a final letter grade until verified.
4. **Honest Artifact Boundaries**: Zero-token `.pptx`/`.docx` extraction audits slide/section structure, titles, speaker notes, and text overlap. Visual layout, styling, and minor spatial/text-order tweaks are outside text-extraction scope and must never be over-claimed or silently penalized.
5. **Cross-Check Self-Reported Reflections**: Optional student process/teamwork memos capture off-platform Diligence and division of labor, but claims must be cross-checked against logs/deliverables. Uncorroborated claims become oral-check questions rather than automatic points.

---

## 2. Task-Aware Weight Presets

Weights are computed deterministically by `scripts/render_report.py`. When Dimension 5 (`d5.score`) is `null` (no deliverable, edit trail, or reflection attached), weights automatically re-normalize across D1-D4:

| Dimension | `learning_inquiry` (with D5 / D5 N/A) | `production_agentic` (with D5 / D5 N/A) |
| :--- | :--- | :--- |
| D1. Problem Framing & Specification | 20% / 22.2% | 25% / 31.3% |
| D2. Cognitive Contribution & Reasoning | 30% / 33.3% | 15% / 18.8% |
| D3. Critical Discernment & Verification | 25% / 27.8% | 30% / 37.5% |
| D4. Iterative Steering & Uptake | 15% / 16.7% | 10% / 12.5% |
| D5. Human Ownership & Artifact Synthesis | 10% / N/A | 20% / N/A |

- Use **`learning_inquiry`** for paper comprehension, conceptual mastery, Socratic tutoring, problem sets, or exam preparation.
- Use **`production_agentic`** for coding, empirical data analysis, research writing, presentation decks, or multi-step software/artifact creation in agentic tools (AGY, Claude Code, Codex, Pi, WorkBuddy).

---

## 3. Fine-Grained 0.2-Step Scoring Calibration (1.0 to 5.0)

Every scored dimension uses a **1.0 to 5.0 scale in strict 0.2 increments** (`1.0, 1.2, 1.4, ..., 5.0`, equivalent to 4 points per step on a 100-point dimension scale). To prevent arbitrary drift across students:

1. First select the **base integer anchor** (`1.0`, `2.0`, `3.0`, `4.0`, or `5.0`) that best matches the student's sustained evidence.
2. Adjust within the band only when concrete evidence justifies differentiation:
   - **`+0.2` / `+0.4`**: Clearly exceeds the lower anchor on consistency, specificity, or breadth, but lacks the defining behavior of the next integer anchor.
   - **`-0.2` / `-0.4`**: Meets the defining criterion of the higher anchor, but exhibits a localized lapse (e.g., missed one obvious check, late-stage fatigue, or minor formatting distraction).

---

## 4. Four Orthogonal Process Dimensions + Conditional Dimension 5

### Dimension 1: Problem Framing & Specification (Delegation + Description)

Evaluates how clearly the student decomposes the problem, grounds context in real sources/data, defines domain constraints, and establishes collaboration rules.

- **5.0**: Independently decomposes a complex task; supplies precise domain assumptions, real source/data boundaries, explicit anti-fabrication or accuracy guardrails, and clear human-AI division of labor or interaction rules.
- **4.0**: Sets clear goals, audience/scope, and meaningful domain constraints grounded in course materials or workspace files.
- **3.0**: States the core task and basic format/structural expectations, but decomposition or domain constraints remain partial.
- **2.0**: Pastes the assignment prompt or file with a vague one-line request (e.g., "make slides for this paper" or "solve this").
- **1.0**: Zero context or decomposition; raw copy-paste demanding a finished artifact.

*(Mega-prompt guard: When a downstream log consists primarily of 800+ char templated prompts referencing unattached upstream artifacts with minimal follow-up critique, cap `D1` conservatively at `<= 4.4`, cap `D2` conservatively at `<= 3.2` unless live in-chat reasoning appears, hold `ICAP` at `Active` with `icap_confidence < 0.90` noting `Constructive` pending upstream verification, and set `incomplete_evidence: true`.)*

### Dimension 2: Cognitive Contribution & Reasoning (Student-Side Cognition)

Evaluates observable domain thinking contributed by the student (hypotheses, self-explanations, conceptual questions, analytical tradeoffs, debugging diagnoses), decoupled from raw iteration count.

- **5.0**: Sustained original domain reasoning: student formulates hypotheses, explains mechanisms in own words, exposes and resolves conceptual gaps, or drives non-trivial analytical/architectural tradeoffs.
- **4.0**: Clear instances of autonomous interpretation, domain analogies, methodological awareness, or substantive conceptual inquiry beyond surface facts.
- **3.0**: Engages specific domain concepts, variables, formulas, or error traces accurately, but rarely articulates personal reasoning, justification, or mental models.
- **2.0**: Confined to surface operations (formatting, wording tweaks, running commands) with minimal visible domain reasoning.
- **1.0**: Passive consumption; no visible domain concepts, attempts, or reasoning in student messages.

### Dimension 3: Critical Discernment & Verification (4D Discernment / Anti-Artifact-Effect)

Evaluates whether the student resists the Artifact Effect by auditing AI outputs, spotting hallucinations, logic gaps, or failing tests, and demanding grounded verification.

- **5.0**: Remains sharply skeptical of polished outputs; repeatedly catches substantive logic, data, code, citation, or framing errors, demands source verification or tests, and rejects weak reasoning with concrete grounds.
- **4.0**: Identifies meaningful flaws (unsupported claims, structural imbalance, wrong scope, failing checks) and prescribes valid corrective criteria.
- **3.0**: Performs selective checks or adjustments, mostly on surface style, layout wording, or isolated items, while leaving core empirical claims, numbers, or edge cases unverified.
- **2.0**: Rarely questions AI outputs; occasional vague requests ("rewrite", "make it better") without diagnosing what is wrong.
- **1.0**: Uncritical acceptance of complete AI artifacts; zero observable verification or error-catching even when complex outputs are generated.

### Dimension 4: Iterative Steering & Uptake (Process Regulation)

Evaluates how actively the student manages the workflow across turns: setting interaction boundaries, absorbing feedback (uptake), converging toward quality, and avoiding passive continuation loops.

- **5.0**: Deliberately governs the collaboration protocol (e.g., Socratic pacing, scoped edits "change only X", plan-before-code, verification gates), showing clear cross-turn uptake and goal-directed convergence.
- **4.0**: Conducts purposeful multi-turn refinement where successive turns add concrete constraints, integrate feedback, or tighten scope.
- **3.0**: Moderate iteration with some useful refinements, but occasionally drifts, repeats minor cosmetic tweaks, or leaves workflow control to the AI.
- **2.0**: Minimal iteration (1-2 turns) or heavy reliance on mechanical continuation prompts ("continue", "ok", "next") with little new information.
- **1.0**: One-shot delegation or hands-off automation with no human steering once initiated.

### Dimension 5 (Conditional): Human Ownership & Artifact Synthesis (Diligence)

Evaluates verified human synthesis between AI outputs and the final submitted artifact (deliverables, `git log` / offline file edits, or cross-checked process reflection). **Set `score: null` if no deliverable, edit trail, or reflection exists.**

- **5.0**: Strong, corroborated evidence of substantive human synthesis: meaningful structural or conceptual rewriting beyond AI drafts, integration of external feedback/verification, clear personal authorship (and transparent team division of labor if a group).
- **4.0**: Clear evidence of human selection, editing, and structural/content evolution from AI drafts to final deliverable, with minor reliance on AI phrasing.
- **3.0**: Partial human curation or localized edits visible, but core deliverable remains heavily derived from AI-generated output.
- **2.0**: Final deliverable closely mirrors AI output with only minimal surface edits.
- **1.0**: Verbatim or near-verbatim adoption of AI output with zero evidence of human synthesis or verification.

---

## 5. Standalone Diagnostics (Reported Separately, Not Double-Counted)

### A. Thread-Level ICAP Classification (Highest-Clearly-Evidenced Rule)

Assign one mutually exclusive label across the on-task portfolio using strict hierarchy `Interactive > Constructive > Active > Passive`:

- **Off-task**: Entire log is unrelated to the target academic task.
- **Passive**: Task-related, but student prompts contain no specific domain concepts, attempts, or reasoning (generic requests, "continue").
- **Active**: References specific domain concepts, errors, or concrete edits, without articulating own reasoning, explanation, or critique.
- **Constructive**: Produces observable autonomous reasoning, self-explanation, hypothesis, domain critique, or conceptual organization beyond provided materials.
- **Interactive**: Sustains multi-turn co-construction with clear **uptake** of AI or external feedback, testing and refining understanding or artifacts across turns.

### B. Anthropic Collaboration Mode

- **Automation**: Human issues directives; AI executes with minimal back-and-forth reasoning.
- **Augmentation**: Human and AI co-think iteratively across turns (dialogue, critique, shared refinement).
- **Agency**: Human specifies architecture, rules, constraints, and verification gates for an agentic harness to execute autonomously, then audits outcomes.
- **Hybrid**: Distinct phases combining automation/agency and interactive augmentation (e.g., Socratic learning followed by agentic rendering, or AI drafting plus heavy offline human revision).

### C. Turn-Level Intent Taxonomy (StudyChat-Adapted, 6 Mutually Exclusive Keys)

Classify every on-task substantive student turn into exactly one primary intent key:

| Key | Label | Typical Student Behavior (Chat & Agentic Harnesses) |
| :--- | :--- | :--- |
| `task_framing` | Task Framing & Constraints | Decomposes goals, sets specs/rubrics/rules, scopes edits, defines interaction protocol or anti-fabrication guardrails |
| `conceptual_inquiry` | Conceptual / Principle Inquiry | Asks about theory, formulas, empirical logic, tradeoffs, or why a mechanism/code behavior works |
| `drafting_co_creation` | Drafting & Co-Creation | Supplies own attempt, answer, draft, offline-edited file, external review notes, or analytical hypothesis for co-refinement |
| `verification_critique` | Verification & Critique | Challenges claims, spots errors/hallucinations/口语化/logic gaps, audits diffs/tests, directs targeted bug or content fixes |
| `direct_delegation` | Direct Delegation / Generation | Requests end-to-end generation of a full deliverable (slides, report, code, speech script) without personal attempt |
| `mechanical_continuation` | Mechanical Continuation | Low-information prompts ("continue", "ok", "next", "proceed") |

Intent tie-breakers:
- `verification_critique` vs. `task_framing`: Once the AI has produced a draft, slide deck, or code artifact, student turns that point out flaws or direct targeted fixes, splits, deletions, or rewrites in response to that output are `verification_critique`; reserve `task_framing` for initial scoping, protocol setup, or new global constraints.
- `task_framing` vs. `direct_delegation`: Spec-rich prompts supplying explicit structure, data whitelists, or anti-fabrication guardrails are `task_framing` even when requesting full generation; reserve `direct_delegation` for low-constraint "make X for me" requests.

---

## 6. Confidence & `PROVISIONAL` Human-Review Gate

Report `icap_confidence` and `overall_confidence` on `[0.00, 1.00]`. Set `incomplete_evidence: true` or `manual_review_required: true` (triggering `PROVISIONAL` status and withholding a final letter grade) whenever any of the following hold:

1. `icap_confidence < 0.90` or `overall_confidence < 0.90` (especially `Active` vs. `Constructive` boundary cases).
2. `mega_prompt_candidate` with few follow-up turns or references to unattached upstream thinking sessions.
3. Missing timestamps combined with ambiguous authorship, truncated critical user turns, or uncorroborated claims in a student reflection memo.

Whenever `PROVISIONAL` is triggered, provide **2 to 3 targeted oral-check questions** tied directly to specific decision points, assumptions, or numbers in the student's own log (for a 3-minute classroom verification).
