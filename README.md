# Agent Skills Forge

A self-verifying repository for authoring, maintaining, refining, and blinded A/B testing agent skills across Claude Code, Cursor, and Codex.

The architecture synthesizes patterns from [mattpocock/skills](https://github.com/mattpocock/skills) (bucketed layout, `writing-for-agents` levers, dual-harness invocation metadata, local skill deployment) and poteto's [cursor/plugins/pstack](https://github.com/cursor/plugins/blob/main/pstack/README.md) (sticky mode router, executable verification skills, blinded A/B evaluation, hillclimb refinement, and TSV decision trails).

## Quickstart

> On Windows where `python3` points to the Microsoft Store alias, substitute `python` in the commands below.

1. **Validate the repository**:
   ```bash
   python3 scripts/verify_repo.py
   ```
2. **Mount meta-skills locally inside this repo** (links `skills/meta/` into gitignored `.agents/skills/`, leaving global dirs untouched):
   ```bash
   python3 scripts/install_skills.py mount-local
   ```
3. **Scaffold a new skill in `skills/in-progress/`**:
   ```bash
   python3 scripts/new_skill.py my-skill --mode user --goal "Short statement of the user goal this skill improves"
   ```
4. **Run the improvement loop**:
   - Use `/skill-mode` as the entry point for creating, verifying, refining, or A/B testing any skill.
   - Run `scripts/ab_harness.py` to stage blinded A/B workspaces and score judge results into `evals/results/eval-log.tsv`.
5. **Vendor external GitHub skills on demand** (pure Python + `git` sparse-checkout into `skills/external/`, pinned in `skills/external/manifest.json`):
   ```bash
   python3 scripts/external_skills.py add https://github.com/<owner>/<repo>/tree/main/skills/<name> --group <group>
   python3 scripts/external_skills.py check
   ```
6. **Discover and deploy skills on demand** (copies into a project workspace by default, flattened to `<target>/<skill-name>/`; `--group` spans `custom/` + `external/` unless scoped by `--bucket`; pass `--mode link` or `--global` when you explicitly want live links or global installation):
   ```bash
   python3 scripts/install_skills.py list --describe
   python3 scripts/install_skills.py install --group kb-skills --workspace /path/to/project
   python3 scripts/install_skills.py install --skills kb-query --workspace /path/to/project
   python3 scripts/install_skills.py install --bucket custom --global --harness agents,claude,antigravity
   ```

## Promoted & External Skills

See [docs/README.md](docs/README.md) for the progressive-disclosure documentation catalog (including [docs/external/README.md](docs/external/README.md) for vendored third-party skills).

### Domain Skill Groups

- [kb-skills](docs/custom/kb-skills/README.md): Academic Markdown Knowledge Base suite (`kb-ingest`, `kb-query`, `kb-lint`, `kb-consolidate`) for ingesting papers, querying literature, auditing links/orphans, and consolidating wiki pages.

### Meta & Standalone Skills (User-invoked)

- [skill-mode](skills/meta/skill-mode/SKILL.md): Sticky router that matches any skill-repo task to a playbook (`authoring-a-skill`, `verify-skill`, `refine-skill`, `ab-eval`) and applies core principles.
- [verify-skills](skills/meta/verify-skills/SKILL.md): Runs static linting, link checks, invocation parity, and live end-to-end harness verification with preserved evidence.
- [refine-skill](skills/meta/refine-skill/SKILL.md): Runs a disciplined hillclimb and no-op pruning loop so every edit targets one root cause and proves improvement.
- [ab-eval-skill](skills/meta/ab-eval-skill/SKILL.md): Designs and runs blinded A/B evaluations across variants using organic prompts, hidden rubrics, and transcript audits.

### Meta & Standalone Skills (Model-invoked)

- [writing-for-agents](skills/meta/writing-for-agents/SKILL.md): Reference for authoring and pruning any agent-facing file (`SKILL.md`, `AGENTS.md`, specs, prompts) using context pointers, progressive disclosure, leading words, and the no-op test.
- [evaluate-ai-session](skills/custom/evaluate-ai-session/SKILL.md) ([docs](docs/custom/evaluate-ai-session.md)): Zero-token parser and validated bilingual (en/zh) evaluator for grading student AI process portfolios across AGY, Claude Code, Codex, Pi, WorkBuddy, and web exports.

## Architecture & Workflow

See [docs/architecture.md](docs/architecture.md) for the full lifecycle from `skills/in-progress/` through blinded A/B evaluation to promotion.
