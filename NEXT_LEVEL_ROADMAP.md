# Next-Level Roadmap

The roadmap is ordered by trust and complete learning workflows, not by feature count.

## P0 — Trust and evidence (current tranche)

- [x] Keep learner question payloads free of answer keys.
- [x] Require configured reviewer credentials for private review detail, lifecycle decisions, review history, and audio metadata writes.
- [x] Derive reviewer attribution from backend configuration rather than the request body.
- [x] Require a per-launch capability token for packaged Electron API requests.
- [x] Remove `null` from development CORS defaults and protect the packaged `null` origin with the API token.
- [x] Require an explicit phrase to confirm learner-data deletion.
- [x] Document factual status and avoid DET/CEFR validation claims.

## P1 — Complete learner workflows

- Build focused UI/API integration and end-to-end coverage for onboarding, diagnostics, plans, revision, mock recovery, deletion, and review.
- Connect evidence to the mistake notebook with transparent categories and support manual correction.
- Add revision grading, due-date handling, plan completion, and explainable rescheduling.
- Persist multi-stage response state for interactive tasks, including earlier turns and safe resume.
- Add observable error, loading, empty, and recovery states to each workflow.

## P2 — Assessment catalogue and content integrity

- Verify dated public examination-format sources before releasing versioned DET-inspired task profiles.
- Add a catalogue API/schema for profile, task version, skill/subskills, objective, instruction, timing, response schema, evaluation, rubric, difficulty, media, availability, and compatibility.
- Map current bank items without deleting historical content.
- Conduct human editorial review and create an auditable content revision/approval process.
- Add item-response monitoring with transparent minimum-sample rules.

## P3 — Validated intelligence and tutor

- Unify observed performance evidence while labeling inferred characteristics as inferences.
- Extend diagnostic coverage only when reliable tasks/rubrics exist for writing and speaking.
- Improve deterministic recommendations with evidence/reason/outcome fields.
- Add consented human-rated writing/speaking benchmarks before numerical model-validation claims.
- Add tutor lesson outcomes, prompt versions, context limits, rate/cost controls, and privacy options.

## P4 — Learning centres, media, and product quality

- Build vocabulary and grammar curricula with reviewed content and revision links.
- Add managed media only with rights/provenance, integrity checking, playback tests, and deletion lifecycle.
- Add learner analytics based on observed records, not decorative or fictional progress.
- Run WCAG 2.2 AA checks, frontend/E2E/performance tests, coverage reporting, and clean Windows installer validation.

See `TECHNICAL_DEBT.md` for current blockers and evidence.
