# Evaluation JSON Schema (`<stem>_eval.json`)

Write `<stem>_eval.json` in this exact shape before running `scripts/render_report.py render`. Every field listed below is validated deterministically.

## Field Contract

- `student_or_group` (string): Student or group name (use `"Anonymous"` if anonymized).
- `course_and_assignment` (string): Course and assignment title.
- `evaluation_date` (string, optional): `YYYY-MM-DD` (defaults to today if omitted).
- `report_language` (string, optional): `"en"` or `"zh"` (overridden by `--lang` or auto-detected from `stats.json`).
- `task_profile` (string, required): `"learning_inquiry"` or `"production_agentic"`.
- `icap_level` (string, required): `"Off-task"`, `"Passive"`, `"Active"`, `"Constructive"`, or `"Interactive"`.
- `collaboration_mode` (string, required): `"Automation"`, `"Augmentation"`, `"Agency"`, or `"Hybrid"`.
- `icap_confidence` (number, required): Float in `[0.0, 1.0]`.
- `overall_confidence` (number, required): Float in `[0.0, 1.0]`.
- `incomplete_evidence` (boolean, required): `true` if upstream logs, deliverables, or truncated turns prevent final grading.
- `manual_review_required` (boolean, required): `true` if instructor verification is recommended for any reason.
- `executive_summary` (string, required): 1-2 sentence synthesis of human contribution and collaboration quality.
- `off_topic_turns` (array of strings): Substantive turn IDs excluded as cross-course or off-topic (empty list `[]` if none).
- `off_topic_reason` (string, optional): Brief explanation when `off_topic_turns` is non-empty.
- `turn_intents` (object, required): Map from every on-task substantive `turn_id` to one of:
  - `"task_framing"`
  - `"conceptual_inquiry"`
  - `"drafting_co_creation"`
  - `"verification_critique"`
  - `"direct_delegation"`
  - `"mechanical_continuation"`
  - **Strict 1-to-1 rule**: `keys(turn_intents)` union `off_topic_turns` must equal the exact set of `is_substantive: true` turn IDs in `<stem>_stats.json`, with zero overlap.
- `dimensions` (object, required): Keys `d1`, `d2`, `d3`, `d4`, `d5`.
  - Each of `d1`..`d4` requires:
    - `score`: number in `[1.0, 5.0]` on a strict `0.2` step (`1.0, 1.2, 1.4, ..., 5.0`).
    - `evidence`: concise table cell citing turn IDs and key actions (1 line, no newlines).
    - `commentary`: detailed paragraph with turn IDs and brief verbatim student quotes.
  - `d5` requires:
    - `score`: `null` (when no deliverable, edit trail, or reflection exists) OR a valid `0.2`-step number in `[1.0, 5.0]`.
    - `evidence`: concise summary (or `"N/A (no deliverable attached)"`).
    - `commentary`: detailed evidence commentary (or explicit explanation of why D5 is N/A and any `.pptx`/`.docx` visual-layout caveat).
- `review_flags` (array of strings): Neutral qualitative review notes for the instructor (empty list `[]` if none).
- `oral_check_questions` (array of strings): Specific 3-minute verification questions grounded in turn IDs/decisions. **At least 1 question is required whenever `PROVISIONAL` is triggered.**
- `student_strengths` (array of strings): 2-3 specific strengths written directly for the student.
- `coaching_tips` (array of strings, required): 2-3 concrete, constructive improvement steps written directly for the student.

## Minimal Valid Example

```json
{
  "student_or_group": "Group A",
  "course_and_assignment": "Corporate Finance Seminar - Paper Presentation",
  "task_profile": "production_agentic",
  "icap_level": "Constructive",
  "collaboration_mode": "Hybrid",
  "icap_confidence": 0.86,
  "overall_confidence": 0.86,
  "incomplete_evidence": false,
  "manual_review_required": true,
  "executive_summary": "The group defined domain assumptions early and verified key slides, though empirical tables were not audited in-log.",
  "off_topic_turns": [],
  "off_topic_reason": "",
  "turn_intents": {
    "U1": "direct_delegation",
    "U2": "task_framing",
    "U3": "verification_critique",
    "U4": "drafting_co_creation"
  },
  "dimensions": {
    "d1": {
      "score": 4.2,
      "evidence": "U2 locked event-study assumptions and anti-fabrication rules.",
      "commentary": "In U2, the student explicitly required market-efficiency assumptions and prohibited fabricated figures."
    },
    "d2": {
      "score": 3.6,
      "evidence": "U2 methodological premise; U4 restructured extension around materiality.",
      "commentary": "Demonstrated clear methodological awareness in U2 and reframed the extension section in U4."
    },
    "d3": {
      "score": 3.4,
      "evidence": "U3 rejected generic extension; empirical tables not spot-checked.",
      "commentary": "Pushed back on presentation framing in U3, but accepted extracted regression tables without audit."
    },
    "d4": {
      "score": 3.8,
      "evidence": "Purposeful 4-turn refinement with zero passive continuation turns.",
      "commentary": "Each turn added specific direction without falling into mechanical continuation loops."
    },
    "d5": {
      "score": null,
      "evidence": "N/A (no final deliverable attached)",
      "commentary": "No final presentation file or reflection memo was submitted; weights were re-normalized across D1-D4."
    }
  },
  "review_flags": [
    "Borderline Active/Constructive classification (confidence 0.86 < 0.90); verify understanding of regression tables orally."
  ],
  "oral_check_questions": [
    "In U2 you emphasized the market-efficiency assumption for event studies. How does the paper distinguish policy ineffectiveness from market inefficiency?"
  ],
  "student_strengths": [
    "Strong domain guardrails in U2 prevented the AI from fabricating empirical figures.",
    "Active rejection of generic framing in U3 kept the narrative aligned with course goals."
  ],
  "coaching_tips": [
    "Spot-check at least 1-2 regression tables or key coefficients directly against the original paper before accepting AI summaries.",
    "Ask the AI to play a critical discussant and challenge your main claim before finalizing your slides."
  ]
}
```
